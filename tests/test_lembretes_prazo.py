"""BE-S7-06: lembretes automáticos de prazo (RF60, RF61, RNF13), com relógio controlável."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.controllers import lembretes as controller
from app.jobs import lembretes as job
from app.services import notificacao as servico_notificacao
from app.services.lembretes_prazo import (
    Prazo,
    chave_do_lembrete,
    executar_rodada,
    formatar_prazo,
    janela_vigente,
)
from app.utils import lifespan as ciclo
from tests.test_atribuicoes_mentor import headers, s
from tests.test_painel_mentor import organizacao

__all__ = ["s", "organizacao"]  # fixtures reaproveitadas

BASE = datetime(2030, 6, 10, 15, 0, tzinfo=UTC)  # relógio fixo dos testes
H = timedelta(hours=1)


def rodar(agora, **parametros):
    """Uma rodada com sessão e conexão próprias (equivale a um processo que acabou de subir)."""

    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                return await executar_rodada(db, agora, **parametros)
        finally:
            await engine.dispose()

    return asyncio.run(main())


# ---------- janelas, fuso e chave (sem banco) ----------


@pytest.mark.unit
@pytest.mark.parametrize(
    ("falta_horas", "esperada"),
    [
        (100, None),
        (72.01, None),
        (72, 3),
        (30, 3),
        (24.01, 3),
        (24, 2),
        (10, 2),
        (6.01, 2),
        (6, 1),
        (1, 1),
        (0.01, 1),
        (0, None),  # no instante do prazo nada sai
        (-1, None),  # depois do prazo, nunca
    ],
)
def test_fronteiras_das_janelas_sao_explicitas_e_sem_sobreposicao(falta_horas, esperada):
    assert janela_vigente(BASE + timedelta(hours=falta_horas), BASE) == esperada


@pytest.mark.unit
def test_janela_aceita_datas_sem_fuso_do_banco_como_utc():
    assert janela_vigente((BASE + 5 * H).replace(tzinfo=None), BASE) == 1


@pytest.mark.unit
def test_prazo_aparece_em_belem():
    prazo = datetime(2030, 6, 10, 21, 0, tzinfo=UTC)
    assert (
        formatar_prazo(prazo, "America/Belem") == "10/06/2030 às 18:00 (UTC-03:00, America/Belem)"
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("prazo", "esperado"),
    [
        (
            datetime(2030, 7, 10, 21, 0, tzinfo=UTC),
            "10/07/2030 às 17:00 (UTC-04:00, America/New_York)",
        ),
        (
            datetime(2030, 1, 10, 21, 0, tzinfo=UTC),
            "10/01/2030 às 16:00 (UTC-05:00, America/New_York)",
        ),
    ],
)
def test_fuso_com_horario_de_verao_muda_o_deslocamento_exibido(prazo, esperado):
    assert formatar_prazo(prazo, "America/New_York") == esperado


@pytest.mark.unit
def test_janelas_usam_horas_absolutas_mesmo_na_virada_do_horario_de_verao():
    # Em 2030-03-10 Nova York adianta o relógio: 24 h absolutas separam 12h UTC de 12h UTC,
    # embora o relógio local do fuso mostre 23 h entre os dois instantes.
    prazo = datetime(2030, 3, 11, 12, 0, tzinfo=UTC)
    assert janela_vigente(prazo, prazo - timedelta(hours=24)) == 2
    assert janela_vigente(prazo, prazo - timedelta(hours=24, seconds=1)) == 3


@pytest.mark.unit
def test_chave_usa_o_prazo_em_epoch_e_muda_com_a_prorrogacao():
    ref = uuid4()
    prazo = datetime(2030, 6, 10, 21, 0, tzinfo=UTC)
    chave = chave_do_lembrete(Prazo("MARCO", ref, prazo), 2)
    assert chave == f"prazo:MARCO:{ref}:{int(prazo.timestamp())}:2"
    assert chave_do_lembrete(Prazo("MARCO", ref, prazo + H), 2) != chave
    assert chave_do_lembrete(Prazo("MARCO", ref, prazo), 1) != chave


@pytest.mark.unit
def test_fuso_invalido_na_configuracao_e_recusado():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        type(settings)(LEMBRETES_FUSO="Marte/Olimpo", JWT_SECRET="x" * 32)


# ---------- cenário ----------


@pytest.fixture
def cenario(s, sql, fila_vazia):
    """Equipes 0 e 1 elegíveis (homologadas e aprovadas) e a 2 reprovada, cada uma com um líder e
    um colega. Os marcos são criados em horas a partir de `BASE`. A limpeza roda mesmo se o teste
    falhar, antes da de `s`, que apaga edições e usuários."""
    marcos = []

    def membro(equipe, *, lider=False, ativo=True):
        usuario = s.membro(equipe)
        sql(
            "UPDATE usuarios SET ativo=:a WHERE id=:u",
            a=ativo,
            u=usuario["id"],
        )
        if lider:
            sql("UPDATE membros_equipe SET funcao='LIDER' WHERE usuario_id=:u", u=usuario["id"])
        return usuario

    def marco(horas, titulo="Protótipo", *, h=None):
        marco_id = sql(
            "INSERT INTO marcos_mentoria(id,hackathon_id,titulo,descricao,data_limite)"
            " VALUES(:id,:h,:t,'Instruções',:p) RETURNING id",
            id=uuid4(),
            h=h or s.h,
            t=titulo,
            p=BASE + timedelta(hours=horas),
        )[0]["id"]
        marcos.append(marco_id)
        return marco_id

    def prazo_da_edicao(campo, horas, h=None):
        sql(
            f"UPDATE hackathon SET {campo}=:p WHERE id=:h",
            p=(BASE + timedelta(hours=horas)).replace(tzinfo=None),
            h=h or s.h,
        )

    lideres = [membro(s.equipes[n], lider=True) for n in range(3)]
    colegas = [membro(s.equipes[n]) for n in range(3)]
    try:
        yield SimpleNamespace(
            lideres=lideres,
            colegas=colegas,
            marco=marco,
            membro=membro,
            prazo_da_edicao=prazo_da_edicao,
        )
    finally:
        edicoes = "(SELECT id FROM hackathon WHERE nome = 'Mentoria')"
        sql(f"DELETE FROM entregas_mentoria WHERE hackathon_id IN {edicoes}")
        sql(f"DELETE FROM marcos_mentoria WHERE hackathon_id IN {edicoes}")


def avisos(sql, usuario, tipo="PRAZO"):
    return sql(
        "SELECT chave_idempotencia, titulo, mensagem, dados, referencia_tipo, referencia_id"
        " FROM notificacoes WHERE usuario_id=:u AND tipo=CAST(:t AS tipo_notificacao)"
        " ORDER BY criado_em, id",
        u=usuario["id"],
        t=tipo,
    )


def entregar(sql, marco, equipe, autor):
    sql(
        "INSERT INTO entregas_mentoria(id,marco_id,equipe_id,hackathon_id,enviado_por,enviado_em,"
        "data_limite_no_envio,descricao,referencias)"
        " SELECT :id,m.id,:e,m.hackathon_id,:a,m.data_limite - interval '1 hour',m.data_limite,"
        "'Segredo da entrega','{https://exemplo.com/r}' FROM marcos_mentoria m WHERE m.id=:m",
        id=uuid4(),
        m=marco,
        e=equipe,
        a=autor["id"],
    )


def execucoes(sql, h):
    return sql(
        "SELECT origem, candidatos, enviados, falhas, erro, referencia_agora"
        " FROM execucoes_lembrete WHERE hackathon_id=:h ORDER BY iniciada_em, id",
        h=h,
    )


# ---------- marcos de mentoria ----------


def test_marco_avisa_todos_os_integrantes_so_das_equipes_elegiveis_sem_entrega(s, cenario, sql):
    marco = cenario.marco(30)
    entregar(sql, marco, s.equipes[1], cenario.lideres[1])  # a equipe 1 já cumpriu
    inativo = cenario.membro(s.equipes[0], ativo=False)

    resumos = rodar(BASE, hackathon_id=s.h)

    assert resumos[s.h].candidatos == 2 and resumos[s.h].enviados == 2
    for usuario in (cenario.lideres[0], cenario.colegas[0]):
        [aviso] = avisos(sql, usuario)
        assert aviso["referencia_tipo"] == "MARCO_MENTORIA" and aviso["referencia_id"] == marco
        assert aviso["titulo"] == "Prazo de entrega se aproximando"
        assert "'Protótipo'" in aviso["mensagem"] and "America/Belem" in aviso["mensagem"]
        assert aviso["dados"]["janela"] == 3
        assert aviso["dados"]["equipe_id"] == str(s.equipes[0])
    # Já entregou, reprovada e conta inativa: ninguém avisa.
    for fora in (
        cenario.lideres[1],
        cenario.colegas[1],
        cenario.lideres[2],
        cenario.colegas[2],
        inativo,
    ):
        assert avisos(sql, fora) == []


def test_aviso_so_tem_identificadores_sem_texto_livre_nem_outros_destinatarios(s, cenario, sql):
    marco = cenario.marco(30)
    rodar(BASE, hackathon_id=s.h)

    [aviso] = avisos(sql, cenario.lideres[0])
    prazo = int((BASE + 30 * H).timestamp())
    assert aviso["chave_idempotencia"] == f"prazo:MARCO:{marco}:{prazo}:3"
    assert aviso["dados"] == {
        "tipo_prazo": "MARCO",
        "hackathon_id": str(s.h),
        "referencia_id": str(marco),
        "equipe_id": str(s.equipes[0]),
        "janela": 3,
        "prazo_em": (BASE + 30 * H).isoformat(),
    }
    texto = f"{aviso['titulo']} {aviso['mensagem']}"
    for outro in (cenario.colegas[0], cenario.lideres[1]):
        assert outro["email"] not in texto and str(outro["id"]) not in texto


def test_lembrete_nao_gera_email(s, cenario, sql):
    cenario.marco(30)
    rodar(BASE, hackathon_id=s.h)
    assert sql("SELECT count(*) AS n FROM emails_outbox")[0]["n"] == 0


def test_rodar_duas_vezes_nao_duplica(s, cenario, sql):
    cenario.marco(30)
    primeira = rodar(BASE, hackathon_id=s.h)
    segunda = rodar(BASE + timedelta(minutes=1), hackathon_id=s.h)  # outro processo, outro agora

    assert primeira[s.h].enviados == 4
    assert segunda[s.h].enviados == 0 and segunda[s.h].candidatos == 0
    assert len(avisos(sql, cenario.lideres[0])) == 1
    assert len(execucoes(sql, s.h)) == 1  # a rodada vazia só vai para o log


def test_cada_janela_avisa_uma_vez_e_so_a_vigente(s, cenario, sql):
    cenario.marco(100)
    assert rodar(BASE, hackathon_id=s.h)[s.h].enviados == 0  # faltam 100 h: cedo demais

    for agora, janela in ((BASE + 30 * H, 3), (BASE + 80 * H, 2), (BASE + 95 * H, 1)):
        assert rodar(agora, hackathon_id=s.h)[s.h].enviados == 4, janela
        assert rodar(agora + 10 * timedelta(minutes=1), hackathon_id=s.h)[s.h].enviados == 0
    janelas = [a["dados"]["janela"] for a in avisos(sql, cenario.lideres[0])]
    assert janelas == [3, 2, 1]


def test_nunca_dispara_no_prazo_nem_depois(s, cenario, sql):
    cenario.marco(10)
    for agora in (BASE + 10 * H, BASE + 11 * H, BASE + 500 * H):
        assert rodar(agora, hackathon_id=s.h)[s.h].candidatos == 0
    assert avisos(sql, cenario.lideres[0]) == []


def test_lembrete_perdido_nao_sai_depois_do_prazo_e_na_volta_vale_so_a_janela_atual(
    s, cenario, sql
):
    cenario.marco(100)
    # O app ficou fora do ar das janelas 3 e 2: volta nas últimas horas e só a janela 1 sai.
    rodar(BASE + 97 * H, hackathon_id=s.h)
    assert [a["dados"]["janela"] for a in avisos(sql, cenario.lideres[0])] == [1]


def test_prorrogar_o_prazo_abre_janelas_novas(s, cenario, sql):
    marco = cenario.marco(30)
    rodar(BASE, hackathon_id=s.h)
    sql(
        "UPDATE marcos_mentoria SET data_limite=:p WHERE id=:m",
        p=BASE + 60 * H,
        m=marco,
    )
    rodar(BASE + timedelta(minutes=1), hackathon_id=s.h)
    chaves = [a["chave_idempotencia"] for a in avisos(sql, cenario.lideres[0])]
    assert len(chaves) == 2 and len(set(chaves)) == 2


def test_quem_entrega_antes_da_proxima_janela_nao_recebe_mais(s, cenario, sql):
    marco = cenario.marco(30)
    rodar(BASE, hackathon_id=s.h)
    entregar(sql, marco, s.equipes[0], cenario.lideres[0])
    rodar(BASE + 10 * H, hackathon_id=s.h)  # janela 2, mas a pendência foi cumprida
    assert len(avisos(sql, cenario.colegas[0])) == 1


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO", "RASCUNHO"])
def test_edicao_encerrada_cancelada_ou_rascunho_nao_gera_lembrete(s, cenario, sql, status):
    cenario.marco(30)
    cenario.prazo_da_edicao("propostas_fim", 30)
    sql("UPDATE hackathon SET status=CAST(:st AS status_hackathon) WHERE id=:h", st=status, h=s.h)
    assert rodar(BASE, hackathon_id=s.h) == {}
    assert avisos(sql, cenario.lideres[0]) == []


def test_equipe_desfeita_ou_fora_do_fluxo_nao_recebe(s, cenario, sql):
    cenario.marco(30)
    sql("UPDATE equipes SET situacao='NAO_HOMOLOGADA' WHERE id=:e", e=s.equipes[0])
    rodar(BASE, hackathon_id=s.h)
    assert avisos(sql, cenario.lideres[0]) == []
    assert len(avisos(sql, cenario.lideres[1])) == 1


# ---------- propostas e inscrições ----------


def test_propostas_avisam_todos_os_integrantes_de_equipes_sem_proposta_enviada(s, cenario, sql):
    cenario.prazo_da_edicao("propostas_fim", 30)
    sql(
        "UPDATE submissoes SET status='RASCUNHO', enviado_em=NULL WHERE equipe_id=:e",
        e=s.equipes[1],
    )
    sql("DELETE FROM resultados_proposta WHERE equipe_id=:e", e=s.equipes[2])
    sql("DELETE FROM submissoes WHERE equipe_id=:e", e=s.equipes[2])

    rodar(BASE, hackathon_id=s.h)

    for usuario in (cenario.lideres[1], cenario.colegas[1], cenario.lideres[2], cenario.colegas[2]):
        [aviso] = avisos(sql, usuario)
        assert aviso["referencia_tipo"] == "HACKATHON" and aviso["referencia_id"] == s.h
        assert aviso["dados"]["tipo_prazo"] == "PROPOSTAS"
    assert avisos(sql, cenario.lideres[0]) == [] and avisos(sql, cenario.colegas[0]) == []


def test_inscricao_nao_concluida_avisa_so_o_lider(s, cenario, sql):
    cenario.prazo_da_edicao("inscricoes_fim", 30)
    equipe = sql(
        "INSERT INTO equipes(hackathon_id,nome,situacao) VALUES(:h,'Em formação','EM_FORMACAO')"
        " RETURNING id",
        h=s.h,
    )[0]["id"]
    lider = cenario.membro(equipe, lider=True)
    colega = cenario.membro(equipe)

    rodar(BASE, hackathon_id=s.h)

    [aviso] = avisos(sql, lider)
    assert aviso["dados"]["tipo_prazo"] == "INSCRICOES"
    assert avisos(sql, colega) == []
    # Equipes já inscritas (aguardando ou homologadas) não têm pendência de inscrição.
    assert avisos(sql, cenario.lideres[0]) == []


# ---------- isolamento, falhas e registro ----------


def test_rodada_da_edicao_nao_toca_nas_outras_e_a_geral_atende_todas(s, cenario, sql):
    outra = s.edicao()
    sql("UPDATE equipes SET situacao='HOMOLOGADA' WHERE hackathon_id=:h", h=outra.h)
    de_outra = s.membro(outra.equipes[0], ed=outra)
    cenario.marco(30)
    cenario.marco(30, h=outra.h)

    rodar(BASE, hackathon_id=s.h)
    assert avisos(sql, de_outra) == []

    rodar(BASE + timedelta(minutes=1))  # sem escopo: todas as edições ativas
    [aviso] = avisos(sql, de_outra)
    assert aviso["dados"]["hackathon_id"] == str(outra.h)
    assert len(avisos(sql, cenario.lideres[0])) == 1  # sem repetir a edição já avisada


def test_falha_ao_gravar_e_registrada_e_a_proxima_rodada_refaz(s, cenario, sql, monkeypatch):
    cenario.marco(30)

    async def quebrado(*args, **kwargs):
        raise RuntimeError("banco indisponível")

    with monkeypatch.context() as m:
        m.setattr(servico_notificacao, "inserir_ignorando_repetidas", quebrado)
        resumos = rodar(BASE, hackathon_id=s.h)

    assert resumos[s.h].enviados == 0 and resumos[s.h].falhas == 2  # uma por equipe
    assert avisos(sql, cenario.lideres[0]) == []
    [registro] = execucoes(sql, s.h)
    assert registro["falhas"] == 2 and registro["erro"] == "FalhaAoGravarAviso"
    assert "banco indisponível" not in str(registro)

    retry = rodar(BASE + timedelta(minutes=1), hackathon_id=s.h)  # retry natural
    assert retry[s.h].enviados == 4 and retry[s.h].falhas == 0
    assert len(avisos(sql, cenario.lideres[0])) == 1


def test_falha_num_prazo_nao_impede_os_demais(s, cenario, sql, monkeypatch):
    cenario.marco(30)
    cenario.prazo_da_edicao("propostas_fim", 30)

    async def quebrado(*args, **kwargs):
        raise RuntimeError("consulta quebrada")

    monkeypatch.setattr(controller, "pendentes_de_proposta", quebrado)
    resumos = rodar(BASE, hackathon_id=s.h)

    assert resumos[s.h].falhas == 1 and resumos[s.h].enviados == 4  # o marco saiu
    [registro] = execucoes(sql, s.h)
    assert registro["erro"] == "RuntimeError"


def test_so_grava_execucao_com_candidatos_ou_falhas(s, cenario, sql):
    assert rodar(BASE, hackathon_id=s.h)[s.h].candidatos == 0
    assert execucoes(sql, s.h) == []
    cenario.marco(30)
    rodar(BASE, hackathon_id=s.h)
    [registro] = execucoes(sql, s.h)
    assert (registro["candidatos"], registro["enviados"], registro["falhas"]) == (4, 4, 0)
    assert registro["origem"] == "AGENDADOR" and registro["referencia_agora"] == BASE


# ---------- trava e concorrência ----------


def test_rodada_com_trava_ocupada_nao_espera_nem_duplica(s, cenario, sql):
    cenario.marco(30)

    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with (
                AsyncSession(engine, expire_on_commit=False) as dona,
                AsyncSession(engine, expire_on_commit=False) as outra,
            ):
                assert await controller.adquirir_trava_da_rodada(dona)
                assert await executar_rodada(outra, BASE, hackathon_id=s.h) is None
                await dona.rollback()  # libera a trava
                return await executar_rodada(outra, BASE, hackathon_id=s.h)
        finally:
            await engine.dispose()

    resumos = asyncio.run(main())
    assert resumos[s.h].enviados == 4
    assert len(avisos(sql, cenario.lideres[0])) == 1


def test_rodadas_simultaneas_nao_duplicam_avisos(s, cenario, sql):
    cenario.marco(30)

    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:

            async def uma():
                async with AsyncSession(engine, expire_on_commit=False) as db:
                    return await executar_rodada(db, BASE, hackathon_id=s.h)

            return await asyncio.gather(*(uma() for _ in range(4)))
        finally:
            await engine.dispose()

    resultados = asyncio.run(main())
    assert sum(r[s.h].enviados for r in resultados if r is not None) == 4
    assert len(avisos(sql, cenario.lideres[0])) == 1
    assert len(avisos(sql, cenario.colegas[0])) == 1


# ---------- endpoints ----------


def agora_real_mais(horas):
    return datetime.now(UTC) + timedelta(hours=horas)


def test_execucoes_e_disparo_manual_do_organizador(client, s, cenario, sql):
    marco = sql(
        "INSERT INTO marcos_mentoria(id,hackathon_id,titulo,descricao,data_limite)"
        " VALUES(:id,:h,'Agora','x',:p) RETURNING id",
        id=uuid4(),
        h=s.h,
        p=agora_real_mais(5),
    )[0]["id"]
    assert marco
    base = f"/admin/hackathons/{s.h}/lembretes"

    primeira = client.post(f"{base}/executar", headers=headers(s.organizador))
    assert primeira.status_code == 200, primeira.text
    assert primeira.json() == {"candidatos": 4, "enviados": 4, "falhas": 0}
    repetida = client.post(f"{base}/executar", headers=headers(s.organizador))
    assert repetida.json() == {"candidatos": 0, "enviados": 0, "falhas": 0}  # idempotente
    assert len(avisos(sql, cenario.lideres[0])) == 1

    lista = client.get(f"{base}/execucoes", headers=headers(s.organizador))
    assert lista.status_code == 200 and lista.headers["X-Total-Count"] == "1"
    [item] = lista.json()
    assert item["origem"] == "MANUAL" and item["enviados"] == 4 and item["hackathon_id"] == str(s.h)
    assert set(item) == {
        "id",
        "hackathon_id",
        "origem",
        "referencia_agora",
        "iniciada_em",
        "concluida_em",
        "candidatos",
        "enviados",
        "falhas",
        "erro",
    }


def test_disparo_manual_com_rodada_em_andamento_responde_409(client, s, monkeypatch):
    async def ocupada(db):
        return False

    monkeypatch.setattr(controller, "adquirir_trava_da_rodada", ocupada)
    resposta = client.post(
        f"/admin/hackathons/{s.h}/lembretes/executar", headers=headers(s.organizador)
    )
    assert resposta.status_code == 409


def test_permissoes_dos_endpoints(client, s, cenario, organizacao, sql, usuario_no_banco):
    base = f"/admin/hackathons/{s.h}/lembretes"
    for metodo, caminho in (("get", "/execucoes"), ("post", "/executar")):
        chamar = getattr(client, metodo)
        assert chamar(base + caminho).status_code == 401
        assert chamar(base + caminho, headers=headers(cenario.lideres[0])).status_code == 403
        assert chamar(base + caminho, headers=headers(s.cientifico)).status_code == 403
        inexistente = f"/admin/hackathons/{uuid4()}/lembretes{caminho}"
        assert chamar(inexistente, headers=headers(s.organizador)).status_code == 404

    # Organizador de outra organização não enxerga nem dispara a edição alheia.
    dona, outra = organizacao(), organizacao()
    sql("UPDATE hackathon SET organizacao_id=:o WHERE id=:h", o=dona, h=s.h)
    estranho = usuario_no_banco(papel="ORGANIZADOR")
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=outra, u=estranho["id"])
    assert client.get(f"{base}/execucoes", headers=headers(estranho)).status_code == 403
    assert client.post(f"{base}/executar", headers=headers(estranho)).status_code == 403
    assert (
        sql("SELECT count(*) AS n FROM execucoes_lembrete WHERE hackathon_id=:h", h=s.h)[0]["n"]
        == 0
    )


# ---------- agendador (loop) ----------


@pytest.mark.unit
def test_loop_chama_a_rodada_com_o_agora_injetado_e_para_pelo_evento(monkeypatch):
    chamadas = []
    parar = asyncio.Event()

    class Sessao:
        async def __aenter__(self):
            return "db"

        async def __aexit__(self, *args):
            return False

    async def rodada(db, agora):
        chamadas.append((db, agora))
        if len(chamadas) == 2:
            parar.set()  # o desligamento interrompe a espera do intervalo
        return {}

    monkeypatch.setattr(job, "executar_rodada", rodada)
    # Intervalo mínimo: a espera entre rodadas termina por timeout sem dormir de verdade.
    monkeypatch.setattr(job.settings, "LEMBRETES_INTERVALO_SEGUNDOS", 0.001)
    relogio = iter([BASE, BASE + H])

    asyncio.run(job.worker_de_lembretes(parar, agora=lambda: next(relogio), sessao=Sessao))

    assert chamadas == [("db", BASE), ("db", BASE + H)]


@pytest.mark.unit
def test_loop_sobrevive_a_erro_e_nao_roda_se_ja_foi_desligado(monkeypatch, caplog):
    chamadas = []

    class Sessao:
        async def __aenter__(self):
            return "db"

        async def __aexit__(self, *args):
            return False

    async def rodada(db, agora):
        chamadas.append(agora)
        parar.set()
        raise RuntimeError("falha da rodada")

    parar = asyncio.Event()
    monkeypatch.setattr(job, "executar_rodada", rodada)
    with caplog.at_level(logging.ERROR):
        asyncio.run(job.worker_de_lembretes(parar, agora=lambda: BASE, sessao=Sessao))
    assert chamadas == [BASE]
    assert "Falha ao executar a rodada de lembretes" in caplog.messages

    chamadas.clear()
    asyncio.run(job.worker_de_lembretes(parar, agora=lambda: BASE, sessao=Sessao))  # já desligado
    assert chamadas == []


@pytest.mark.unit
@pytest.mark.parametrize("ativo", [True, False])
def test_lifespan_so_sobe_o_agendador_quando_ativo(monkeypatch, ativo):
    eventos = []

    async def worker(parar):
        eventos.append("início")
        await parar.wait()
        eventos.append("parada")

    async def fechar():
        eventos.append("fechado")

    monkeypatch.setattr(ciclo.settings, "EMAIL_WORKER_ATIVO", False)
    monkeypatch.setattr(ciclo.settings, "LEMBRETES_WORKER_ATIVO", ativo)
    monkeypatch.setattr(ciclo, "worker_de_lembretes", worker)
    monkeypatch.setattr(ciclo, "async_engine", SimpleNamespace(dispose=fechar))

    async def main():
        async with ciclo.lifespan(FastAPI()):
            await asyncio.sleep(0)

    asyncio.run(main())
    assert eventos == (["início", "parada"] if ativo else []) + ["fechado"]
