"""BE-S7-07: comunicados do Organizador (RF62, RF60, RNF15 a RNF17), com relógio controlável."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.services import comunicado as servico
from app.services.comunicado import publicar_agendados
from app.services.lembretes_prazo import executar_rodada
from tests.conftest import _executar_transacao
from tests.test_atribuicoes_mentor import atribuir, headers, s
from tests.test_painel_mentor import organizacao

__all__ = ["s", "organizacao"]  # fixtures reaproveitadas

BASE = datetime(2040, 6, 10, 15, 0, tzinfo=UTC)  # relógio fixo dos testes
SEGUNDO = timedelta(seconds=1)


def rota(h, *partes):
    return "/".join([f"/admin/hackathons/{h}/comunicados", *map(str, partes)]).rstrip("/")


@pytest.fixture
def c(s, sql, usuario_no_banco, client):
    """Atores, usuários e helpers. A limpeza roda mesmo se o teste falhar, antes da de `s`: o
    banco recusa apagar comunicados, então os gatilhos são desligados só aqui (banco de teste)."""
    atores = [s.organizador["id"]]
    edicoes = [s.h]
    ns = SimpleNamespace(ator=s.organizador)

    def novo_ator(papel="ORGANIZADOR"):
        usuario = usuario_no_banco(papel=papel, senha=None)
        atores.append(usuario["id"])
        return usuario

    def criar(h=None, quem=None, **extra):
        corpo = {"titulo": "Aviso", "corpo": "Texto simples", **extra}
        return client.post(rota(h or s.h), headers=headers(quem or ns.ator), json=corpo)

    def novo(h=None, **extra):
        resposta = criar(h, **extra)
        assert resposta.status_code == 201, resposta.text
        return resposta.json()

    def acao(nome, comunicado, quem=None, h=None, **json_):
        return client.post(
            rota(h or s.h, comunicado["id"], nome),
            headers=headers(quem or ns.ator),
            json=json_ or None,
        )

    def publicar(comunicado, **kw):
        return acao("publicar", comunicado, **kw)

    def agendar(comunicado, quando=None, **kw):
        quando = quando or datetime.now(UTC) + timedelta(days=1)
        return acao("agendar", comunicado, agendado_para=quando.isoformat(), **kw)

    def destinatarios(comunicado):
        linhas = sql(
            "SELECT usuario_id FROM comunicado_destinatarios WHERE comunicado_id=:c",
            c=comunicado["id"],
        )
        return {str(linha["usuario_id"]) for linha in linhas}

    def avisos(comunicado):
        linhas = sql(
            "SELECT usuario_id FROM notificacoes WHERE chave_idempotencia=:k",
            k=f"comunicado:{comunicado['id']}",
        )
        return [str(linha["usuario_id"]) for linha in linhas]

    def estado(comunicado):
        return sql("SELECT estado FROM comunicados WHERE id=:c", c=comunicado["id"])[0]["estado"]

    def agendado_para(comunicado, quando=BASE):
        sql("UPDATE comunicados SET agendado_para=:q WHERE id=:c", q=quando, c=comunicado["id"])

    def edicao():
        outra = s.edicao()
        edicoes.append(outra.h)
        return outra

    ns.novo_ator = novo_ator
    ns.criar = criar
    ns.novo = novo
    ns.acao = acao
    ns.publicar = publicar
    ns.agendar = agendar
    ns.destinatarios = destinatarios
    ns.avisos = avisos
    ns.estado = estado
    ns.agendado_para = agendado_para
    ns.edicao = edicao
    yield ns
    _executar_transacao(
        (
            "ALTER TABLE comunicados DISABLE TRIGGER tg_comunicado_protegido",
            "ALTER TABLE comunicado_destinatarios DISABLE TRIGGER"
            " tg_comunicado_destinatario_protegido",
            "DELETE FROM notificacoes WHERE chave_idempotencia IN"
            " (SELECT 'comunicado:' || id FROM comunicados"
            "  WHERE criado_por = ANY(:atores) OR hackathon_id = ANY(:hs))",
            "DELETE FROM comunicado_destinatarios WHERE comunicado_id IN"
            " (SELECT id FROM comunicados WHERE criado_por = ANY(:atores)"
            "  OR hackathon_id = ANY(:hs))",
            "DELETE FROM comunicados WHERE criado_por = ANY(:atores) OR hackathon_id = ANY(:hs)",
            "DELETE FROM designacoes_avaliacao WHERE hackathon_id = ANY(:hs)",
            "ALTER TABLE comunicados ENABLE TRIGGER tg_comunicado_protegido",
            "ALTER TABLE comunicado_destinatarios ENABLE TRIGGER"
            " tg_comunicado_destinatario_protegido",
        ),
        {"atores": atores, "hs": edicoes},
    )


@pytest.fixture
def publico(s, sql, c, client):
    """Participantes das 3 equipes, um mentor atribuído, um avaliador designado e quem NÃO
    deve receber (sem equipe na edição, de outra edição)."""
    equipes = s.equipes
    a0, a1 = s.membro(equipes[0]), s.membro(equipes[0])
    b0, c0 = s.membro(equipes[1]), s.membro(equipes[2])
    mentor = s.mentor()
    assert atribuir(client, s, mentor, equipes[0]).status_code == 201
    avaliador = c.novo_ator("COMITE_CIENTIFICO")
    proposta = sql("SELECT id FROM submissoes WHERE equipe_id=:e", e=equipes[0])[0]["id"]
    sql(
        "INSERT INTO designacoes_avaliacao(submissao_id,hackathon_id,avaliador_id)"
        " VALUES(:p,:h,:a)",
        p=proposta,
        h=s.h,
        a=avaliador["id"],
    )
    outra = c.edicao()
    return SimpleNamespace(
        a0=a0,
        a1=a1,
        b0=b0,
        c0=c0,
        mentor=mentor,
        avaliador=avaliador,
        sem_equipe=s.mentor(),  # mentor sem atribuição: sem vínculo com a edição
        de_outra_edicao=s.membro(outra.equipes[0], outra),
        outra=outra,
        participantes={str(u["id"]) for u in (a0, a1, b0, c0)},
    )


def objeto(valor):
    """JSONB lido por SQL puro pode chegar como texto, conforme o codec da conexão."""
    return json.loads(valor) if isinstance(valor, str) else valor


def ids(*usuarios):
    return {str(u["id"]) for u in usuarios}


def rodar(coro_fn):
    """Executa com sessão e conexão próprias (equivale a um processo que acabou de subir)."""

    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                return await coro_fn(db)
        finally:
            await engine.dispose()

    return asyncio.run(main())


def publicar_ate(agora, h):
    return rodar(lambda db: publicar_agendados(db, agora, hackathon_id=h))


def falhar_para(monkeypatch, usuario_id):
    """`notificar` devolve None (como na falha real) quando o lote inclui este usuário."""
    real = servico.notificar

    async def falso(db, usuario_ids, *args, **kwargs):
        usuario_ids = list(usuario_ids)
        if usuario_id in usuario_ids:
            return None
        return await real(db, usuario_ids, *args, **kwargs)

    monkeypatch.setattr(servico, "notificar", falso)
    return real


# ---------- acesso e isolamento ----------


def test_sem_token_401(client, s):
    assert client.get(rota(s.h)).status_code == 401
    assert client.post(rota(s.h), json={}).status_code == 401


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "MENTOR", "COMITE_CIENTIFICO", "COMITE_TECNICO"])
def test_papel_errado_403_em_todas_as_rotas(client, s, c, papel):
    comunicado = c.novo()
    quem = headers(c.novo_ator(papel))
    for metodo, caminho in (
        ("post", rota(s.h)),
        ("get", rota(s.h)),
        ("get", rota(s.h, comunicado["id"])),
        ("patch", rota(s.h, comunicado["id"])),
        ("post", rota(s.h, comunicado["id"], "agendar")),
        ("post", rota(s.h, comunicado["id"], "publicar")),
        ("post", rota(s.h, comunicado["id"], "cancelar")),
        ("get", rota(s.h, comunicado["id"], "destinatarios")),
    ):
        resposta = client.request(metodo.upper(), caminho, headers=quem, json={})
        assert resposta.status_code == 403, (metodo, caminho)


def test_dev_acessa(c):
    assert c.criar(quem=c.novo_ator("DEV")).status_code == 201


def test_organizador_de_outra_organizacao_nao_acessa(client, s, sql, c, organizacao):
    comunicado = c.novo()
    dona, outra = organizacao(), organizacao()
    sql("UPDATE hackathon SET organizacao_id=:o WHERE id=:h", o=dona, h=s.h)
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=dona, u=s.organizador["id"])
    estranho = c.novo_ator()
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=outra, u=estranho["id"])
    assert c.criar(quem=estranho).status_code == 403
    assert client.get(rota(s.h), headers=headers(estranho)).status_code == 403
    assert client.get(rota(s.h, comunicado["id"]), headers=headers(estranho)).status_code == 403
    assert c.publicar(comunicado, quem=estranho).status_code == 403
    assert c.estado(comunicado) == "RASCUNHO"
    assert c.criar().status_code == 201  # o Organizador da própria organização segue acessando


def test_comunicado_de_outra_edicao_e_404(client, s, c):
    comunicado = c.novo()
    outra = c.edicao()
    resposta = client.get(rota(outra.h, comunicado["id"]), headers=headers(c.ator))
    assert resposta.status_code == 404
    assert c.publicar(comunicado, h=outra.h).status_code == 404
    assert client.get(rota(s.h, uuid4()), headers=headers(c.ator)).status_code == 404
    assert c.criar(h=uuid4()).status_code == 404


def test_historico_filtra_por_edicao_e_estado(client, s, c):
    primeiro, segundo = c.novo(), c.novo()
    c.novo(h=c.edicao().h)
    assert c.agendar(segundo).status_code == 200
    todos = client.get(rota(s.h), headers=headers(c.ator))
    assert {i["id"] for i in todos.json()} == {primeiro["id"], segundo["id"]}
    assert todos.headers["X-Total-Count"] == "2"
    agendados = client.get(rota(s.h), headers=headers(c.ator), params={"estado": "AGENDADO"})
    assert [i["id"] for i in agendados.json()] == [segundo["id"]]
    pagina = client.get(rota(s.h), headers=headers(c.ator), params={"limite": 1})
    assert len(pagina.json()) == 1 and pagina.headers["X-Total-Count"] == "2"


# ---------- validação do conteúdo e do segmento ----------


@pytest.mark.parametrize(
    "extra",
    [
        {"titulo": " "},
        {"titulo": "x" * 151},
        {"corpo": "x" * 5001},
        {"corpo": "<b>negrito</b>"},
        {"corpo": "veja <script>alert(1)</script>"},
        {"titulo": "<a href='x'>link</a>"},
        {"canais": ["EMAIL"]},
        {"canais": ["PLATAFORMA", "EMAIL"]},
        {"segmento": {"papeis": ["ORGANIZADOR"]}},
        {"segmento": {"papeis": []}},
        {"segmento": {"desconhecido": 1}},
        {"segmento": {"papeis": ["MENTOR"], "equipe_ids": [str(uuid4())]}},
        {"segmento": {"papeis": ["COMITE_TECNICO"], "etapa": ["HOMOLOGADA"]}},
    ],
)
def test_conteudo_invalido_422(c, extra):
    assert c.criar(**extra).status_code == 422


def test_texto_simples_com_sinais_e_limites_exatos_ok(c):
    assert (
        c.criar(titulo="x" * 150, corpo="idade < 18 e nota > 7\nlinha 2 " + "y" * 100).status_code
        == 201
    )
    assert c.criar(corpo="z" * 5000).status_code == 201


def test_canal_plataforma_explicito_e_padrao(c):
    assert c.novo(canais=["PLATAFORMA"])["canais"] == ["PLATAFORMA"]
    assert c.novo()["canais"] == ["PLATAFORMA"]


def test_tema_equipe_e_trilha_precisam_ser_da_edicao(sql, s, c):
    outra = c.edicao()
    tema_de_fora = sql("SELECT id FROM temas WHERE hackathon_id=:h", h=outra.h)[0]["id"]
    assert c.criar(segmento={"tema_ids": [str(tema_de_fora)]}).status_code == 404
    assert c.criar(segmento={"equipe_ids": [str(outra.equipes[0])]}).status_code == 404
    assert c.criar(segmento={"tema_ids": [str(uuid4())]}).status_code == 404
    assert c.criar(segmento={"trilha_codigos": ["inexistente"]}).status_code == 422
    tema = sql("SELECT id FROM temas WHERE hackathon_id=:h", h=s.h)[0]["id"]
    assert c.criar(segmento={"tema_ids": [str(tema)]}).status_code == 201


def test_editar_rascunho(client, s, c):
    comunicado = c.novo()
    resposta = client.patch(
        rota(s.h, comunicado["id"]),
        headers=headers(c.ator),
        json={"titulo": "Novo título", "segmento": {"papeis": ["MENTOR"]}},
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["titulo"] == "Novo título"
    assert resposta.json()["segmento"] == {"papeis": ["MENTOR"]}
    invalido = client.patch(
        rota(s.h, comunicado["id"]), headers=headers(c.ator), json={"corpo": "<i>x</i>"}
    )
    assert invalido.status_code == 422
    sem_canal = client.patch(
        rota(s.h, comunicado["id"]), headers=headers(c.ator), json={"canais": ["EMAIL"]}
    )
    assert sem_canal.status_code == 422


# ---------- segmentos corretos ----------


def publicado(c, **segmento):
    comunicado = c.novo(segmento=segmento)
    resposta = c.publicar(comunicado)
    assert resposta.status_code == 200, resposta.text
    return comunicado, resposta.json()


def test_edicao_inteira_alcanca_so_quem_tem_vinculo(c, publico):
    comunicado, resposta = publicado(c)
    esperado = publico.participantes | ids(publico.mentor, publico.avaliador)
    assert c.destinatarios(comunicado) == esperado
    assert set(c.avisos(comunicado)) == esperado
    assert resposta["estado"] == "PUBLICADO"
    assert resposta["total_destinatarios"] == len(esperado) == resposta["entregues"]
    fora = ids(publico.sem_equipe, publico.de_outra_edicao, c.ator)
    assert not fora & set(c.avisos(comunicado))


@pytest.mark.parametrize(
    ("segmento", "quem"),
    [
        ({"papeis": ["PARTICIPANTE"]}, lambda p: p.participantes),
        ({"papeis": ["MENTOR"]}, lambda p: ids(p.mentor)),
        ({"papeis": ["COMITE_CIENTIFICO"]}, lambda p: ids(p.avaliador)),
        ({"papeis": ["MENTOR", "COMITE_CIENTIFICO"]}, lambda p: ids(p.mentor, p.avaliador)),
        ({"situacao_equipe": ["HOMOLOGADA"]}, lambda p: p.participantes),
        ({"etapa": ["HOMOLOGADA"]}, lambda p: p.participantes),
        ({"etapa": ["PROPOSTA_ENVIADA"]}, lambda p: p.participantes),
        ({"etapa": ["PROPOSTA_APROVADA"]}, lambda p: ids(p.a0, p.a1, p.b0)),
        ({"etapa": ["INSCRICAO_CONCLUIDA"]}, lambda p: set()),
    ],
)
def test_segmentos(c, publico, segmento, quem):
    esperado = quem(publico)
    comunicado = c.novo(segmento=segmento)
    resposta = c.publicar(comunicado)
    if not esperado:
        assert resposta.status_code == 422  # segmento vazio
        return
    assert resposta.status_code == 200, resposta.text
    assert c.destinatarios(comunicado) == esperado
    assert set(c.avisos(comunicado)) == esperado


def test_segmento_por_equipe_e_tema(sql, s, c, publico):
    equipe = publicado(c, equipe_ids=[str(s.equipes[0])])[0]
    assert c.destinatarios(equipe) == ids(publico.a0, publico.a1)
    tema = sql("SELECT id FROM temas WHERE hackathon_id=:h", h=s.h)[0]["id"]
    por_tema = publicado(c, tema_ids=[str(tema)])[0]
    assert c.destinatarios(por_tema) == publico.participantes
    sem_proposta = sql(
        "INSERT INTO temas(hackathon_id,titulo,ativo) VALUES(:h,'Sem proposta',true) RETURNING id",
        h=s.h,
    )[0]["id"]
    vazio = c.novo(segmento={"tema_ids": [str(sem_proposta)]})
    assert c.publicar(vazio).status_code == 422


def test_segmento_por_situacao_da_equipe(sql, s, c, publico):
    sql("UPDATE equipes SET situacao='EM_FORMACAO' WHERE id=:e", e=s.equipes[2])
    homologadas = publicado(c, situacao_equipe=["HOMOLOGADA"])[0]
    assert c.destinatarios(homologadas) == ids(publico.a0, publico.a1, publico.b0)
    em_formacao = publicado(c, situacao_equipe=["EM_FORMACAO"])[0]
    assert c.destinatarios(em_formacao) == ids(publico.c0)


def test_usuario_inativo_ou_pendente_nao_recebe(sql, c, publico):
    sql("UPDATE usuarios SET ativo=false WHERE id=:u", u=publico.a1["id"])
    sql("UPDATE usuarios SET situacao_conta='PENDENTE' WHERE id=:u", u=publico.b0["id"])
    comunicado, _ = publicado(c, papeis=["PARTICIPANTE"])
    assert c.destinatarios(comunicado) == ids(publico.a0, publico.c0)


def test_mentor_com_atribuicao_encerrada_nao_recebe(sql, c, publico):
    sql(
        "UPDATE atribuicoes_mentor SET encerrada_em=now(), encerrada_por=:u,"
        " motivo_encerramento='Fim' WHERE mentor_id=:m",
        m=publico.mentor["id"],
        u=c.ator["id"],
    )
    assert c.publicar(c.novo(segmento={"papeis": ["MENTOR"]})).status_code == 422


def test_outra_edicao_nao_recebe_nem_ve(client, s, c, publico):
    comunicado, _ = publicado(c)
    assert str(publico.de_outra_edicao["id"]) not in c.avisos(comunicado)
    lista = client.get("/me/notificacoes", headers=headers(publico.de_outra_edicao))
    assert [i for i in lista.json() if i["tipo"] == "COMUNICADO"] == []
    na_outra = client.get(rota(publico.outra.h), headers=headers(c.ator))
    assert comunicado["id"] not in {i["id"] for i in na_outra.json()}


def test_quem_entra_depois_da_publicacao_nao_recebe(s, c, publico):
    comunicado, _ = publicado(c)
    novo = s.membro(s.equipes[1])
    assert c.publicar(comunicado).status_code == 200
    assert str(novo["id"]) not in c.avisos(comunicado)
    assert str(novo["id"]) not in c.destinatarios(comunicado)


# ---------- o que o usuário vê ----------


def test_aviso_aparece_na_central_do_usuario(client, s, c, publico):
    comunicado = c.novo(titulo="Prorrogação", corpo="O prazo mudou.\nVeja o cronograma.")
    assert c.publicar(comunicado).status_code == 200
    lista = client.get(
        "/me/notificacoes", headers=headers(publico.a0), params={"tipo": "COMUNICADO"}
    )
    assert lista.status_code == 200, lista.text
    [item] = lista.json()
    assert item["tipo"] == "COMUNICADO"
    assert item["titulo"] == "Prorrogação"
    assert item["mensagem"] == "O prazo mudou.\nVeja o cronograma."
    assert item["referencia"] == {"tipo": "COMUNICADO", "id": comunicado["id"]}
    assert item["dados"] == {"comunicado_id": comunicado["id"], "hackathon_id": str(s.h)}
    assert item["lida_em"] is None


def test_corpo_de_5000_caracteres_cabe_na_central(client, c, publico):
    comunicado = c.novo(corpo="é" * 5000)
    assert c.publicar(comunicado).status_code == 200
    lista = client.get(
        "/me/notificacoes", headers=headers(publico.a0), params={"tipo": "COMUNICADO"}
    )
    assert lista.json()[0]["mensagem"] == "é" * 5000


# ---------- publicação: idempotência e concorrência ----------


def test_publicar_duas_vezes_nao_duplica(c, publico):
    comunicado = c.novo()
    primeira = c.publicar(comunicado)
    segunda = c.publicar(comunicado)
    assert (primeira.status_code, segunda.status_code) == (200, 200)
    assert primeira.json()["publicado_em"] == segunda.json()["publicado_em"]
    assert primeira.json()["publicado_por"] == str(c.ator["id"])
    avisos = c.avisos(comunicado)
    assert len(avisos) == len(set(avisos)) == len(c.destinatarios(comunicado))


def test_publicacao_concorrente_cria_um_aviso_por_usuario(c, publico):
    comunicado = c.novo()
    barreira = Barrier(2)

    def disparar(_):
        barreira.wait()
        return c.publicar(comunicado).status_code

    with ThreadPoolExecutor(2) as pool:
        codigos = list(pool.map(disparar, range(2)))
    assert set(codigos) <= {200, 409} and 200 in codigos
    avisos = c.avisos(comunicado)
    assert len(avisos) == len(set(avisos)) == len(c.destinatarios(comunicado))
    assert c.publicar(comunicado).status_code == 200
    assert c.estado(comunicado) == "PUBLICADO"


def test_agendador_e_publicacao_manual_nao_duplicam(c, publico, s):
    comunicado = c.novo()
    assert c.agendar(comunicado).status_code == 200
    c.agendado_para(comunicado)
    assert c.publicar(comunicado).status_code == 200
    assert publicar_ate(BASE, s.h) == 0  # já estava publicado
    avisos = c.avisos(comunicado)
    assert len(avisos) == len(set(avisos)) == len(c.destinatarios(comunicado))


def test_segmento_vazio_e_acima_do_limite_recusam_sem_gravar(monkeypatch, c, publico):
    vazio = c.novo(segmento={"papeis": ["COMITE_TECNICO"]})
    assert c.publicar(vazio).status_code == 422
    monkeypatch.setattr(settings, "COMUNICADO_MAX_DESTINATARIOS", 1)
    grande = c.novo()
    assert c.publicar(grande).status_code == 422
    for comunicado in (vazio, grande):
        assert c.estado(comunicado) == "RASCUNHO"
        assert c.destinatarios(comunicado) == set() and c.avisos(comunicado) == []


def test_limite_exato_publica(monkeypatch, c, publico):
    total = len(publico.participantes)
    monkeypatch.setattr(settings, "COMUNICADO_MAX_DESTINATARIOS", total)
    assert c.publicar(c.novo(segmento={"papeis": ["PARTICIPANTE"]})).status_code == 200


# ---------- agendamento com relógio controlável ----------


def test_agendar_valida_a_data(c):
    comunicado = c.novo()
    passado = datetime.now(UTC) - timedelta(minutes=1)
    assert c.agendar(comunicado, passado).status_code == 422
    sem_fuso = c.acao("agendar", comunicado, agendado_para="2040-06-10T15:00:00")
    assert sem_fuso.status_code == 422
    assert c.estado(comunicado) == "RASCUNHO"
    resposta = c.agendar(comunicado)
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "AGENDADO"
    assert resposta.json()["agendado_por"] == str(c.ator["id"])


def test_publica_no_horario_nunca_antes(c, publico, s):
    comunicado = c.novo()
    assert c.agendar(comunicado).status_code == 200
    c.agendado_para(comunicado)
    assert publicar_ate(BASE - SEGUNDO, s.h) == 0
    assert c.estado(comunicado) == "AGENDADO" and c.avisos(comunicado) == []
    assert publicar_ate(BASE, s.h) == 1
    assert c.estado(comunicado) == "PUBLICADO"
    assert set(c.avisos(comunicado)) == c.destinatarios(comunicado)
    linha = c.novo()  # outro, ainda no futuro, não é tocado
    assert c.agendar(linha).status_code == 200
    c.agendado_para(linha, BASE + timedelta(days=1))
    assert publicar_ate(BASE, s.h) == 0 and c.estado(linha) == "AGENDADO"


def test_rodada_repetida_nao_duplica_e_registra_autoria(sql, c, publico, s):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    assert publicar_ate(BASE, s.h) == 1
    assert publicar_ate(BASE + timedelta(hours=1), s.h) == 0
    avisos = c.avisos(comunicado)
    assert len(avisos) == len(set(avisos))
    linha = sql(
        "SELECT publicado_por, publicado_em, agendado_por FROM comunicados WHERE id=:c",
        c=comunicado["id"],
    )[0]
    assert linha["publicado_por"] is None  # o agendador, não uma pessoa
    assert linha["publicado_em"] == BASE
    assert linha["agendado_por"] == c.ator["id"]


def test_executar_rodada_do_agendador_publica_comunicados(c, publico, s):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    rodar(lambda db: executar_rodada(db, BASE, hackathon_id=s.h))
    assert c.estado(comunicado) == "PUBLICADO"
    rodar(lambda db: executar_rodada(db, BASE, hackathon_id=s.h))
    avisos = c.avisos(comunicado)
    assert len(avisos) == len(set(avisos))


def test_cancelar_antes_da_hora(c, publico, s):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    resposta = c.acao("cancelar", comunicado)
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["estado"] == "CANCELADO" and corpo["cancelado_por"] == str(c.ator["id"])
    assert publicar_ate(BASE + timedelta(days=1), s.h) == 0
    assert c.avisos(comunicado) == [] and c.estado(comunicado) == "CANCELADO"
    assert c.publicar(comunicado).status_code == 409
    assert c.agendar(comunicado).status_code == 409
    assert c.acao("cancelar", comunicado).status_code == 409


def test_cancelar_rascunho_e_cancelar_publicado(c, publico):
    assert c.acao("cancelar", c.novo()).status_code == 200
    comunicado = c.novo()
    assert c.publicar(comunicado).status_code == 200
    assert c.acao("cancelar", comunicado).status_code == 409
    assert c.estado(comunicado) == "PUBLICADO"


# ---------- falha parcial e retry ----------


def test_falha_parcial_isola_o_usuario_e_o_retry_completa(monkeypatch, c, publico, s):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    ruim = publico.b0["id"]
    real = falhar_para(monkeypatch, ruim)
    assert publicar_ate(BASE, s.h) == 0
    assert c.estado(comunicado) == "AGENDADO"
    esperado = c.destinatarios(comunicado)
    assert set(c.avisos(comunicado)) == esperado - {str(ruim)}
    monkeypatch.setattr(servico, "notificar", real)
    assert publicar_ate(BASE + SEGUNDO, s.h) == 1
    assert c.estado(comunicado) == "PUBLICADO"
    avisos = c.avisos(comunicado)
    assert len(avisos) == len(set(avisos)) and set(avisos) == esperado


def test_retry_nao_inclui_quem_entrou_no_segmento_depois(monkeypatch, c, publico, s):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    falhar_para(monkeypatch, publico.b0["id"])
    publicar_ate(BASE, s.h)
    fixados = c.destinatarios(comunicado)
    entrou_depois = s.membro(s.equipes[1])
    monkeypatch.undo()
    publicar_ate(BASE + SEGUNDO, s.h)
    assert c.destinatarios(comunicado) == fixados
    assert str(entrou_depois["id"]) not in c.avisos(comunicado)
    assert set(c.avisos(comunicado)) == fixados


def test_publicacao_manual_parcial_fica_agendada_para_o_agendador(monkeypatch, c, publico, s):
    comunicado = c.novo()
    ruim = publico.a0["id"]
    real = falhar_para(monkeypatch, ruim)
    resposta = c.publicar(comunicado)
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "AGENDADO"
    assert resposta.json()["entregues"] == resposta.json()["total_destinatarios"] - 1
    assert c.acao("cancelar", comunicado).status_code == 409  # a publicação já começou
    monkeypatch.setattr(servico, "notificar", real)
    assert publicar_ate(datetime.now(UTC) + timedelta(minutes=1), s.h) == 1
    assert c.estado(comunicado) == "PUBLICADO"
    assert len(c.avisos(comunicado)) == len(c.destinatarios(comunicado))


def test_falha_em_lote_cai_para_savepoint_por_usuario(monkeypatch, c, publico):
    chamadas = []
    real = servico.notificar

    async def falso(db, usuario_ids, *args, **kwargs):
        usuario_ids = list(usuario_ids)
        chamadas.append(len(usuario_ids))
        if len(usuario_ids) > 1:
            return None  # o lote falha; os avisos individuais passam
        return await real(db, usuario_ids, *args, **kwargs)

    monkeypatch.setattr(servico, "notificar", falso)
    comunicado = c.novo()
    assert c.publicar(comunicado).status_code == 200
    assert chamadas[0] == len(c.destinatarios(comunicado)) and set(chamadas[1:]) == {1}
    assert c.estado(comunicado) == "PUBLICADO"
    assert len(c.avisos(comunicado)) == len(c.destinatarios(comunicado))


# ---------- edição encerrada ----------


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_edicao_encerrada_recusa_criar_agendar_e_publicar(sql, c, publico, s, status):
    rascunho = c.novo()
    sql("UPDATE hackathon SET status=CAST(:s AS status_hackathon) WHERE id=:h", s=status, h=s.h)
    assert c.criar().status_code == 409
    assert c.agendar(rascunho).status_code == 409
    assert c.publicar(rascunho).status_code == 409
    assert c.estado(rascunho) == "RASCUNHO" and c.avisos(rascunho) == []


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_agendado_em_edicao_encerrada_vira_cancelado(sql, c, publico, s, status):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    sql("UPDATE hackathon SET status=CAST(:s AS status_hackathon) WHERE id=:h", s=status, h=s.h)
    assert publicar_ate(BASE, s.h) == 0
    linha = sql(
        "SELECT estado, cancelado_por, cancelado_em FROM comunicados WHERE id=:c",
        c=comunicado["id"],
    )[0]
    assert linha["estado"] == "CANCELADO" and linha["cancelado_por"] is None
    assert linha["cancelado_em"] == BASE
    assert c.avisos(comunicado) == []


def test_publicado_continua_idempotente_com_a_edicao_encerrada(sql, c, publico, s):
    comunicado = c.novo()
    assert c.publicar(comunicado).status_code == 200
    sql("UPDATE hackathon SET status='FINALIZADO' WHERE id=:h", h=s.h)
    assert c.publicar(comunicado).status_code == 200


# ---------- correção ----------


def test_correcao_so_de_publicado_da_mesma_edicao(s, c, publico):
    rascunho = c.novo()
    outra = c.edicao()
    s.membro(outra.equipes[0], outra)
    de_outra = c.novo(h=outra.h)
    assert c.publicar(de_outra, h=outra.h).status_code == 200
    original = c.novo()
    assert c.publicar(original).status_code == 200
    assert c.criar(corrige_comunicado_id=rascunho["id"]).status_code == 409
    assert c.criar(corrige_comunicado_id=str(uuid4())).status_code == 409
    assert c.criar(corrige_comunicado_id=de_outra["id"]).status_code == 409
    valido = c.criar(corrige_comunicado_id=original["id"])
    assert valido.status_code == 201
    assert valido.json()["corrige_comunicado_id"] == original["id"]


# ---------- imutabilidade ----------


def test_nao_edita_depois_de_agendar_ou_publicar(client, s, c, publico):
    agendado, publicado_ = c.novo(), c.novo()
    c.agendar(agendado)
    c.publicar(publicado_)
    for comunicado in (agendado, publicado_):
        resposta = client.patch(
            rota(s.h, comunicado["id"]), headers=headers(c.ator), json={"titulo": "Mudou"}
        )
        assert resposta.status_code == 409
    assert c.agendar(publicado_).status_code == 409


def test_banco_recusa_alterar_ou_apagar_publicado(sql, c, publico):
    comunicado = c.novo()
    c.publicar(comunicado)
    usuario = next(iter(c.destinatarios(comunicado)))
    for comando in (
        "UPDATE comunicados SET titulo='Outro' WHERE id=:c",
        "UPDATE comunicados SET estado='CANCELADO', cancelado_em=now() WHERE id=:c",
        "DELETE FROM comunicados WHERE id=:c",
        "DELETE FROM comunicado_destinatarios WHERE comunicado_id=:c",
        "UPDATE comunicado_destinatarios SET criado_em=now() WHERE comunicado_id=:c",
    ):
        with pytest.raises(DBAPIError):
            sql(comando, c=comunicado["id"])
    assert (
        sql("SELECT titulo FROM comunicados WHERE id=:c", c=comunicado["id"])[0]["titulo"]
        == "Aviso"
    )
    assert usuario in c.destinatarios(comunicado)


def test_banco_recusa_apagar_rascunho_e_mudar_conjunto_fixado(sql, c, publico, monkeypatch):
    rascunho = c.novo()
    with pytest.raises(DBAPIError):
        sql("DELETE FROM comunicados WHERE id=:c", c=rascunho["id"])
    parcial = c.novo()
    falhar_para(monkeypatch, publico.a0["id"])
    c.publicar(parcial)
    for comando in (
        "UPDATE comunicados SET corpo='Outro' WHERE id=:c",
        "UPDATE comunicados SET total_destinatarios=1 WHERE id=:c",
        "UPDATE comunicados SET estado='CANCELADO', cancelado_em=now() WHERE id=:c",
    ):
        with pytest.raises(DBAPIError):
            sql(comando, c=parcial["id"])


def test_banco_recusa_canal_de_email(sql, c):
    comunicado = c.novo()
    with pytest.raises(DBAPIError):
        sql("UPDATE comunicados SET canais=ARRAY['EMAIL'] WHERE id=:c", c=comunicado["id"])


# ---------- privacidade ----------


def test_nenhuma_resposta_traz_email_nem_lista(client, s, c, publico):
    comunicado = c.novo()
    c.publicar(comunicado)
    respostas = [
        client.get(rota(s.h, comunicado["id"]), headers=headers(c.ator)),
        client.get(rota(s.h), headers=headers(c.ator)),
        client.get(rota(s.h, comunicado["id"], "destinatarios"), headers=headers(c.ator)),
        client.get("/me/notificacoes", headers=headers(publico.a0)),
    ]
    for resposta in respostas:
        assert resposta.status_code == 200
        assert "@" not in resposta.text
    minha_central = respostas[-1].text
    for outro in (publico.a1, publico.b0, publico.mentor):
        assert str(outro["id"]) not in minha_central
    detalhe = respostas[0].json()
    assert "destinatarios" not in detalhe and isinstance(detalhe["total_destinatarios"], int)


def test_lista_administrativa_paginada_e_auditada(client, sql, s, c, publico):
    comunicado = c.novo()
    c.publicar(comunicado)
    url = rota(s.h, comunicado["id"], "destinatarios")
    todos = client.get(url, headers=headers(c.ator))
    assert todos.status_code == 200
    assert all(set(i) == {"usuario_id", "nome"} for i in todos.json())
    assert {i["usuario_id"] for i in todos.json()} == c.destinatarios(comunicado)
    total = todos.headers["X-Total-Count"]
    assert total == str(len(c.destinatarios(comunicado)))
    pagina = client.get(url, headers=headers(c.ator), params={"limite": 2, "deslocamento": 1})
    assert len(pagina.json()) == 2 and pagina.headers["X-Total-Count"] == total
    for invalido in ({"limite": 0}, {"limite": 101}, {"deslocamento": -1}):
        assert client.get(url, headers=headers(c.ator), params=invalido).status_code == 422
    eventos = sql(
        "SELECT depois FROM eventos_auditoria WHERE referencia_id=:c"
        " AND acao='COMUNICADO_DESTINATARIOS_CONSULTADOS'",
        c=comunicado["id"],
    )
    assert len(eventos) == 2  # as consultas válidas; as recusadas (422) não chegam ao serviço
    for evento in eventos:
        assert set(objeto(evento["depois"])) <= {"limite", "deslocamento"}


def test_participante_nao_acessa_destinatarios(client, s, c, publico):
    comunicado = c.novo()
    c.publicar(comunicado)
    url = rota(s.h, comunicado["id"], "destinatarios")
    assert client.get(url, headers=headers(publico.a0)).status_code == 403


# ---------- auditoria e autoria ----------


def test_auditoria_sem_titulo_nem_corpo(sql, c, publico):
    comunicado = c.novo(titulo="Titulo secreto xyz", corpo="Corpo secreto xyz")
    c.agendar(comunicado)
    c.publicar(comunicado)
    c.acao("cancelar", comunicado)  # recusado: já começou
    eventos = sql(
        "SELECT acao, fluxo, ator_id, depois FROM eventos_auditoria WHERE referencia_id=:c"
        " ORDER BY sequencia",
        c=comunicado["id"],
    )
    assert [e["acao"] for e in eventos] == [
        "COMUNICADO_CRIADO",
        "COMUNICADO_AGENDADO",
        "COMUNICADO_PUBLICADO",
    ]
    assert {e["fluxo"] for e in eventos} == {"COMUNICACAO"}
    assert {e["ator_id"] for e in eventos} == {c.ator["id"]}
    texto = json.dumps([objeto(e["depois"]) for e in eventos])
    assert "secreto" not in texto and "@" not in texto
    assert objeto(eventos[-1]["depois"])["total_destinatarios"] == len(c.destinatarios(comunicado))


def test_auditoria_da_publicacao_do_agendador_e_da_plataforma(sql, c, publico, s):
    comunicado = c.novo()
    c.agendar(comunicado)
    c.agendado_para(comunicado)
    publicar_ate(BASE, s.h)
    evento = sql(
        "SELECT ator_id FROM eventos_auditoria WHERE referencia_id=:c"
        " AND acao='COMUNICADO_PUBLICADO'",
        c=comunicado["id"],
    )
    assert evento[0]["ator_id"] is None


# ---------- chat e e-mail ----------


def test_comunicado_nao_gera_email_nem_aviso_de_chat(sql, c, publico):
    usuarios = [publico.a0["id"], publico.mentor["id"], publico.avaliador["id"]]
    antes = sql("SELECT count(*) AS n FROM emails_outbox WHERE usuario_id = ANY(:u)", u=usuarios)
    comunicado = c.novo()
    assert c.publicar(comunicado).status_code == 200
    depois = sql("SELECT count(*) AS n FROM emails_outbox WHERE usuario_id = ANY(:u)", u=usuarios)
    assert depois[0]["n"] == antes[0]["n"]
    tipos = sql(
        "SELECT DISTINCT tipo FROM notificacoes WHERE chave_idempotencia=:k",
        k=f"comunicado:{comunicado['id']}",
    )
    assert [t["tipo"] for t in tipos] == ["COMUNICADO"]
