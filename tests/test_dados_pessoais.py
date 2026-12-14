import asyncio
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError, StatementError

from app.const.config import settings
from app.services import dados_pessoais as servico
from tests.conftest import _executar_transacao
from tests.test_convites import com_token
from tests.test_organizacoes import cenario

__all__ = ["cenario"]

SOLICITACOES = "/me/solicitacoes-dados"
DADOS_PESSOAIS = "/me/dados-pessoais"


@pytest.fixture
def lgpd(cenario, sql):
    edicao = cenario.hackathon_a
    try:
        yield f"/admin/hackathons/{edicao}/solicitacoes-dados"
    finally:
        assert settings.POSTGRES_DB.endswith("_test")
        _executar_transacao(
            (
                "ALTER TABLE eventos_solicitacao_dados DISABLE TRIGGER"
                " tg_evento_solicitacao_imutavel",
                "DELETE FROM eventos_solicitacao_dados WHERE solicitacao_id IN"
                " (SELECT id FROM solicitacoes_dados_pessoais WHERE hackathon_id = :h)",
                "ALTER TABLE eventos_solicitacao_dados ENABLE TRIGGER"
                " tg_evento_solicitacao_imutavel",
                "DELETE FROM solicitacoes_dados_pessoais WHERE hackathon_id = :h",
            ),
            {"h": edicao},
        )
        sql(
            "DELETE FROM aceites_termos WHERE termo_id IN"
            " (SELECT id FROM termos WHERE hackathon_id = :h)",
            h=edicao,
        )
        sql("DELETE FROM autodeclaracoes_vinculo WHERE hackathon_id = :h", h=edicao)
        sql("DELETE FROM membros_equipe WHERE hackathon_id = :h", h=edicao)


def _vinculo(sql, edicao, usuario, tipo):
    if tipo == "equipe":
        equipe = sql(
            "INSERT INTO equipes (hackathon_id, nome) VALUES (:h, 'Equipe LGPD') RETURNING id",
            h=edicao,
        )[0]["id"]
        sql(
            "INSERT INTO membros_equipe (equipe_id, hackathon_id, usuario_id, funcao)"
            " VALUES (:e, :h, :u, 'LIDER')",
            e=equipe,
            h=edicao,
            u=usuario,
        )
        return equipe
    if tipo == "comprovante":
        return sql(
            "INSERT INTO comprovantes_vinculo (hackathon_id, usuario_id, arquivo_url)"
            " VALUES (:h, :u, 'https://example.com/comprovante.pdf') RETURNING id",
            h=edicao,
            u=usuario,
        )[0]["id"]
    if tipo == "declaracao":
        return sql(
            "INSERT INTO autodeclaracoes_vinculo"
            " (hackathon_id, usuario_id, tipo, instituicao, curso, periodo)"
            " VALUES (:h, :u, 'ESTUDANTE', 'UFPA', 'Computação', 3) RETURNING id",
            h=edicao,
            u=usuario,
        )[0]["id"]
    assert tipo == "aceite"
    termo = sql(
        "INSERT INTO termos (hackathon_id, tipo, versao, titulo, conteudo)"
        " VALUES (:h, 'REGULAMENTO', :v, 'Regulamento', 'Conteúdo') RETURNING id",
        h=edicao,
        v=uuid4().hex,
    )[0]["id"]
    return sql(
        "INSERT INTO aceites_termos (termo_id, usuario_id) VALUES (:t, :u) RETURNING id",
        t=termo,
        u=usuario,
    )[0]["id"]


def _pedir(client, edicao, usuario, tipo="ACESSO"):
    return client.post(
        SOLICITACOES,
        headers=com_token(usuario),
        json={"hackathon_id": str(edicao), "tipo": tipo},
    )


def _aberta(client, cenario, titular, tipo="ACESSO"):
    resposta = _pedir(client, cenario.hackathon_a, titular, tipo)
    assert resposta.status_code == 201, resposta.text
    assert resposta.headers["cache-control"] == "no-store"
    dados = resposta.json()
    assert dados["situacao"] == "ABERTA"
    assert dados["tipo"] == tipo
    assert [evento["tipo"] for evento in dados["historico"]] == ["CRIADA"]
    return dados


