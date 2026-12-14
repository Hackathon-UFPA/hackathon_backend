from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Finalista
from app.schemas.finalista import SelecaoFinalistasCreate
from app.services import finalista as servico
from tests.test_convites import com_token
from tests.test_nota_final import IDEIAS, PRODUTOS, tecnicas
from tests.test_resultado_final import final

__all__ = ["final", "tecnicas"]


@pytest.fixture
def selecao(final, sql):
    caminho = f"/admin/hackathons/{final.hackathon_id}/finalistas"
    try:
        yield caminho
    finally:
        sql(
            "DELETE FROM notificacoes WHERE tipo = 'FINALISTA' AND dados->>'hackathon_id' = :h",
            h=str(final.hackathon_id),
        )
        sql("DELETE FROM selecoes_finalistas WHERE hackathon_id = :h", h=final.hackathon_id)


def _agenda(submissao_id, formato="PRESENCIAL", local="Auditório"):
    return {
        "submissao_id": str(submissao_id),
        "apresentacao_em": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        "local_ou_link": local,
        "formato": formato,
    }


def _trilha(*agendas, codigo=IDEIAS.codigo):
    return {"codigo": codigo, "quantidade": len(agendas), "apresentacoes": list(agendas)}


def _homologar(client, final, tecnicas, *, posicoes=False, duas_trilhas=False):
    classificacoes = {final.propostas[0]: PRODUTOS} if duas_trilhas else None
    final.preparar(client, tecnicas, classificacoes)
    resposta = final.homologar_final(client, {"divulgar_posicoes": posicoes})
    assert resposta.status_code == 200, resposta.text
    return str(final.homologacoes_finais()[0]["id"])


def _painel(client, final, proposta_id, usuario_id=None):
    return client.get(
        f"/equipes/{final.equipe_da(proposta_id)}/finalista",
        headers=com_token(usuario_id or final.lider_da(proposta_id)),
    )


def _avisos(sql, final):
    return sql(
        "SELECT usuario_id, referencia_id, dados FROM notificacoes"
        " WHERE tipo = 'FINALISTA' AND dados->>'hackathon_id' = :h",
        h=str(final.hackathon_id),
    )


def _gravar_selecao(sql, final, trilhas):
    homologacao = final.homologacoes_finais()[0]["id"]
    pedido = SelecaoFinalistasCreate.model_validate({"trilhas": trilhas})
    selecao_id = sql(
        "INSERT INTO selecoes_finalistas (hackathon_id, homologacao_id, decidido_por,"
        " hash_requisicao, total_notificacoes) VALUES (:h, :hom, :u, :hash, 0) RETURNING id",
        h=final.hackathon_id,
        hom=homologacao,
        u=final.organizador["id"],
        hash=servico._hash(pedido),
    )[0]["id"]
    for trilha in pedido.trilhas:
        sql(
            "INSERT INTO trilhas_selecao_finalistas (selecao_id, codigo, titulo, quantidade)"
            " SELECT :s, trilha_codigo, trilha_titulo, :q FROM resultados_projeto_final"
            " WHERE homologacao_id = :h AND trilha_codigo = :c AND posicao = 1",
            s=selecao_id,
            h=homologacao,
            c=trilha.codigo,
            q=trilha.quantidade,
        )
        for agenda in trilha.apresentacoes:
            sql(
                "INSERT INTO finalistas (selecao_id, homologacao_id, resultado_final_id,"
                " trilha_codigo, posicao, apresentacao_em, local_ou_link, formato)"
                " SELECT :s, homologacao_id, id, trilha_codigo, posicao, :data, :local,"
                " CAST(:formato AS formato_apresentacao_finalista) FROM resultados_projeto_final"
                " WHERE homologacao_id = :h AND submissao_id = :p",
                s=selecao_id,
                h=homologacao,
                p=agenda.submissao_id,
                data=agenda.apresentacao_em.astimezone(UTC).replace(tzinfo=None),
                local=agenda.local_ou_link,
                formato=agenda.formato.value,
            )
    return selecao_id


