"""BE-S6-06: avisos in-app da mentoria (RF39, RF40, RF43, RF60, RF65) sem e-mail, sem excesso."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.models import EntregaMentoria
from app.services import notificacao_mentoria
from app.services.notificacao_mentoria import avisar_submissao_final
from tests.test_atribuicoes_mentor import headers, s, substituir, url
from tests.test_chat_mentoria import _limpeza  # apaga o chat, que é imutável
from tests.test_painel_mentor import acompanhar, calendario, organizacao

__all__ = ["s", "calendario", "organizacao", "_limpeza"]  # fixtures reaproveitadas


@pytest.fixture(autouse=True)
def _limpeza_mentoria(s, calendario, fila_vazia, sql):
    """Depende de `s` e `calendario` para rodar antes da limpeza deles. Apaga o que os testes
    criam pela API (marcos, entregas, submissões finais) das edições "Mentoria", mesmo quando o
    teste falha: o `finally` roda sempre, e sem isso o teardown de `s` quebra e deixa edições e
    usuários para trás. O chat, que é imutável, é limpo pela fixture `_limpeza` importada."""
    try:
        yield
    finally:
        edicoes = "(SELECT id FROM hackathon WHERE nome = 'Mentoria')"
        for tabela in ("submissoes_finais", "entregas_mentoria", "marcos_mentoria"):
            sql(f"DELETE FROM {tabela} WHERE hackathon_id IN {edicoes}")


@pytest.fixture
def cenario(client, s, sql):
    """Equipes 0 e 1 (elegíveis) com mentor e líder; a equipe 2 não foi aprovada."""
    mentores = [s.mentor(), s.mentor()]
    atribuicoes = [acompanhar(client, s, mentores[n], s.equipes[n]) for n in range(2)]
    lideres = [s.membro(s.equipes[n]) for n in range(2)]
    for lider in lideres:
        sql("UPDATE membros_equipe SET funcao='LIDER' WHERE usuario_id=:u", u=lider["id"])
    colegas = [s.membro(s.equipes[n]) for n in range(2)]
    reprovado = s.membro(s.equipes[2])
    return type(
        "C",
        (),
        {
            "mentores": mentores,
            "atribuicoes": atribuicoes,
            "lideres": lideres,
            "colegas": colegas,
            "reprovado": reprovado,
        },
    )


def avisos(sql, usuario, referencia=None):
    consulta = (
        "SELECT chave_idempotencia, tipo, titulo, mensagem, dados, referencia_tipo, lida_em"
        " FROM notificacoes WHERE usuario_id=:u"
    )
    if referencia:
        consulta += " AND referencia_tipo=:r"
    return sql(consulta + " ORDER BY criado_em, id", u=usuario["id"], r=referencia)


def entregar(client, lider, equipe, marco, descricao="Segredo da entrega"):
    return client.post(
        f"/equipes/{equipe}/mentoria/entregas",
        headers=headers(lider),
        json={"marco_id": str(marco), "descricao": descricao},
    )


def mudar_prazo(client, s, marco, dias, **extras):
    prazo = datetime.now(UTC) + timedelta(days=dias)
    return client.patch(
        f"/admin/hackathons/{s.h}/mentoria/marcos/{marco}",
        headers=headers(s.cientifico),
        json={"data_limite": prazo.isoformat(), **extras},
    )


def emails(sql):
    return sql("SELECT count(*) AS n FROM emails_outbox")[0]["n"]


# ---------- entrega parcial (RF39) ----------


def test_entrega_parcial_avisa_so_o_mentor_vigente(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    antes = emails(sql)
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201

    [aviso] = avisos(sql, cenario.mentores[0], "ENTREGA_MENTORIA")
    assert aviso["tipo"] == "MENTOR" and aviso["lida_em"] is None
    assert aviso["chave_idempotencia"].startswith("entrega_mentoria:")
    assert aviso["dados"] == {"equipe_id": str(s.equipes[0]), "marco_id": str(marco)}
    assert "Segredo" not in str(aviso)
    # Ninguém mais: nem a equipe, nem o mentor da outra equipe, nem a equipe reprovada.
    for outro in (
        cenario.lideres[0],
        cenario.colegas[0],
        cenario.mentores[1],
        cenario.lideres[1],
        cenario.reprovado,
    ):
        assert avisos(sql, outro, "ENTREGA_MENTORIA") == []
    assert emails(sql) == antes  # só in-app


def test_entrega_repetida_nao_duplica_o_aviso(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 409
    assert len(avisos(sql, cenario.mentores[0], "ENTREGA_MENTORIA")) == 1


def test_entregas_simultaneas_da_mesma_equipe_geram_um_aviso(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    barreira = Barrier(2)

    def enviar(_):
        barreira.wait(timeout=10)
        return entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(enviar, [1, 2])) == [201, 409]
    assert len(avisos(sql, cenario.mentores[0], "ENTREGA_MENTORIA")) == 1


def test_entrega_sem_mentor_vigente_nao_avisa_ninguem(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    encerrar = client.post(
        url(s.equipes[0]) + "/encerrar",
        headers=headers(s.cientifico),
        json={"atribuicao_atual_id": cenario.atribuicoes[0]["id"], "motivo": "Fim"},
    )
    assert encerrar.status_code == 200
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201
    assert avisos(sql, cenario.mentores[0], "ENTREGA_MENTORIA") == []


def test_mentor_substituido_nao_recebe_a_entrega_e_o_novo_sim(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    novo = s.mentor()
    assert substituir(client, s, novo, cenario.atribuicoes[0]).status_code == 200
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201
    assert avisos(sql, cenario.mentores[0], "ENTREGA_MENTORIA") == []
    assert len(avisos(sql, novo, "ENTREGA_MENTORIA")) == 1


def test_falha_ao_notificar_nao_derruba_a_entrega(client, s, cenario, calendario, sql, monkeypatch):
    async def falha(*_args, **_kwargs):
        raise RuntimeError("central indisponível")

    monkeypatch.setattr("app.services.notificacao.inserir_ignorando_repetidas", falha)
    marco = calendario.marco("Protótipo", 5)
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201
    assert avisos(sql, cenario.mentores[0], "ENTREGA_MENTORIA") == []
    assert sql("SELECT 1 FROM entregas_mentoria WHERE equipe_id=:e", e=s.equipes[0])


# ---------- submissão final ----------


def test_submissao_final_avisa_so_o_mentor_vigente(client, s, cenario, calendario, sql):
    marco = calendario.marco("Final", 6, tipo="FINAL")
    entrega = EntregaMentoria(
        marco_id=marco,
        equipe_id=s.equipes[0],
        hackathon_id=s.h,
        enviado_por=cenario.lideres[0]["id"],
        enviado_em=datetime.now(UTC),
        data_limite_no_envio=datetime.now(UTC),
        descricao="Final",
    )

    async def avisar(repetir):
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                for _ in range(repetir):
                    await avisar_submissao_final(db, entrega)
                await db.commit()
        finally:
            await engine.dispose()

    asyncio.run(avisar(2))  # o mesmo evento repetido não duplica
    [aviso] = avisos(sql, cenario.mentores[0], "SUBMISSAO_FINAL_MENTORIA")
    assert aviso["chave_idempotencia"] == f"submissao_final_mentoria:{s.equipes[0]}"
    assert aviso["dados"] == {"equipe_id": str(s.equipes[0]), "marco_id": str(marco)}
    for outro in (cenario.lideres[0], cenario.mentores[1], cenario.colegas[1]):
        assert avisos(sql, outro, "SUBMISSAO_FINAL_MENTORIA") == []


# ---------- prazo de marco (RF65) ----------


def test_prazo_alterado_sem_entregas_avisa_equipes_elegiveis_e_mentores(
    client, s, cenario, calendario, sql, usuario_no_banco
):
    marco = calendario.marco("Protótipo", 5)
    outra_edicao = s.edicao()
    de_fora = s.membro(outra_edicao.equipes[0], ed=outra_edicao)
    mentor_de_fora = s.mentor(ed=outra_edicao)
    antes = emails(sql)

    assert mudar_prazo(client, s, marco, 6).status_code == 200

    esperados = [
        cenario.lideres[0],
        cenario.colegas[0],
        cenario.lideres[1],
        cenario.colegas[1],
        *cenario.mentores,
    ]
    for usuario in esperados:
        [aviso] = avisos(sql, usuario, "MARCO_MENTORIA")
        assert aviso["tipo"] == "MENTOR" and aviso["lida_em"] is None
        assert aviso["dados"] == {"marco_id": str(marco), "hackathon_id": str(s.h)}
    # Equipe reprovada, outra edição e quem não é de nenhuma equipe ficam de fora.
    for fora in (cenario.reprovado, de_fora, mentor_de_fora, s.cientifico):
        assert avisos(sql, fora, "MARCO_MENTORIA") == []
    assert emails(sql) == antes


def test_prazo_alterado_pula_integrantes_de_equipe_que_ja_entregou(
    client, s, cenario, calendario, sql
):
    marco = calendario.marco("Protótipo", 5)
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201
    assert mudar_prazo(client, s, marco, 7).status_code == 200

    # Equipe 0 já entregou: os integrantes não são avisados, mas o mentor vigente é.
    for pulado in (cenario.lideres[0], cenario.colegas[0]):
        assert avisos(sql, pulado, "MARCO_MENTORIA") == []
    assert len(avisos(sql, cenario.mentores[0], "MARCO_MENTORIA")) == 1
    # Equipe 1 ainda não entregou.
    for usuario in (cenario.lideres[1], cenario.colegas[1], cenario.mentores[1]):
        assert len(avisos(sql, usuario, "MARCO_MENTORIA")) == 1


def test_prazo_a_b_a_gera_tres_avisos_distintos(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    for dias in (8, 5, 8):
        assert mudar_prazo(client, s, marco, dias).status_code == 200
    lista = avisos(sql, cenario.colegas[0], "MARCO_MENTORIA")
    assert len(lista) == 3
    assert len({a["chave_idempotencia"] for a in lista}) == 3
    assert all(a["chave_idempotencia"].startswith(f"marco_prazo:{marco}:") for a in lista)


def test_alteracoes_simultaneas_do_prazo_geram_um_aviso_por_alteracao(
    client, s, cenario, calendario, sql
):
    marco = calendario.marco("Protótipo", 5)
    barreira = Barrier(2)

    def alterar(dias):
        barreira.wait(timeout=10)
        return mudar_prazo(client, s, marco, dias).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(alterar, [8, 9])) == [200, 200]
    lista = avisos(sql, cenario.colegas[1], "MARCO_MENTORIA")
    assert len(lista) == 2 and len({a["chave_idempotencia"] for a in lista}) == 2


def test_mudancas_que_nao_alteram_o_prazo_nao_avisam(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    atual = client.get(
        f"/admin/hackathons/{s.h}/mentoria/marcos/{marco}", headers=headers(s.cientifico)
    ).json()["data_limite"]
    resposta = client.patch(
        f"/admin/hackathons/{s.h}/mentoria/marcos/{marco}",
        headers=headers(s.cientifico),
        json={"titulo": "Novo título", "data_limite": atual},
    )
    assert resposta.status_code == 200
    assert (
        sql(
            "SELECT count(*) AS n FROM notificacoes WHERE tipo='MENTOR' AND "
            "referencia_tipo='MARCO_MENTORIA'"
        )[0]["n"]
        == 0
    )


def test_marco_criado_ou_excluido_nao_avisa(client, s, cenario, sql):
    criado = client.post(
        f"/admin/hackathons/{s.h}/mentoria/marcos",
        headers=headers(s.cientifico),
        json={
            "titulo": "Novo",
            "descricao": "Instruções",
            "data_limite": (datetime.now(UTC) + timedelta(days=5)).isoformat(),
        },
    )
    assert criado.status_code == 201, criado.text
    excluido = client.delete(
        f"/admin/hackathons/{s.h}/mentoria/marcos/{criado.json()['id']}",
        headers=headers(s.cientifico),
    )
    assert excluido.status_code == 204, excluido.text
    assert (
        sql("SELECT count(*) AS n FROM notificacoes WHERE referencia_tipo='MARCO_MENTORIA'")[0]["n"]
        == 0
    )


def test_falha_ao_notificar_nao_derruba_a_mudanca_de_prazo(
    client, s, cenario, calendario, sql, monkeypatch
):
    async def falha(*_args, **_kwargs):
        raise RuntimeError("central indisponível")

    monkeypatch.setattr("app.services.notificacao.inserir_ignorando_repetidas", falha)
    marco = calendario.marco("Protótipo", 5)
    assert mudar_prazo(client, s, marco, 9).status_code == 200
    assert (
        sql("SELECT count(*) AS n FROM notificacoes WHERE referencia_tipo='MARCO_MENTORIA'")[0]["n"]
        == 0
    )


# ---------- mentor substituído ou encerrado ----------


def _preparar_avisos_do_mentor(client, s, cenario, calendario, sql):
    marco = calendario.marco("Protótipo", 5)
    client.post(
        f"/equipes/{s.equipes[0]}/mentoria/chat/mensagens",
        headers=headers(cenario.colegas[0]),
        json={"conteudo": "Olá mentor"},
    )
    assert entregar(client, cenario.lideres[0], s.equipes[0], marco).status_code == 201
    # Aviso da outra equipe do mesmo mentor, que não pode ser silenciado.
    sql(
        "INSERT INTO notificacoes(usuario_id,tipo,titulo,mensagem,dados,referencia_tipo,"
        "referencia_id,chave_idempotencia) VALUES(:u,'CHAT','t','m',CAST(:d AS jsonb),"
        "'CHAT_MENTORIA',:e,'chat_mentoria:outra:0')",
        u=cenario.mentores[0]["id"],
        d=f'{{"equipe_id": "{s.equipes[1]}"}}',
        e=uuid4(),
    )


def test_substituicao_silencia_os_avisos_do_mentor_antigo_e_mantem_o_da_troca(
    client, s, cenario, calendario, sql
):
    _preparar_avisos_do_mentor(client, s, cenario, calendario, sql)
    antigo = cenario.mentores[0]
    assert len(avisos(sql, antigo, "CHAT_MENTORIA")) == 2
    novo = s.mentor()
    assert substituir(client, s, novo, cenario.atribuicoes[0]).status_code == 200

    por_chave = {a["chave_idempotencia"]: a for a in avisos(sql, antigo)}
    chat = next(a for c, a in por_chave.items() if c.startswith(f"chat_mentoria:{s.equipes[0]}"))
    entrega = next(a for c, a in por_chave.items() if c.startswith("entrega_mentoria:"))
    assert chat["lida_em"] is not None and entrega["lida_em"] is not None
    assert por_chave["chat_mentoria:outra:0"]["lida_em"] is None  # outra equipe
    [troca] = [a for a in avisos(sql, antigo) if a["chave_idempotencia"].endswith(":SUBSTITUIDA")]
    assert troca["lida_em"] is None
    # O mentor novo recebe o aviso da troca e começa sem avisos de chat ou de entrega.
    assert len(avisos(sql, novo, "ATRIBUICAO_MENTOR")) == 1
    assert avisos(sql, novo, "CHAT_MENTORIA") == []


def test_encerramento_silencia_os_avisos_do_mentor(client, s, cenario, calendario, sql):
    _preparar_avisos_do_mentor(client, s, cenario, calendario, sql)
    mentor = cenario.mentores[0]
    encerrar = client.post(
        url(s.equipes[0]) + "/encerrar",
        headers=headers(s.cientifico),
        json={"atribuicao_atual_id": cenario.atribuicoes[0]["id"], "motivo": "Fim"},
    )
    assert encerrar.status_code == 200
    por_chave = {a["chave_idempotencia"]: a for a in avisos(sql, mentor)}
    abertos = [c for c, a in por_chave.items() if a["lida_em"] is None]
    assert sorted(abertos) == sorted(
        [
            "chat_mentoria:outra:0",
            next(c for c in por_chave if c.endswith(":ATRIBUIDA")),
            next(c for c in por_chave if c.endswith(":ENCERRADA")),
        ]
    )


def test_falha_ao_silenciar_avisos_preserva_a_troca_de_mentor(
    client, s, cenario, calendario, sql, monkeypatch, caplog
):
    _preparar_avisos_do_mentor(client, s, cenario, calendario, sql)
    antigo, novo = cenario.mentores[0], s.mentor()
    marcar = notificacao_mentoria.marcar_avisos_da_equipe_como_lidos

    async def falhar_apos_marcar(db, mentor_id, equipe_id):
        await marcar(db, mentor_id, equipe_id)
        raise RuntimeError("Falha ao marcar avisos do mentor")

    monkeypatch.setattr(
        notificacao_mentoria, "marcar_avisos_da_equipe_como_lidos", falhar_apos_marcar
    )
    troca = substituir(client, s, novo, cenario.atribuicoes[0])
    assert troca.status_code == 200, troca.text
    vigente = client.get(url(s.equipes[0]), headers=headers(s.cientifico))
    assert vigente.status_code == 200, vigente.text
    assert vigente.json()["mentor_id"] == str(novo["id"])

    [entrega] = avisos(sql, antigo, "ENTREGA_MENTORIA")
    assert entrega["lida_em"] is None
    assert len(avisos(sql, novo, "ATRIBUICAO_MENTOR")) == 1
    assert "Não foi possível silenciar os avisos do mentor" in caplog.text


def test_o_outro_mentor_e_a_equipe_nao_perdem_avisos_na_troca(client, s, cenario, calendario, sql):
    _preparar_avisos_do_mentor(client, s, cenario, calendario, sql)
    assert substituir(client, s, s.mentor(), cenario.atribuicoes[0]).status_code == 200
    # O colega que escreveu não recebe o próprio aviso; o outro mentor segue intacto.
    assert all(a["lida_em"] is None for a in avisos(sql, cenario.mentores[1]))
    assert all(a["lida_em"] is None for a in avisos(sql, cenario.lideres[0], "ATRIBUICAO_MENTOR"))