def test_titular_pendente_consulta_so_os_proprios_dados(
    client, cenario, lgpd, usuario_no_banco, sql
):
    pessoa = usuario_no_banco(situacao_conta="PENDENTE")
    outra = usuario_no_banco(senha=None)
    id_ = pessoa["id"]
    edicao = cenario.hackathon_a
    vinculos = {
        chave: _vinculo(sql, edicao, id_, tipo)
        for chave, tipo in (
            ("equipes", "equipe"),
            ("declaracoes", "declaracao"),
            ("comprovantes", "comprovante"),
            ("aceites", "aceite"),
        )
    }
    for tipo in ("equipe", "declaracao", "comprovante", "aceite"):
        _vinculo(sql, edicao, outra["id"], tipo)

    resposta = client.get(DADOS_PESSOAIS, headers=com_token(id_))
    assert resposta.status_code == 200, resposta.text
    assert resposta.headers["cache-control"] == "no-store"
    dados = resposta.json()
    assert dados["perfil"]["id"] == str(id_)
    assert dados["perfil"]["email"] == pessoa["email"]
    assert dados["perfil"]["situacao_conta"] == "PENDENTE"
    campos_internos = {"senha_hash", "versao_sessao", "tentativas_login", "bloqueado_ate"}
    assert campos_internos.isdisjoint(dados["perfil"])
    for colecao, vinculo in vinculos.items():
        campo = "equipe_id" if colecao == "equipes" else "id"
        assert [item[campo] for item in dados[colecao]] == [str(vinculo)]
        assert dados[colecao][0]["hackathon_id"] == str(edicao)


@pytest.mark.parametrize("vinculo", ["equipe", "comprovante", "declaracao", "aceite", "interno"])
def test_cada_vinculo_com_a_edicao_permita_abrir_pedido(
    client, cenario, lgpd, sql, usuario_no_banco, vinculo
):
    if vinculo == "interno":
        titular = cenario.org_a_comite["id"]
    else:
        titular = usuario_no_banco(situacao_conta="PENDENTE", senha=None)["id"]
        _vinculo(sql, cenario.hackathon_a, titular, vinculo)

    pedido = _aberta(client, cenario, titular)
    assert pedido["hackathon_id"] == str(cenario.hackathon_a)
    assert pedido["protocolo"].startswith("LGPD-")
    assert pedido["resposta"] is None


def test_pedido_exige_autenticacao_edicao_e_vinculo(client, cenario, lgpd, usuario_no_banco):
    titular = usuario_no_banco(senha=None)["id"]
    edicao = cenario.hackathon_a
    assert client.get(DADOS_PESSOAIS).status_code == 401
    assert client.get(SOLICITACOES).status_code == 401
    assert client.get(lgpd).status_code == 401
    assert _pedir(client, uuid4(), titular).status_code == 404
    assert _pedir(client, edicao, titular).status_code == 403
    assert _pedir(client, edicao, cenario.org_b_organizador["id"]).status_code == 403
    assert _pedir(client, edicao, titular, "OUTRO").status_code == 422
    assert client.get(lgpd, headers=com_token(cenario.org_a_organizador["id"])).json() == []