def test_selecao_exige_homologacao_e_troca_o_estado_dos_paineis(client, final, selecao):
    headers = com_token(final.organizador["id"])
    consulta = client.get(selecao, headers=headers)
    assert consulta.status_code == 200, consulta.text
    assert consulta.json()["homologacao_id"] is None
    assert consulta.json()["selecao_id"] is None
    assert consulta.json()["trilhas"] == []

    proposta = final.propostas[1]
    painel = _painel(client, final, proposta)
    assert painel.status_code == 200, painel.text
    assert painel.json()["selecao_concluida"] is False
    assert painel.json()["selecionada"] is False

    resposta = client.post(selecao, headers=headers, json={"trilhas": [_trilha(_agenda(proposta))]})
    assert resposta.status_code == 409
    assert "Homologue" in resposta.json()["detail"]
    assert client.get(selecao, headers=headers).json() == consulta.json()


@pytest.mark.parametrize("divulgar_posicoes", [False, True])
def test_consulta_agenda_do_topo_e_respeita_divulgacao(
    client, final, selecao, tecnicas, sql, divulgar_posicoes
):
    homologacao_id = _homologar(client, final, tecnicas, posicoes=divulgar_posicoes)
    primeira, vencedora, reprovada = final.propostas
    membro = final.incluir_integrante(vencedora)
    headers = com_token(final.organizador["id"])
    antes = client.get(selecao, headers=headers).json()
    assert antes["homologacao_id"] == homologacao_id
    assert antes["selecao_id"] is None
    retrato = final.resultados_finais()

    agenda = _agenda(vencedora, "ONLINE", "  https://example.com/apresentacao  ")
    selecao_id = _gravar_selecao(sql, final, [_trilha(agenda)])
    resposta = client.get(selecao, headers=headers)
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["estado"] == "CONCLUIDA"
    assert dados["homologacao_id"] == homologacao_id
    assert dados["decidido_por"] == str(final.organizador["id"])
    assert dados["selecao_id"] == str(selecao_id)
    (trilha,) = dados["trilhas"]
    (selecionada,) = trilha["finalistas"]
    assert (trilha["codigo"], trilha["quantidade"]) == (IDEIAS.codigo, 1)
    assert selecionada["submissao_id"] == str(vencedora)
    assert selecionada["posicao"] == 1
    assert selecionada["local_ou_link"] == agenda["local_ou_link"].strip()
    assert datetime.fromisoformat(selecionada["apresentacao_em"]) == datetime.fromisoformat(
        agenda["apresentacao_em"]
    )

    painel = _painel(client, final, vencedora, membro["id"])
    assert painel.status_code == 200, painel.text
    assert painel.json()["finalista_id"] == selecionada["finalista_id"]
    assert painel.json()["selecionada"] is True
    assert painel.json()["posicao"] == (1 if divulgar_posicoes else None)
    for proposta in (primeira, reprovada):
        painel = _painel(client, final, proposta)
        assert painel.status_code == 200, painel.text
        assert painel.json()["selecao_concluida"] is True
        assert painel.json()["selecionada"] is False
        assert painel.json()["local_ou_link"] is None

    assert final.resultados_finais() == retrato


@pytest.mark.xfail(strict=True, raises=StatementError, reason="A agenda é gravada sem fuso")
def test_post_grava_o_topo_e_notifica_integrantes(client, final, selecao, tecnicas, sql):
    _homologar(client, final, tecnicas)
    vencedora = final.propostas[1]
    membro = final.incluir_integrante(vencedora)
    gestor = com_token(final.organizador["id"])
    agenda = _agenda(vencedora, "ONLINE", "https://example.com/apresentacao")
    try:
        resposta = client.post(selecao, headers=gestor, json={"trilhas": [_trilha(agenda)]})
    except StatementError as erro:
        assert "Datetime values must have timezone information" in str(erro.orig)
        assert client.get(selecao, headers=gestor).json()["selecao_id"] is None
        assert _avisos(sql, final) == []
        raise

    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["total_notificacoes"] == 2
    selecionada = dados["trilhas"][0]["finalistas"][0]
    assert selecionada["submissao_id"] == str(vencedora)
    avisos = _avisos(sql, final)
    assert {a["usuario_id"] for a in avisos} == {membro["id"], final.lider_da(vencedora)}
    assert {str(a["referencia_id"]) for a in avisos} == {selecionada["finalista_id"]}
    assert {a["dados"]["local_ou_link"] for a in avisos} == {agenda["local_ou_link"]}


