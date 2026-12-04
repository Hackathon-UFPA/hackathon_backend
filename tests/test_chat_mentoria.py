"""BE-S6-05: chat privado equipe–mentor com histórico (RF43, RF38, RF60, RN16, Q30)."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier, Event
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.const.config import settings
from app.controllers import chat_mentoria as chat_controller
from app.db.db import async_engine
from tests.test_atribuicoes_mentor import headers, s, substituir
from tests.test_painel_mentor import acompanhar, organizacao

__all__ = ["s", "organizacao"]  # fixtures reaproveitadas

TEXTO = "Bom dia! Podemos revisar o fluxo de cadastro?"


@pytest.fixture(autouse=True)
def _limpeza(s, fila_vazia):
    """Depende de `s` para rodar antes da limpeza dela: mensagens e ponteiros apontam para
    equipes e usuários. O trigger de imutabilidade é contornado só aqui, com
    `session_replication_role` (o banco de testes usa um superusuário)."""
    yield

    async def apagar():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with engine.begin() as conn:
                await conn.execute(text("SET LOCAL session_replication_role = replica"))
                for tabela in ("mensagens_chat_mentoria", "leituras_chat_mentoria"):
                    await conn.execute(
                        text(
                            f"DELETE FROM {tabela} WHERE equipe_id IN (SELECT id FROM equipes"
                            " WHERE hackathon_id IN"
                            " (SELECT id FROM hackathon WHERE nome = 'Mentoria'))"
                        )
                    )
        finally:
            await engine.dispose()

    asyncio.run(apagar())


def rota(equipe, final="mensagens"):
    return f"/equipes/{equipe}/mentoria/chat/{final}"


def enviar(client, usuario, equipe, conteudo=TEXTO, chave=None, **extras):
    cabecalhos = headers(usuario) | ({"Idempotency-Key": chave} if chave else {})
    return client.post(rota(equipe), headers=cabecalhos, json={"conteudo": conteudo, **extras})


def ler(client, usuario, equipe, **params):
    return client.get(rota(equipe), headers=headers(usuario), params=params)


def marcar(client, usuario, equipe, **corpo):
    return client.post(
        rota(equipe, "leitura"), headers=headers(usuario), json=corpo if corpo else None
    )


def nao_lidas(client, usuario, equipe):
    resposta = client.get(rota(equipe, "nao-lidas"), headers=headers(usuario))
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def resumo(client, usuario):
    return client.get("/me/mentoria/chat/resumo", headers=headers(usuario))


def mandar(client, usuario, equipe, conteudo=TEXTO, **extras):
    resposta = enviar(client, usuario, equipe, conteudo, **extras)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


@pytest.fixture
def cenario(client, s):
    """Equipe 0 com mentor vigente e um integrante."""
    mentor = s.mentor()
    atribuicao = acompanhar(client, s, mentor, s.equipes[0])
    integrante = s.membro(s.equipes[0])
    return type("C", (), {"mentor": mentor, "integrante": integrante, "atribuicao": atribuicao})


# ---------- envio e autoria ----------


def test_mentor_e_integrante_conversam(client, s, cenario):
    do_mentor = mandar(client, cenario.mentor, s.equipes[0], "Olá, equipe")
    assert do_mentor["minha"] is True and do_mentor["autor_nome"] == "Mentor Completo"
    assert do_mentor["conteudo"] == "Olá, equipe" and do_mentor["seq"] > 0
    assert "atribuicao_id" not in do_mentor and "autor_id" not in do_mentor
    resposta = mandar(client, cenario.integrante, s.equipes[0], "Olá, mentor")
    assert resposta["seq"] > do_mentor["seq"]

    vistas = ler(client, cenario.integrante, s.equipes[0])
    assert vistas.status_code == 200
    assert [(m["conteudo"], m["minha"]) for m in vistas.json()] == [
        ("Olá, equipe", False),
        ("Olá, mentor", True),
    ]
    assert set(vistas.json()[0]) == {"seq", "autor_nome", "minha", "conteudo", "criado_em"}


def test_autoria_vem_do_jwt(client, s, cenario, sql):
    assert enviar(client, cenario.mentor, s.equipes[0], autor_id=str(uuid4())).status_code == 422
    do_mentor = mandar(client, cenario.mentor, s.equipes[0])
    do_integrante = mandar(client, cenario.integrante, s.equipes[0])
    linhas = {
        r["seq"]: r
        for r in sql(
            "SELECT seq, autor_id, atribuicao_id FROM mensagens_chat_mentoria WHERE equipe_id=:e",
            e=s.equipes[0],
        )
    }
    assert linhas[do_mentor["seq"]]["autor_id"] == cenario.mentor["id"]
    assert str(linhas[do_mentor["seq"]]["atribuicao_id"]) == cenario.atribuicao["id"]
    assert linhas[do_integrante["seq"]]["autor_id"] == cenario.integrante["id"]
    assert linhas[do_integrante["seq"]]["atribuicao_id"] is None


def test_dev_participa(client, s, cenario, usuario_no_banco):
    dev = usuario_no_banco(papel="DEV", senha=None)
    assert enviar(client, dev, s.equipes[0]).status_code == 201
    assert ler(client, dev, s.equipes[0]).status_code == 200


def test_sem_autenticacao(client, s):
    assert client.post(rota(s.equipes[0]), json={"conteudo": "x"}).status_code == 401
    assert client.get(rota(s.equipes[0])).status_code == 401
    assert client.get("/me/mentoria/chat/resumo").status_code == 401


# ---------- privacidade ----------


def _tentativas(client, usuario, equipe):
    return [
        enviar(client, usuario, equipe),
        ler(client, usuario, equipe),
        client.get(rota(equipe, "nao-lidas"), headers=headers(usuario)),
        marcar(client, usuario, equipe),
    ]


def test_quem_nao_participa_recebe_o_404_de_equipe_inexistente(
    client, s, cenario, usuario_no_banco
):
    mandar(client, cenario.mentor, s.equipes[0])
    outro_mentor = s.mentor()
    acompanhar(client, s, outro_mentor, s.equipes[1])
    de_outra_equipe = s.membro(s.equipes[1])
    sem_equipe = usuario_no_banco(senha=None)
    avaliador = usuario_no_banco(papel="COMITE_TECNICO", senha=None)
    de_fora = {
        "gestor científico": s.cientifico,
        "organizador": s.organizador,
        "avaliador": avaliador,
        "outro mentor": outro_mentor,
        "integrante de outra equipe": de_outra_equipe,
        "participante sem equipe": sem_equipe,
    }
    for nome, usuario in de_fora.items():
        reais = _tentativas(client, usuario, s.equipes[0])
        inexistentes = _tentativas(client, usuario, uuid4())
        for real, inexistente in zip(reais, inexistentes, strict=True):
            assert real.status_code == 404, nome
            assert real.json() == inexistente.json(), nome


def test_duas_organizacoes(client, s, cenario, organizacao, sql, usuario_no_banco):
    mandar(client, cenario.mentor, s.equipes[0])
    org_a, org_b = organizacao(), organizacao()
    sql("UPDATE hackathon SET organizacao_id=:o WHERE id=:h", o=org_a, h=s.h)
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=org_a, u=cenario.mentor["id"])
    gestor_b = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=org_b, u=gestor_b["id"])
    mentor_b = s.mentor()
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=org_b, u=mentor_b["id"])

    assert ler(client, cenario.mentor, s.equipes[0]).status_code == 200
    for intruso in (gestor_b, mentor_b):
        assert all(r.status_code == 404 for r in _tentativas(client, intruso, s.equipes[0]))
    # O mentor que sai da organização dona da edição perde a conversa.
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=org_b, u=cenario.mentor["id"])
    assert ler(client, cenario.mentor, s.equipes[0]).status_code == 404
    assert enviar(client, cenario.mentor, s.equipes[0]).status_code == 404


def test_edicao_em_rascunho_preserva_privacidade_do_chat(client, s, cenario, sql):
    equipe = s.equipes[0]
    mandar(client, cenario.mentor, equipe)
    sql("UPDATE hackathon SET status='RASCUNHO' WHERE id=:h", h=s.h)

    restritas = _tentativas(client, cenario.integrante, equipe)
    inexistentes = _tentativas(client, cenario.integrante, uuid4())
    for restrita, inexistente in zip(restritas, inexistentes, strict=True):
        assert restrita.status_code == inexistente.status_code == 404
        assert restrita.json() == inexistente.json()


def test_conta_pendente_recebe_403(client, s, cenario, usuario_no_banco):
    pendente = usuario_no_banco(situacao_conta="PENDENTE", senha=None)
    assert ler(client, pendente, s.equipes[0]).status_code == 403


def test_resumo_so_para_mentor_ou_participante(client, s, cenario):
    assert resumo(client, s.cientifico).status_code == 403
    assert resumo(client, s.organizador).status_code == 403


# ---------- regras de estado ----------


def test_equipe_inelegivel_le_mas_nao_envia(client, s, cenario, sql):
    existente = mandar(client, cenario.mentor, s.equipes[0])
    sql("UPDATE equipes SET situacao='NAO_HOMOLOGADA' WHERE id=:e", e=s.equipes[0])
    assert enviar(client, cenario.mentor, s.equipes[0]).status_code == 409
    assert enviar(client, cenario.integrante, s.equipes[0]).status_code == 409
    lidas = ler(client, cenario.integrante, s.equipes[0])
    assert [m["seq"] for m in lidas.json()] == [existente["seq"]]


def test_equipe_sem_mentor_vigente_le_mas_nao_envia(client, s, cenario):
    mandar(client, cenario.mentor, s.equipes[0])
    encerrar = client.post(
        f"/admin/equipes/{s.equipes[0]}/mentoria/encerrar",
        headers=headers(s.cientifico),
        json={"atribuicao_atual_id": cenario.atribuicao["id"], "motivo": "Fim"},
    )
    assert encerrar.status_code == 200, encerrar.text
    resposta = enviar(client, cenario.integrante, s.equipes[0])
    assert resposta.status_code == 409 and "mentor vigente" in resposta.json()["detail"]
    assert len(ler(client, cenario.integrante, s.equipes[0]).json()) == 1
    # O mentor que perdeu o vínculo não lê nem escreve.
    assert ler(client, cenario.mentor, s.equipes[0]).status_code == 404
    assert enviar(client, cenario.mentor, s.equipes[0]).status_code == 404


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_edicao_encerrada_so_bloqueia_o_envio(client, s, cenario, sql, status):
    existente = mandar(client, cenario.mentor, s.equipes[0])
    sql("UPDATE hackathon SET status=CAST(:s AS status_hackathon) WHERE id=:h", s=status, h=s.h)
    assert enviar(client, cenario.mentor, s.equipes[0]).status_code == 409
    assert enviar(client, cenario.integrante, s.equipes[0]).status_code == 409
    for quem in (cenario.mentor, cenario.integrante):
        assert [m["seq"] for m in ler(client, quem, s.equipes[0]).json()] == [existente["seq"]]
        assert nao_lidas(client, quem, s.equipes[0])["ultima_seq"] == existente["seq"]
        assert resumo(client, quem).status_code == 200
    resposta = marcar(client, cenario.integrante, s.equipes[0])
    assert resposta.status_code == 200 and resposta.json() == {"nao_lidas": 0}


def test_mentor_substituido_perde_acesso_e_o_novo_ve_o_historico(client, s, cenario):
    antiga = mandar(client, cenario.mentor, s.equipes[0], "Do mentor antigo")
    mandar(client, cenario.integrante, s.equipes[0], "Da equipe")
    novo = s.mentor()
    assert substituir(client, s, novo, cenario.atribuicao).status_code == 200

    assert all(r.status_code == 404 for r in _tentativas(client, cenario.mentor, s.equipes[0]))
    historico = ler(client, novo, s.equipes[0]).json()
    assert [m["conteudo"] for m in historico] == ["Do mentor antigo", "Da equipe"]
    assert historico[0]["autor_nome"] == "Mentor Completo" and historico[0]["minha"] is False
    assert historico[0]["seq"] == antiga["seq"]
    # O mentor novo começa com o ponteiro zerado: o histórico da equipe conta como não lido.
    assert nao_lidas(client, novo, s.equipes[0])["nao_lidas"] == 2
    assert enviar(client, novo, s.equipes[0]).status_code == 201


# ---------- tamanho ----------


@pytest.mark.parametrize("conteudo", ["", "   ", "x" * 2001])
def test_conteudo_invalido(client, s, cenario, conteudo):
    assert enviar(client, cenario.mentor, s.equipes[0], conteudo).status_code == 422


def test_campo_ausente_ou_extra(client, s, cenario):
    resposta = client.post(rota(s.equipes[0]), headers=headers(cenario.mentor), json={})
    assert resposta.status_code == 422


def test_conteudo_no_limite_e_aparado(client, s, cenario):
    assert mandar(client, cenario.mentor, s.equipes[0], "x" * 2000)["conteudo"] == "x" * 2000
    assert (
        mandar(client, cenario.mentor, s.equipes[0], "  com bordas  ")["conteudo"] == "com bordas"
    )


# ---------- leitura, cursor e ordem ----------


def _cinco(client, s, cenario):
    return [
        mandar(client, quem, s.equipes[0], f"msg {n}")["seq"]
        for n, quem in enumerate([cenario.mentor, cenario.integrante] * 3)
        if n < 5
    ]


def test_ordem_crescente_e_cursores(client, s, cenario):
    seqs = _cinco(client, s, cenario)
    assert seqs == sorted(seqs) and len(set(seqs)) == 5

    recentes = ler(client, cenario.mentor, s.equipes[0], limite=3).json()
    assert [m["seq"] for m in recentes] == seqs[2:]  # as mais recentes, em ordem crescente

    anteriores = ler(client, cenario.mentor, s.equipes[0], limite=3, antes_de=seqs[2]).json()
    assert [m["seq"] for m in anteriores] == seqs[:2]

    novas = ler(client, cenario.mentor, s.equipes[0], limite=2, depois_de=seqs[1]).json()
    assert [m["seq"] for m in novas] == seqs[2:4]
    assert ler(client, cenario.mentor, s.equipes[0], depois_de=seqs[-1]).json() == []

    todas = ler(client, cenario.mentor, s.equipes[0]).json()
    assert [m["seq"] for m in todas] == seqs


def test_cursores_juntos_ou_invalidos(client, s, cenario):
    mandar(client, cenario.mentor, s.equipes[0])
    juntos = ler(client, cenario.mentor, s.equipes[0], antes_de=10, depois_de=1)
    assert juntos.status_code == 422
    for params in ({"limite": 0}, {"limite": 101}, {"antes_de": -1}, {"depois_de": "x"}):
        assert ler(client, cenario.mentor, s.equipes[0], **params).status_code == 422


def test_cursor_estavel_com_mensagens_no_mesmo_instante(client, s, cenario, sql):
    instante = datetime(2026, 11, 30, 12, tzinfo=UTC)
    for n in range(6):
        sql(
            "INSERT INTO mensagens_chat_mentoria(id,equipe_id,hackathon_id,autor_id,conteudo,"
            "criado_em) VALUES(:i,:e,:h,:a,:c,:t)",
            i=uuid4(),
            e=s.equipes[0],
            h=s.h,
            a=cenario.mentor["id"],
            c=f"empate {n}",
            t=instante,
        )
    vistos: list[str] = []
    cursor = None
    while True:  # de trás para a frente, páginas de 2
        params = {"limite": 2} | ({"antes_de": cursor} if cursor else {})
        pagina = ler(client, cenario.integrante, s.equipes[0], **params).json()
        if not pagina:
            break
        vistos = [m["conteudo"] for m in pagina] + vistos
        cursor = pagina[0]["seq"]
    assert vistos == [f"empate {n}" for n in range(6)]


def test_cada_equipe_tem_a_sua_conversa(client, s, cenario):
    outro = s.mentor()
    acompanhar(client, s, outro, s.equipes[1])
    mandar(client, cenario.mentor, s.equipes[0], "da zero")
    mandar(client, outro, s.equipes[1], "da um")
    assert [m["conteudo"] for m in ler(client, cenario.integrante, s.equipes[0]).json()] == [
        "da zero"
    ]
    assert [m["conteudo"] for m in ler(client, outro, s.equipes[1]).json()] == ["da um"]


# ---------- não lidas e leitura ----------


def test_nao_lidas_e_ponteiro_que_so_avanca(client, s, cenario, sql):
    a, b, c = (mandar(client, cenario.mentor, s.equipes[0], f"m{n}")["seq"] for n in range(3))
    mandar(client, cenario.integrante, s.equipes[0], "minha")  # a própria não conta

    contador = nao_lidas(client, cenario.integrante, s.equipes[0])
    assert contador["nao_lidas"] == 3 and contador["ultima_seq"] > c
    assert nao_lidas(client, cenario.mentor, s.equipes[0])["nao_lidas"] == 1

    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=a).json() == {"nao_lidas": 2}
    # Um valor menor não faz o ponteiro voltar.
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=0).json() == {"nao_lidas": 2}
    ponteiro = sql(
        "SELECT ultima_seq_lida FROM leituras_chat_mentoria WHERE equipe_id=:e AND usuario_id=:u",
        e=s.equipes[0],
        u=cenario.integrante["id"],
    )
    assert [p["ultima_seq_lida"] for p in ponteiro] == [a]
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=b).json() == {"nao_lidas": 1}
    assert marcar(client, cenario.integrante, s.equipes[0]).json() == {"nao_lidas": 0}
    assert nao_lidas(client, cenario.integrante, s.equipes[0])["nao_lidas"] == 0
    # A leitura de um não muda o contador do outro.
    assert nao_lidas(client, cenario.mentor, s.equipes[0])["nao_lidas"] == 1
    mandar(client, cenario.mentor, s.equipes[0])
    assert nao_lidas(client, cenario.integrante, s.equipes[0])["nao_lidas"] == 1


def test_ate_seq_invalido(client, s, cenario):
    ultima = mandar(client, cenario.mentor, s.equipes[0])["seq"]
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=ultima + 1).status_code == 422
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=-1).status_code == 422
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq="x").status_code == 422
    assert marcar(client, cenario.integrante, s.equipes[0], outro=1).status_code == 422
    assert nao_lidas(client, cenario.integrante, s.equipes[0])["nao_lidas"] == 1
    # Na fronteira, vale.
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=ultima).status_code == 200


def test_marcar_lido_sem_mensagens(client, s, cenario):
    assert marcar(client, cenario.integrante, s.equipes[0]).json() == {"nao_lidas": 0}
    assert nao_lidas(client, cenario.integrante, s.equipes[0]) == {"nao_lidas": 0, "ultima_seq": 0}


def test_resumo_agrupado(client, s, cenario):
    outro_integrante = s.membro(s.equipes[1])
    mentor_da_um = cenario.mentor
    acompanhar(client, s, mentor_da_um, s.equipes[1])
    mandar(client, cenario.integrante, s.equipes[0], "a")
    mandar(client, cenario.integrante, s.equipes[0], "b")
    mandar(client, outro_integrante, s.equipes[1], "c")

    corpo = resumo(client, mentor_da_um).json()
    assert corpo["total_nao_lidas"] == 3
    # A equipe com a conversa mais recente vem primeiro.
    assert [e["equipe_id"] for e in corpo["equipes"]] == [str(s.equipes[1]), str(s.equipes[0])]
    assert [e["nao_lidas"] for e in corpo["equipes"]] == [1, 2]
    assert all(e["ultima_mensagem_em"] for e in corpo["equipes"])

    marcar(client, mentor_da_um, s.equipes[0])
    assert resumo(client, mentor_da_um).json()["total_nao_lidas"] == 1

    do_integrante = resumo(client, cenario.integrante).json()
    assert [e["equipe_id"] for e in do_integrante["equipes"]] == [str(s.equipes[0])]
    assert do_integrante["total_nao_lidas"] == 0

    sem_conversa = s.membro(s.equipes[0])
    vazio = resumo(client, sem_conversa).json()["equipes"][0]
    assert vazio["nao_lidas"] == 2 and vazio["ultima_mensagem_em"]


def test_resumo_sem_consulta_por_equipe(client, s, cenario):
    mandar(client, cenario.mentor, s.equipes[0])
    comandos: list[str] = []

    def contar(_conn, _cursor, statement, *_args):
        comandos.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", contar)
    try:
        assert resumo(client, cenario.mentor).status_code == 200
        com_uma = len(comandos)
        comandos.clear()
        acompanhar(client, s, cenario.mentor, s.equipes[1])  # a segunda equipe do mentor
        comandos.clear()
        corpo = resumo(client, cenario.mentor).json()
        com_duas = len(comandos)
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", contar)
    assert len(corpo["equipes"]) == 2
    assert com_uma == com_duas
    assert sum("mensagens_chat_mentoria" in c for c in comandos) == 1


# ---------- imutabilidade ----------


def test_trigger_bloqueia_update_e_delete(client, s, cenario, sql):
    mensagem = mandar(client, cenario.mentor, s.equipes[0])
    with pytest.raises(Exception, match="imutável"):
        sql("UPDATE mensagens_chat_mentoria SET conteudo='x' WHERE seq=:s", s=mensagem["seq"])
    with pytest.raises(Exception, match="imutável"):
        sql("DELETE FROM mensagens_chat_mentoria WHERE seq=:s", s=mensagem["seq"])
    assert ler(client, cenario.mentor, s.equipes[0]).json()[0]["conteudo"] == TEXTO


def test_apagar_equipe_ou_usuario_com_mensagem_e_recusado(client, s, cenario, sql):
    mandar(client, cenario.mentor, s.equipes[0])
    with pytest.raises(Exception, match="foreign key"):
        sql("DELETE FROM equipes WHERE id=:e", e=s.equipes[0])
    with pytest.raises(Exception, match="foreign key"):
        sql("DELETE FROM usuarios WHERE id=:u", u=cenario.mentor["id"])


def test_banco_recusa_conteudo_vazio_e_equipe_de_outra_edicao(client, s, cenario, sql):
    with pytest.raises(Exception, match="ck_mensagens_chat_mentoria_conteudo"):
        sql(
            "INSERT INTO mensagens_chat_mentoria(id,equipe_id,hackathon_id,autor_id,conteudo)"
            " VALUES(:i,:e,:h,:a,'   ')",
            i=uuid4(),
            e=s.equipes[0],
            h=s.h,
            a=cenario.mentor["id"],
        )
    outra = s.edicao()
    with pytest.raises(Exception, match="fk_mensagens_chat_mentoria_equipe_edicao"):
        sql(
            "INSERT INTO mensagens_chat_mentoria(id,equipe_id,hackathon_id,autor_id,conteudo)"
            " VALUES(:i,:e,:h,:a,'oi')",
            i=uuid4(),
            e=s.equipes[0],
            h=outra.h,
            a=cenario.mentor["id"],
        )


# ---------- concorrência ----------


def test_envios_simultaneos_geram_seq_crescentes_e_o_polling_nao_perde_nem_repete(
    client, s, cenario
):
    total_por_autor = 6
    barreira = Barrier(2)
    terminou = Event()
    coletadas: list[int] = []

    def remetente(quem):
        barreira.wait(timeout=10)
        return [
            enviar(client, quem, s.equipes[0], f"{quem['id']} {n}").json()["seq"]
            for n in range(total_por_autor)
        ]

    def poller():
        cursor = 0
        while True:
            fim = terminou.is_set()
            novas = ler(client, cenario.mentor, s.equipes[0], depois_de=cursor, limite=100).json()
            coletadas.extend(m["seq"] for m in novas)
            if novas:
                cursor = novas[-1]["seq"]
            if fim:
                return

    with ThreadPoolExecutor(max_workers=3) as pool:
        leitor = pool.submit(poller)
        envios = [pool.submit(remetente, q) for q in (cenario.mentor, cenario.integrante)]
        seqs = [seq for envio in envios for seq in envio.result(timeout=60)]
        terminou.set()
        leitor.result(timeout=60)

    assert len(seqs) == len(set(seqs)) == 2 * total_por_autor
    # Cada autor vê as próprias seq crescerem (a ordem de commit é a ordem de seq).
    todas = [m["seq"] for m in ler(client, cenario.mentor, s.equipes[0], limite=100).json()]
    assert todas == sorted(seqs)
    # O polling recebeu cada mensagem exatamente uma vez.
    assert coletadas == todas


# ---------- limite de envio ----------


def test_limite_de_envio_por_autor_e_equipe(client, s, cenario, monkeypatch):
    monkeypatch.setattr(settings, "CHAT_MENTORIA_LIMITE_MENSAGENS", 3)
    for n in range(3):
        mandar(client, cenario.mentor, s.equipes[0], f"m{n}")
    bloqueada = enviar(client, cenario.mentor, s.equipes[0], "m3")
    assert bloqueada.status_code == 429
    assert 1 <= int(bloqueada.headers["Retry-After"]) <= settings.CHAT_MENTORIA_JANELA_SEGUNDOS
    # O limite é por autor: o integrante continua enviando.
    assert enviar(client, cenario.integrante, s.equipes[0]).status_code == 201
    # E por equipe: o mesmo mentor em outra equipe não é afetado.
    acompanhar(client, s, cenario.mentor, s.equipes[1])
    assert enviar(client, cenario.mentor, s.equipes[1]).status_code == 201
    # A mensagem recusada não foi gravada.
    conteudos = [m["conteudo"] for m in ler(client, cenario.mentor, s.equipes[0]).json()]
    assert "m3" not in conteudos


# ---------- idempotência ----------


def test_idempotency_key_devolve_a_mensagem_original(client, s, cenario, sql):
    primeira = enviar(client, cenario.mentor, s.equipes[0], chave="chave-1")
    repetida = enviar(client, cenario.mentor, s.equipes[0], chave="chave-1")
    assert (primeira.status_code, repetida.status_code) == (201, 200)
    assert repetida.json() == primeira.json()
    total = sql(
        "SELECT count(*) AS n FROM mensagens_chat_mentoria WHERE equipe_id=:e", e=s.equipes[0]
    )
    assert total[0]["n"] == 1


def test_idempotency_key_com_outro_conteudo_ou_equipe_da_409(client, s, cenario):
    enviar(client, cenario.mentor, s.equipes[0], chave="chave-2")
    assert enviar(client, cenario.mentor, s.equipes[0], "outro", chave="chave-2").status_code == 409
    acompanhar(client, s, cenario.mentor, s.equipes[1])
    assert enviar(client, cenario.mentor, s.equipes[1], chave="chave-2").status_code == 409
    assert enviar(client, cenario.mentor, s.equipes[0], chave="x" * 129).status_code == 422


def test_chave_de_outro_autor_nao_conflita(client, s, cenario):
    assert enviar(client, cenario.mentor, s.equipes[0], chave="mesma").status_code == 201
    assert enviar(client, cenario.integrante, s.equipes[0], chave="mesma").status_code == 201


def test_retry_idempotente_nao_estoura_o_limite(client, s, cenario, monkeypatch):
    monkeypatch.setattr(settings, "CHAT_MENTORIA_LIMITE_MENSAGENS", 2)
    primeira = enviar(client, cenario.mentor, s.equipes[0], chave="retry")
    mandar(client, cenario.mentor, s.equipes[0], "segunda")
    assert enviar(client, cenario.mentor, s.equipes[0], "terceira").status_code == 429
    repetida = enviar(client, cenario.mentor, s.equipes[0], chave="retry")
    assert repetida.status_code == 200 and repetida.json() == primeira.json()


def test_retry_funciona_com_a_edicao_encerrada(client, s, cenario, sql):
    primeira = enviar(client, cenario.mentor, s.equipes[0], chave="antes")
    sql("UPDATE hackathon SET status='FINALIZADO' WHERE id=:h", h=s.h)
    repetida = enviar(client, cenario.mentor, s.equipes[0], chave="antes")
    assert repetida.status_code == 200 and repetida.json() == primeira.json()
    assert enviar(client, cenario.mentor, s.equipes[0], chave="nova").status_code == 409


def test_envios_simultaneos_com_a_mesma_chave(client, s, cenario, sql):
    barreira = Barrier(2)

    def enviar_com_chave(_):
        barreira.wait(timeout=10)
        return enviar(client, cenario.mentor, s.equipes[0], chave="corrida").status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(enviar_com_chave, [1, 2])) == [200, 201]
    total = sql(
        "SELECT count(*) AS n FROM mensagens_chat_mentoria WHERE equipe_id=:e", e=s.equipes[0]
    )
    assert total[0]["n"] == 1


def test_corrida_com_a_mesma_chave_em_equipes_diferentes(client, s, cenario, monkeypatch):
    equipes = s.equipes[:2]
    acompanhar(client, s, cenario.mentor, equipes[1])
    inserir = chat_controller.inserir
    aguardando = asyncio.Event()
    chegaram = 0

    async def inserir_em_paralelo(db, mensagem):
        nonlocal chegaram
        chegaram += 1
        if chegaram == 2:
            aguardando.set()
        # Ambos já consultaram a chave sem encontrá-la, sob locks de equipes diferentes.
        await asyncio.wait_for(aguardando.wait(), timeout=10)
        return await inserir(db, mensagem)

    monkeypatch.setattr(chat_controller, "inserir", inserir_em_paralelo)

    def enviar_com_chave(equipe):
        return enviar(client, cenario.mentor, equipe, chave="chave-em-duas-equipes")

    with ThreadPoolExecutor(max_workers=2) as pool:
        respostas = dict(zip(equipes, pool.map(enviar_com_chave, equipes), strict=True))

    assert sorted(r.status_code for r in respostas.values()) == [201, 409]
    for equipe, resposta in respostas.items():
        historico = ler(client, cenario.mentor, equipe)
        assert historico.status_code == 200
        if resposta.status_code == 201:
            assert historico.json() == [resposta.json()]
        else:
            assert "Idempotency-Key" in resposta.json()["detail"]
            assert historico.json() == []


def test_mentor_substituido_durante_envio_perde_acesso(client, s, cenario, monkeypatch):
    equipe = s.equipes[0]
    novo_mentor = s.mentor()
    autorizacao_inicial = Event()
    retomar = Event()
    travar = chat_controller.travar_equipe

    async def aguardar_substituicao(db, equipe_id):
        autorizacao_inicial.set()
        assert await asyncio.to_thread(retomar.wait, 10)
        await travar(db, equipe_id)

    monkeypatch.setattr(chat_controller, "travar_equipe", aguardar_substituicao)

    with ThreadPoolExecutor(max_workers=1) as pool:
        envio = pool.submit(enviar, client, cenario.mentor, equipe)
        try:
            assert autorizacao_inicial.wait(timeout=10)
            troca = substituir(client, s, novo_mentor, cenario.atribuicao)
            assert troca.status_code == 200, troca.text
        finally:
            retomar.set()
        resposta = envio.result(timeout=10)

    assert resposta.status_code == 404
    historico = ler(client, novo_mentor, equipe)
    assert historico.status_code == 200
    assert historico.json() == []


# ---------- notificação ----------


def avisos(sql, usuario_id=None):
    consulta = (
        "SELECT usuario_id, chave_idempotencia, dados, referencia_tipo, referencia_id, lida_em,"
        " mensagem, titulo FROM notificacoes WHERE tipo='CHAT'"
    )
    if usuario_id is not None:
        return sql(consulta + " AND usuario_id=:u ORDER BY criado_em, id", u=usuario_id)
    return sql(consulta)


def test_envio_sem_outros_destinatarios_grava_mensagem_sem_aviso(client, s, sql):
    mentor = s.mentor()
    equipe = s.equipes[0]
    acompanhar(client, s, mentor, equipe)

    mensagem = mandar(client, mentor, equipe)

    assert ler(client, mentor, equipe).json() == [mensagem]
    assert avisos(sql, mentor["id"]) == []


def test_chat_reverte_insercao_quando_banco_recusa_envio(client, s, cenario, sql, monkeypatch):
    equipe = s.equipes[0]
    inserir = chat_controller.inserir

    async def falhar(db, mensagem):
        await inserir(db, mensagem)
        raise IntegrityError(None, None, Exception("check constraint simulada"))

    with monkeypatch.context() as patch:
        patch.setattr(chat_controller, "inserir", falhar)
        resposta = enviar(client, cenario.mentor, equipe, chave="apos-rollback")

    assert resposta.status_code == 422
    assert ler(client, cenario.mentor, equipe).json() == []
    assert avisos(sql, cenario.integrante["id"]) == []
    nova = mandar(client, cenario.mentor, equipe, chave="apos-rollback")
    assert ler(client, cenario.integrante, equipe).json() == [nova | {"minha": False}]
    assert len(avisos(sql, cenario.integrante["id"])) == 1


@pytest.mark.parametrize("reconsulta_encontra", [True, False])
def test_chat_trata_violacao_de_chave_quando_a_primeira_consulta_nao_encontra(
    client, s, cenario, sql, monkeypatch, reconsulta_encontra
):
    equipe = s.equipes[0]
    original = mandar(client, cenario.mentor, equipe, chave="reconsulta")
    consultar = chat_controller.get_por_chave
    consultas = 0

    async def consulta_atrasada(db, autor_id, chave):
        nonlocal consultas
        consultas += 1
        if consultas == 1 or not reconsulta_encontra:
            return None
        return await consultar(db, autor_id, chave)

    monkeypatch.setattr(chat_controller, "get_por_chave", consulta_atrasada)
    resposta = enviar(client, cenario.mentor, equipe, chave="reconsulta")

    assert consultas == 2
    if reconsulta_encontra:
        assert resposta.status_code == 200
        assert resposta.json() == original
    else:
        assert resposta.status_code == 400
        assert "unique constraint" in resposta.json()["detail"]
    assert ler(client, cenario.mentor, equipe).json() == [original]
    assert len(avisos(sql, cenario.integrante["id"])) == 1


def test_aviso_agrupado_sem_texto_para_os_outros_participantes(client, s, cenario, sql):
    segundo = s.membro(s.equipes[0])
    primeira = mandar(client, cenario.mentor, s.equipes[0], "Texto confidencial da mentoria")
    mandar(client, cenario.mentor, s.equipes[0], "Outra mensagem")

    linhas = avisos(sql)
    assert {a["usuario_id"] for a in linhas} == {cenario.integrante["id"], segundo["id"]}
    assert cenario.mentor["id"] not in {a["usuario_id"] for a in linhas}  # o autor não se avisa
    assert len(linhas) == 2  # um aviso por conversa, não por mensagem
    for aviso in linhas:
        assert aviso["chave_idempotencia"] == f"chat_mentoria:{s.equipes[0]}:0"
        assert aviso["referencia_tipo"] == "CHAT_MENTORIA"
        assert aviso["referencia_id"] == s.equipes[0]
        assert aviso["dados"] == {"equipe_id": str(s.equipes[0])}
        texto = str(aviso).lower()
        assert "confidencial" not in texto and "outra mensagem" not in texto
    assert primeira["seq"] > 0


def test_integrante_avisa_o_mentor(client, s, cenario, sql):
    mandar(client, cenario.integrante, s.equipes[0])
    assert {a["usuario_id"] for a in avisos(sql)} == {cenario.mentor["id"]}


def test_ler_o_chat_marca_o_aviso_e_o_proximo_cria_outro(client, s, cenario, sql):
    mandar(client, cenario.mentor, s.equipes[0], "um")
    [aviso] = avisos(sql, cenario.integrante["id"])
    assert aviso["lida_em"] is None
    ultima = mandar(client, cenario.mentor, s.equipes[0], "dois")["seq"]
    assert len(avisos(sql, cenario.integrante["id"])) == 1  # ainda a mesma chave

    # Leitura parcial: ainda há não lidas, o aviso continua pendente.
    assert marcar(client, cenario.integrante, s.equipes[0], ate_seq=ultima - 1).status_code == 200
    assert avisos(sql, cenario.integrante["id"])[0]["lida_em"] is None
    assert marcar(client, cenario.integrante, s.equipes[0]).json() == {"nao_lidas": 0}
    assert avisos(sql, cenario.integrante["id"])[0]["lida_em"] is not None

    # O ponteiro avançou: a próxima mensagem gera um aviso novo, com outra chave.
    mandar(client, cenario.mentor, s.equipes[0], "três")
    novos = avisos(sql, cenario.integrante["id"])
    assert [a["chave_idempotencia"] for a in novos][-1] == f"chat_mentoria:{s.equipes[0]}:{ultima}"
    assert len(novos) == 2 and novos[-1]["lida_em"] is None


def nao_lidas_na_central(client, usuario):
    resposta = client.get("/me/notificacoes/nao-lidas/contagem", headers=headers(usuario))
    assert resposta.status_code == 200, resposta.text
    return resposta.json()["nao_lidas"]


def test_marcar_lida_na_central_sem_abrir_o_chat_reabre_o_aviso(client, s, cenario, sql):
    mandar(client, cenario.mentor, s.equipes[0], "um")
    [antes] = client.get("/me/notificacoes", headers=headers(cenario.integrante)).json()
    assert nao_lidas_na_central(client, cenario.integrante) == 1
    client.post(
        f"/me/notificacoes/{antes['notificacao_id']}/lida", headers=headers(cenario.integrante)
    )
    assert nao_lidas_na_central(client, cenario.integrante) == 0

    mandar(client, cenario.mentor, s.equipes[0], "dois")
    [aviso] = client.get("/me/notificacoes", headers=headers(cenario.integrante)).json()
    # O mesmo aviso (um por conversa) volta a não lido, com o criado_em renovado.
    assert aviso["notificacao_id"] == antes["notificacao_id"]
    assert aviso["lida_em"] is None and aviso["criado_em"] > antes["criado_em"]
    assert nao_lidas_na_central(client, cenario.integrante) == 1
    # O contador do próprio chat não depende do aviso da central.
    assert nao_lidas(client, cenario.integrante, s.equipes[0])["nao_lidas"] == 2


def test_reabrir_nao_aumenta_o_contador_se_o_aviso_ja_estava_nao_lido(client, s, cenario, sql):
    consulta = "SELECT id, criado_em FROM notificacoes WHERE usuario_id=:u"
    mandar(client, cenario.mentor, s.equipes[0], "um")
    [antes] = sql(consulta, u=cenario.integrante["id"])
    for texto in ("dois", "três"):
        mandar(client, cenario.mentor, s.equipes[0], texto)
    # Já não lido: o comando não toca na linha, então o criado_em não é renovado.
    assert sql(consulta, u=cenario.integrante["id"]) == [antes]
    assert nao_lidas_na_central(client, cenario.integrante) == 1


def test_ler_na_central_nao_quebra_o_aviso_ao_ler_o_chat(client, s, cenario, sql):
    mandar(client, cenario.mentor, s.equipes[0], "um")
    client.post("/me/notificacoes/lidas", headers=headers(cenario.integrante))
    mandar(client, cenario.mentor, s.equipes[0], "dois")
    assert nao_lidas_na_central(client, cenario.integrante) == 1
    assert marcar(client, cenario.integrante, s.equipes[0]).json() == {"nao_lidas": 0}
    assert nao_lidas_na_central(client, cenario.integrante) == 0


def test_reabertura_concorrente_nao_duplica_nem_perde(client, s, cenario, sql):
    mandar(client, cenario.mentor, s.equipes[0], "um")
    sql("UPDATE notificacoes SET lida_em=now() WHERE usuario_id=:u", u=cenario.integrante["id"])
    barreira = Barrier(2)

    def enviar_junto(texto):
        barreira.wait(timeout=10)
        return enviar(client, cenario.mentor, s.equipes[0], texto).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(enviar_junto, ["a", "b"])) == [201, 201]
    [aviso] = avisos(sql, cenario.integrante["id"])
    assert aviso["lida_em"] is None
    assert nao_lidas_na_central(client, cenario.integrante) == 1
    assert nao_lidas(client, cenario.integrante, s.equipes[0])["nao_lidas"] == 3


def test_falha_ao_notificar_nao_derruba_a_mensagem(client, s, cenario, sql, monkeypatch):
    async def falha(*_args, **_kwargs):
        raise RuntimeError("central indisponível")

    monkeypatch.setattr("app.services.notificacao.inserir_ignorando_repetidas", falha)
    resposta = enviar(client, cenario.mentor, s.equipes[0])
    assert resposta.status_code == 201
    assert avisos(sql) == []
    assert len(ler(client, cenario.mentor, s.equipes[0]).json()) == 1


def test_falha_na_consulta_dos_destinatarios_nao_derruba_a_mensagem(
    client, s, cenario, sql, monkeypatch
):
    async def falha(*_args, **_kwargs):
        raise RuntimeError("falha inesperada")

    monkeypatch.setattr("app.services.chat_mentoria.controller.ponteiros", falha)
    assert enviar(client, cenario.mentor, s.equipes[0]).status_code == 201
    assert avisos(sql) == []
    assert len(ler(client, cenario.integrante, s.equipes[0]).json()) == 1


def test_nenhum_email_e_enfileirado(client, s, cenario, sql):
    antes = sql("SELECT count(*) AS n FROM emails_outbox")[0]["n"]  # e-mail da atribuição
    mandar(client, cenario.mentor, s.equipes[0])
    mandar(client, cenario.integrante, s.equipes[0])
    assert sql("SELECT count(*) AS n FROM emails_outbox")[0]["n"] == antes


def test_aviso_aparece_na_central_do_destinatario(client, s, cenario):
    mandar(client, cenario.mentor, s.equipes[0])
    resposta = client.get("/me/notificacoes", headers=headers(cenario.integrante))
    assert resposta.status_code == 200
    [aviso] = [n for n in resposta.json() if n["tipo"] == "CHAT"]
    assert aviso["referencia"] == {"tipo": "CHAT_MENTORIA", "id": str(s.equipes[0])}


# ---------- Swagger ----------


def test_rotas_documentadas_no_swagger(client):
    esquema = client.get("/openapi.json").json()["paths"]
    base = "/equipes/{equipe_id}/mentoria/chat"
    for caminho, metodo in [
        (f"{base}/mensagens", "post"),
        (f"{base}/mensagens", "get"),
        (f"{base}/leitura", "post"),
        (f"{base}/nao-lidas", "get"),
        ("/me/mentoria/chat/resumo", "get"),
    ]:
        operacao = esquema[caminho][metodo]
        assert operacao["tags"] == ["Chat da mentoria"]
        assert operacao["summary"] and operacao["responses"]
    envio = esquema[f"{base}/mensagens"]["post"]
    assert {"200", "201", "404", "409", "422", "429"} <= set(envio["responses"])
    nomes = {p["name"] for p in envio["parameters"]}
    assert "Idempotency-Key" in nomes
    listagem = esquema[f"{base}/mensagens"]["get"]
    assert {"limite", "antes_de", "depois_de"} <= {p["name"] for p in listagem["parameters"]}