def test_pedido_respondido_e_reabertura_preservam_historico_e_dados(client, cenario, lgpd, sql):
    titular = cenario.org_a_comite["id"]
    gestor = cenario.org_a_organizador["id"]
    titular_headers = com_token(titular)
    gestor_headers = com_token(gestor)
    pedido = _aberta(client, cenario, titular, "EXCLUSAO")
    assert _aberta(client, cenario, titular, "EXCLUSAO") == pedido
    acesso = _aberta(client, cenario, titular)
    assert acesso["protocolo"] != pedido["protocolo"]
    caminho = f"{lgpd}/{pedido['id']}"

    detalhe = client.get(caminho, headers=gestor_headers)
    assert detalhe.status_code == 200, detalhe.text
    assert detalhe.headers["cache-control"] == "no-store"
    assert detalhe.json()["usuario_id"] == str(titular)
    assert "email" not in detalhe.json()
    assert (
        client.post(
            f"{caminho}/responder", headers=gestor_headers, json={"resposta": "  "}
        ).status_code
        == 422
    )

    texto = "Solicitação analisada pela organização."
    sql(
        "WITH respondida AS (UPDATE solicitacoes_dados_pessoais SET situacao = 'RESPONDIDA',"
        " respondida_por = :u, respondida_em = (now() AT TIME ZONE 'utc'), resposta = :texto"
        " WHERE id = CAST(:s AS uuid) RETURNING id, respondida_em)"
        " INSERT INTO eventos_solicitacao_dados"
        " (solicitacao_id, tipo, ator_id, ocorrido_em, mensagem)"
        " SELECT id, 'RESPONDIDA', :u, respondida_em, :texto FROM respondida",
        u=gestor,
        s=pedido["id"],
        texto=texto,
    )
    resposta = client.get(caminho, headers=gestor_headers)
    assert resposta.status_code == 200, resposta.text
    assert resposta.headers["cache-control"] == "no-store"
    dados = resposta.json()
    assert dados["situacao"] == "RESPONDIDA"
    assert dados["respondida_por"] == str(gestor)
    assert dados["respondida_em"] is not None
    assert [e["tipo"] for e in dados["historico"]] == ["CRIADA", "RESPONDIDA"]
    assert dados["historico"][1]["mensagem"] == dados["resposta"] == texto

    conflito = client.post(
        f"{caminho}/responder", headers=gestor_headers, json={"resposta": "Substituição"}
    )
    assert conflito.status_code == 409
    assert client.get(caminho, headers=gestor_headers).json() == dados
    consulta = client.get(f"{SOLICITACOES}/{pedido['id']}", headers=titular_headers)
    assert consulta.status_code == 200, consulta.text
    assert consulta.headers["cache-control"] == "no-store"
    assert consulta.json() == {
        k: v for k, v in dados.items() if k not in {"usuario_id", "respondida_por"}
    }
    assert client.get(DADOS_PESSOAIS, headers=titular_headers).json()["perfil"]["id"] == str(
        titular
    )
    assert len(sql("SELECT id FROM usuarios WHERE id = :u", u=titular)) == 1

    respondidas = client.get(lgpd, headers=gestor_headers, params={"situacao": "RESPONDIDA"})
    assert respondidas.status_code == 200, respondidas.text
    assert respondidas.json() == [dados]
    nova = _aberta(client, cenario, titular, "EXCLUSAO")
    assert nova["protocolo"] != pedido["protocolo"]
    for caminho_lista, headers in ((SOLICITACOES, titular_headers), (lgpd, gestor_headers)):
        ids = []
        for deslocamento in range(3):
            pagina = client.get(
                caminho_lista, headers=headers, params={"limite": 1, "deslocamento": deslocamento}
            )
            assert pagina.status_code == 200, pagina.text
            assert pagina.headers["cache-control"] == "no-store"
            ids.extend(item["id"] for item in pagina.json())
        assert ids == [nova["id"], acesso["id"], pedido["id"]]


def test_consultas_isolam_titular_organizacao_e_edicao(
    client, cenario, lgpd, usuario_no_banco, sql
):
    titular = cenario.org_a_comite["id"]
    pedido = _aberta(client, cenario, titular)
    caminho = f"{lgpd}/{pedido['id']}"
    outro = com_token(usuario_no_banco(senha=None)["id"])
    externo = com_token(cenario.org_b_organizador["id"])
    gestor = com_token(cenario.org_a_organizador["id"])
    outra_edicao = sql(
        "INSERT INTO hackathon (nome, organizacao_id) VALUES ('Outra edição', :o) RETURNING id",
        o=cenario.org_a,
    )[0]["id"]
    caminho_outra = f"/admin/hackathons/{outra_edicao}/solicitacoes-dados"

    assert client.get(f"{SOLICITACOES}/{pedido['id']}", headers=outro).status_code == 404
    assert client.get(SOLICITACOES, headers=outro).json() == []
    assert client.get(lgpd, headers=externo).status_code == 403
    assert client.get(caminho, headers=externo).status_code == 403
    assert client.get(lgpd, headers=outro).status_code == 403
    assert (
        client.get(f"/admin/hackathons/{uuid4()}/solicitacoes-dados", headers=gestor).status_code
        == 404
    )
    assert client.get(caminho_outra, headers=gestor).json() == []
    assert client.get(f"{caminho_outra}/{pedido['id']}", headers=gestor).status_code == 404
    for url, headers, esperado in (
        (caminho, externo, 403),
        (f"{caminho_outra}/{pedido['id']}", gestor, 404),
    ):
        resposta = client.post(f"{url}/responder", headers=headers, json={"resposta": "Texto"})
        assert resposta.status_code == esperado, resposta.text
    assert client.get(caminho, headers=gestor).json()["situacao"] == "ABERTA"