def test_repeticao_equivalente_apos_cancelamento_preserva_decisao(
    client, final, selecao, tecnicas, sql
):
    _homologar(client, final, tecnicas, duas_trilhas=True)
    produto, ideia, _ = final.propostas
    headers = com_token(final.organizador["id"])
    ideia_agenda = _agenda(ideia)
    produto_agenda = _agenda(produto, "HIBRIDO", "https://example.com/sala")
    trilhas = [_trilha(ideia_agenda), _trilha(produto_agenda, codigo=PRODUTOS.codigo)]
    _gravar_selecao(sql, final, trilhas)
    primeira = client.get(selecao, headers=headers)
    assert primeira.status_code == 200, primeira.text
    assert {t["codigo"] for t in primeira.json()["trilhas"]} == {IDEIAS.codigo, PRODUTOS.codigo}
    final.definir_status("CANCELADO")
    fuso_local = timezone(timedelta(hours=-3))
    instante = datetime.fromisoformat(ideia_agenda["apresentacao_em"])
    ideia_agenda["apresentacao_em"] = instante.astimezone(fuso_local).isoformat()

    repetida = client.post(selecao, headers=headers, json={"trilhas": trilhas[::-1]})
    assert repetida.status_code == 200, repetida.text
    assert repetida.json() == primeira.json()

    ideia_agenda["local_ou_link"] = "Outro auditório"
    conflito = client.post(selecao, headers=headers, json={"trilhas": trilhas})
    assert conflito.status_code == 409
    assert "outro conteúdo" in conflito.json()["detail"]
    assert client.get(selecao, headers=headers).json() == primeira.json()
    assert _avisos(sql, final) == []


def test_banco_exige_a_posicao_e_a_homologacao_do_resultado_oficial(
    client, final, selecao, tecnicas, sql
):
    _homologar(client, final, tecnicas)
    selecao_id = _gravar_selecao(sql, final, [_trilha(_agenda(final.propostas[1]))])
    with pytest.raises(IntegrityError, match="fk_finalista_resultado_oficial"):
        sql("UPDATE finalistas SET posicao = 2 WHERE selecao_id = :s", s=selecao_id)
    with pytest.raises(IntegrityError, match="finalista pertence a outra homologacao"):
        sql(
            "UPDATE finalistas SET homologacao_id = :h WHERE selecao_id = :s",
            h=uuid4(),
            s=selecao_id,
        )
    painel = _painel(client, final, final.propostas[1])
    assert painel.status_code == 200, painel.text
    assert painel.json()["selecionada"] is True