def test_pedidos_concorrentes_geram_um_protocolo_e_um_evento(client, cenario, lgpd, monkeypatch):
    original = servico.get_solicitacao_aberta
    leituras = 0
    ambas_leram = asyncio.Event()

    async def sincronizar(*args):
        nonlocal leituras
        encontrada = await original(*args)
        leituras += 1
        if leituras <= 2:
            assert encontrada is None
            if leituras == 2:
                ambas_leram.set()
            await asyncio.wait_for(ambas_leram.wait(), timeout=10)
        return encontrada

    monkeypatch.setattr(servico, "get_solicitacao_aberta", sincronizar)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pedidos = [
            pool.submit(_aberta, client, cenario, cenario.org_a_comite["id"]) for _ in range(2)
        ]
        primeira, segunda = [pedido.result(timeout=30) for pedido in pedidos]
    assert primeira == segunda
    assert leituras == 3
    assert client.get(SOLICITACOES, headers=com_token(cenario.org_a_comite["id"])).json() == [
        primeira
    ]


@pytest.mark.parametrize("falha", [RuntimeError, IntegrityError])
def test_falha_ao_abrir_reverte_pedido_e_evento(client, cenario, lgpd, monkeypatch, falha):
    titular = cenario.org_a_comite["id"]
    erro = (
        IntegrityError("registrar solicitação", {}, RuntimeError("falha simulada"))
        if falha is IntegrityError
        else RuntimeError("falha simulada")
    )

    async def falhar(*args, **kwargs):
        raise erro

    with monkeypatch.context() as contexto:
        contexto.setattr(servico, "_resposta", falhar)
        with pytest.raises(falha, match="falha simulada"):
            _pedir(client, cenario.hackathon_a, titular)

    assert client.get(SOLICITACOES, headers=com_token(titular)).json() == []
    _aberta(client, cenario, titular)


@pytest.mark.xfail(strict=True, raises=StatementError, reason="A resposta é gravada sem fuso")
def test_responder_persiste_o_evento_e_conclui_o_pedido(client, cenario, lgpd):
    pedido = _aberta(client, cenario, cenario.org_a_comite["id"])
    gestor = com_token(cenario.org_a_organizador["id"])
    caminho = f"{lgpd}/{pedido['id']}"
    try:
        resposta = client.post(f"{caminho}/responder", headers=gestor, json={"resposta": "Texto"})
    except StatementError as erro:
        assert "Datetime values must have timezone information" in str(erro.orig)
        dados = client.get(caminho, headers=gestor).json()
        assert dados["situacao"] == "ABERTA"
        assert dados["historico"] == pedido["historico"]
        assert dados["resposta"] is None
        raise

    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["situacao"] == "RESPONDIDA"
    assert dados["resposta"] == "Texto"
    assert [evento["tipo"] for evento in dados["historico"]] == ["CRIADA", "RESPONDIDA"]
    assert client.get(caminho, headers=gestor).json() == dados


def test_historico_da_solicitacao_e_imutavel(client, cenario, lgpd, sql):
    titular = cenario.org_a_comite["id"]
    pedido = _aberta(client, cenario, titular)
    id_ = pedido["id"]
    for comando in (
        "UPDATE eventos_solicitacao_dados SET mensagem = 'Outro texto'",
        "DELETE FROM eventos_solicitacao_dados",
    ):
        with pytest.raises(IntegrityError, match="historico de solicitacao de dados e imutavel"):
            sql(f"{comando} WHERE solicitacao_id = CAST(:id AS uuid)", id=id_)
    assert client.get(f"{SOLICITACOES}/{id_}", headers=com_token(titular)).json() == pedido


def test_login_e_perfil_pessoal_proibem_cache(client, usuario_no_banco):
    titular = usuario_no_banco()
    sessao = client.post("/auth/login", json={"email": titular["email"], "senha": titular["senha"]})
    assert sessao.status_code == 200, sessao.text
    assert sessao.headers["cache-control"] == "no-store"
    headers = {"Authorization": f"Bearer {sessao.json()['access_token']}"}
    for caminho in ("/auth/me", "/me"):
        perfil = client.get(caminho, headers=headers)
        assert perfil.status_code == 200, perfil.text
        assert perfil.headers["cache-control"] == "no-store"