@pytest.mark.parametrize(
    ("caso", "mensagem"),
    [
        ("fora-do-topo", "primeiras posições"),
        ("submissao-repetida", "primeiras posições"),
        ("trilha-desconhecida", "cada trilha"),
        ("trilha-repetida", "trilhas repetidas"),
        ("quantidade-incompativel", "Quantidade ou agenda"),
        ("cancelado", "edição cancelada"),
        ("data-passada", "horário futuros"),
    ],
)
def test_recusa_selecao_invalida_sem_gravar(client, final, selecao, tecnicas, sql, caso, mensagem):
    _homologar(client, final, tecnicas)
    segunda, vencedora, _ = final.propostas
    agenda = _agenda(vencedora)
    trilha = _trilha(agenda)
    trilhas = [trilha]
    if caso == "fora-do-topo":
        trilhas = [_trilha(_agenda(segunda))]
    elif caso == "submissao-repetida":
        trilhas = [_trilha(agenda, agenda)]
    elif caso == "trilha-desconhecida":
        trilha["codigo"] = "OUTRA"
    elif caso == "trilha-repetida":
        trilhas.append(trilha)
    elif caso == "quantidade-incompativel":
        trilha["quantidade"] = 2
    elif caso == "cancelado":
        final.definir_status("CANCELADO")
    elif caso == "data-passada":
        agenda["apresentacao_em"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()

    headers = com_token(final.organizador["id"])
    resposta = client.post(selecao, headers=headers, json={"trilhas": trilhas})
    assert resposta.status_code == 409, resposta.text
    assert mensagem in resposta.json()["detail"]
    assert client.get(selecao, headers=headers).json()["selecao_id"] is None
    assert _avisos(sql, final) == []


@pytest.mark.parametrize(
    "campos",
    [
        {"apresentacao_em": "2099-01-01T15:00:00"},
        {"local_ou_link": "   "},
        {"formato": "ONLINE", "local_ou_link": "http://example.com/sala"},
        {"formato": "HIBRIDO", "local_ou_link": "Auditório"},
    ],
    ids=["sem-fuso", "sem-local", "online-sem-https", "hibrido-sem-https"],
)
def test_valida_data_e_local_da_apresentacao(client, final, selecao, campos):
    agenda = _agenda(final.propostas[1]) | campos
    resposta = client.post(
        selecao, headers=com_token(final.organizador["id"]), json={"trilhas": [_trilha(agenda)]}
    )
    assert resposta.status_code == 422, resposta.text


def test_rotas_exigem_papel_organizacao_e_vinculo_com_a_equipe(
    client, final, selecao, usuario_no_banco, sql
):
    proposta = final.propostas[1]
    lider = final.lider_da(proposta)
    externo = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    org = sql("INSERT INTO organizacoes (nome, tipo) VALUES ('Externa', 'EMPRESA') RETURNING id")[0]
    try:
        sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org["id"], u=externo["id"])
        corpo = {"trilhas": [_trilha(_agenda(proposta))]}
        for metodo, kwargs in ((client.get, {}), (client.post, {"json": corpo})):
            assert metodo(selecao, **kwargs).status_code == 401
            assert metodo(selecao, headers=com_token(lider), **kwargs).status_code == 403
            assert metodo(selecao, headers=com_token(externo["id"]), **kwargs).status_code == 403
            inexistente = f"/admin/hackathons/{uuid4()}/finalistas"
            gestor = com_token(final.organizador["id"])
            assert metodo(inexistente, headers=gestor, **kwargs).status_code == 404
        assert _painel(client, final, proposta, externo["id"]).status_code == 403
        assert client.get(f"/equipes/{final.equipe_da(proposta)}/finalista").status_code == 401
        assert (
            client.get(f"/equipes/{uuid4()}/finalista", headers=com_token(lider)).status_code == 404
        )
    finally:
        sql("UPDATE usuarios SET organizacao_id = NULL WHERE id = :u", u=externo["id"])
        sql("DELETE FROM organizacoes WHERE id = :o", o=org["id"])


@pytest.mark.parametrize("integridade", [False, True])
def test_falha_ao_salvar_agenda_reverte_a_selecao_e_as_trilhas(
    client, final, selecao, tecnicas, sql, monkeypatch, integridade
):
    _homologar(client, final, tecnicas)
    original = AsyncSession.add_all
    headers = com_token(final.organizador["id"])
    corpo = {"trilhas": [_trilha(_agenda(final.propostas[1]))]}

    def falhar(db, objetos):
        if any(isinstance(objeto, Finalista) for objeto in objetos):
            if integridade:
                raise IntegrityError("inserir finalista", {}, RuntimeError("conflito simulado"))
            raise RuntimeError("falha ao gravar agenda")
        return original(db, objetos)

    with monkeypatch.context() as contexto:
        contexto.setattr(AsyncSession, "add_all", falhar)
        if integridade:
            resposta = client.post(selecao, headers=headers, json=corpo)
            assert resposta.status_code == 409
            assert "outra transação" in resposta.json()["detail"]
        else:
            with pytest.raises(RuntimeError, match="falha ao gravar agenda"):
                client.post(selecao, headers=headers, json=corpo)

    assert client.get(selecao, headers=headers).json()["selecao_id"] is None
    assert _avisos(sql, final) == []
