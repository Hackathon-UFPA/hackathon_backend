"""BE-S6-08: versões, concorrência, isolamento e validação sem rede externa."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pypdf import PdfWriter
from sqlalchemy import event, func, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel import select

from app.const.config import settings
from app.db.db import async_engine
from app.models import VersaoSubmissaoFinal
from app.services import mentoria
from tests.conftest import limpar_versoes_finais
from tests.test_atribuicoes_mentor import headers, s, substituir
from tests.test_painel_mentor import acompanhar, calendario, organizacao

__all__ = ["s", "calendario", "organizacao"]

INSERIR_COPIA = """
    INSERT INTO versoes_submissao_final(
        entrega_id, submissao_id, numero, repositorio_url, repositorio_validado_em,
        relatorio_pdf, enviado_por, enviado_em, data_limite_no_envio, conteudo_hash
    ) SELECT entrega_id, submissao_id, numero + 1, repositorio_url, repositorio_validado_em,
             relatorio_pdf, enviado_por, enviado_em, data_limite_no_envio, conteudo_hash
      FROM versoes_submissao_final WHERE id=:v RETURNING id
"""


def pdf(largura=100):
    arquivo = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=largura, height=100)
    writer.write(arquivo)
    return arquivo.getvalue()


@pytest.fixture
def final(s, calendario, sql, monkeypatch):
    lider = s.membro()
    sql("UPDATE membros_equipe SET funcao='LIDER' WHERE usuario_id=:u", u=lider["id"])
    sql("UPDATE hackathon SET treinamento_concluido_em=now()-interval '10 days' WHERE id=:h", h=s.h)
    marco = calendario.marco("Final", 5, tipo="FINAL")
    chamadas = []

    async def validar(url):
        chamadas.append(url)

    monkeypatch.setattr(mentoria, "validar_repositorio", validar)
    yield SimpleNamespace(
        lider=lider,
        marco=marco,
        chamadas=chamadas,
        url=f"/equipes/{s.equipes[0]}/mentoria/submissao-final",
    )
    limpar_versoes_finais(s.h)
    sql("DELETE FROM submissoes_finais WHERE hackathon_id=:h", h=s.h)


def enviar(client, final, *, reenvio=False, chave=None, arquivo=None, usuario=None, url=None):
    cabecalhos = headers(usuario or final.lider) | {"Content-Type": "application/pdf"}
    if chave:
        cabecalhos["Idempotency-Key"] = chave
    return client.post(
        final.url + ("/reenviar" if reenvio else ""),
        params={"repositorio_url": url or "https://github.com/equipe/projeto"},
        content=pdf() if arquivo is None else arquivo,
        headers=cabecalhos,
    )


def test_reenvio_preserva_identidade_historico_autoria_e_pdf(client, final, s, sql):
    primeira = enviar(client, final)
    assert primeira.status_code == 201, primeira.text
    segunda = enviar(client, final, reenvio=True, arquivo=pdf(200))
    assert segunda.status_code == 201, segunda.text
    v1, v2 = primeira.json(), segunda.json()
    assert v1["id"] == v2["id"] and v1["submissao_id"] == v2["submissao_id"]
    assert v2["numero_versao"] == 2 and v1["protocolo"] != v2["protocolo"]
    assert v2["enviado_por"] == str(final.lider["id"])
    auth = headers(final.lider)
    assert client.get(final.url, headers=auth).json() == v2
    consultas = []

    def registrar(conn, cursor, statement, parameters, context, executemany):
        consultas.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", registrar)
    try:
        historico = client.get(final.url + "/versoes", headers=auth).json()
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", registrar)
    assert sum("verificacoes_repositorio_final" in consulta for consulta in consultas) == 1
    assert all("versoes_submissao_final.relatorio_pdf" not in consulta for consulta in consultas)
    assert [v["numero_versao"] for v in historico] == [2, 1]
    assert len(client.get(final.url + "/versoes?limite=1&deslocamento=1", headers=auth).json()) == 1
    for versao, arquivo in ((v1, pdf()), (v2, pdf(200))):
        detalhe = client.get(final.url + f"/versoes/{versao['versao_id']}", headers=auth)
        assert detalhe.status_code == 200
        assert client.get(detalhe.json()["relatorio"]["url"], headers=auth).content == arquivo
    assert len(final.chamadas) == 2  # As consultas não chamam o GitHub.
    assert (
        sql("SELECT count(*) AS n FROM entregas_mentoria WHERE equipe_id=:e", e=s.equipes[0])[0][
            "n"
        ]
        == 1
    )


def test_idempotencia_retorna_versao_original_mesmo_apos_novo_envio(client, final):
    primeira = enviar(client, final, chave="primeiro").json()
    segunda = enviar(client, final, reenvio=True, chave="segundo").json()
    assert enviar(client, final, chave="primeiro").json() == primeira
    assert enviar(client, final, reenvio=True, chave="segundo").json() == segunda
    assert enviar(client, final, reenvio=True, chave="segundo", arquivo=pdf(300)).status_code == 409
    assert len(final.chamadas) == 2
    assert client.get(primeira["relatorio"]["url"], headers=headers(final.lider)).content == pdf()


@pytest.mark.parametrize("falha", ["pdf", "url", "github", "prazo", "prazo_durante_github"])
def test_falhas_preservam_versao_vigente(client, final, sql, monkeypatch, falha):
    original = enviar(client, final).json()
    kwargs = {}
    esperado = 422
    if falha == "pdf":
        kwargs["arquivo"] = b"invalido"
    elif falha == "url":
        kwargs["url"] = "http://127.0.0.1/segredo"
    elif falha == "github":

        async def indisponivel(url):
            raise HTTPException(503, "Falha temporária")

        monkeypatch.setattr(mentoria, "validar_repositorio", indisponivel)
        esperado = 503
    else:
        prazo = datetime.now(UTC) - timedelta(seconds=1)
        if falha == "prazo":
            sql("UPDATE marcos_mentoria SET data_limite=:p WHERE id=:m", p=prazo, m=final.marco)
        else:

            async def atrasar(url):
                monkeypatch.setattr(mentoria, "agora_utc", lambda: prazo + timedelta(days=6))

            monkeypatch.setattr(mentoria, "validar_repositorio", atrasar)
        esperado = 409
    resposta = enviar(client, final, reenvio=True, **kwargs)
    assert resposta.status_code == esperado, resposta.text
    assert client.get(final.url, headers=headers(final.lider)).json() == original


@pytest.mark.parametrize("mesma_chave", [False, True])
def test_reenvios_concorrentes_serializam_numeros_e_idempotencia(client, final, mesma_chave):
    assert enviar(client, final).status_code == 201
    barreira = Barrier(2)

    def reenviar(n):
        barreira.wait(timeout=10)
        return enviar(client, final, reenvio=True, chave="igual" if mesma_chave else str(n))

    with ThreadPoolExecutor(max_workers=2) as pool:
        respostas = list(pool.map(reenviar, [1, 2]))
    assert [r.status_code for r in respostas] == [201, 201]
    numeros = [r.json()["numero_versao"] for r in respostas]
    assert sorted(numeros) == ([2, 2] if mesma_chave else [2, 3])


def test_permissoes_e_acesso_cruzado(client, final, s):
    versao = enviar(client, final).json()
    colega = s.membro()
    outro = s.membro(s.equipes[1])
    assert enviar(client, final, reenvio=True, usuario=colega).status_code == 403
    for caminho in (
        "",
        "/versoes",
        f"/versoes/{versao['versao_id']}",
        f"/versoes/{versao['versao_id']}/relatorio",
    ):
        assert client.get(final.url + caminho, headers=headers(outro)).status_code == 403
    caminho = f"/equipes/{s.equipes[1]}/mentoria/submissao-final/versoes/{versao['versao_id']}"
    assert client.get(caminho, headers=headers(outro)).status_code == 404
    assert client.get(final.url + f"/versoes/{uuid4()}", headers=headers(colega)).status_code == 404


def test_consulta_e_download_respeitam_vinculo_atual(client, final, s, usuario_no_banco):
    integrante = s.membro()
    anterior, vigente = s.mentor(), s.mentor()
    atribuicao = acompanhar(client, s, anterior)
    envio = enviar(client, final)
    assert envio.status_code == 201, envio.text
    versao = envio.json()
    troca = substituir(client, s, vigente, atribuicao)
    assert troca.status_code == 200, troca.text
    tecnico = usuario_no_banco(papel="COMITE_TECNICO", senha=None)
    dev = usuario_no_banco(papel="DEV", senha=None)

    for usuario in (integrante, vigente, s.organizador, s.cientifico, dev):
        auth = headers(usuario)
        detalhe = client.get(final.url, headers=auth)
        assert detalhe.status_code == 200, detalhe.text
        assert detalhe.json() == versao
        for caminho in (final.url + "/relatorio", versao["relatorio"]["url"]):
            relatorio = client.get(caminho, headers=auth)
            assert relatorio.status_code == 200, relatorio.text
            assert relatorio.content == pdf()

    for usuario in (anterior, tecnico):
        for caminho in (final.url, final.url + "/relatorio", versao["relatorio"]["url"]):
            assert client.get(caminho, headers=headers(usuario)).status_code == 403


def test_consultas_antes_do_primeiro_envio(client, final):
    auth = headers(final.lider)
    for caminho in ("", "/relatorio"):
        assert client.get(final.url + caminho, headers=auth).status_code == 404
    historico = client.get(final.url + "/versoes", headers=auth)
    assert historico.status_code == 200
    assert historico.json() == []
    resposta = enviar(client, final, reenvio=True)
    assert resposta.status_code == 409
    assert "primeiro envio" in resposta.json()["detail"]
    assert final.chamadas == []


@pytest.mark.parametrize("reenvio", [False, True])
def test_rollback_depois_do_flush_preserva_entrega_e_versoes(
    client, final, s, sql, monkeypatch, reenvio
):
    original = None
    if reenvio:
        envio = enviar(client, final, chave="original")
        assert envio.status_code == 201, envio.text
        original = envio.json()

    async def falhar_apos_gravar(db, entrega, versao_id):
        total = await db.exec(
            select(func.count())
            .select_from(VersaoSubmissaoFinal)
            .where(VersaoSubmissaoFinal.entrega_id == entrega.id)
        )
        assert total.one() == (2 if reenvio else 1)
        raise IntegrityError(None, None, Exception("check constraint simulada depois do flush"))

    with monkeypatch.context() as patch:
        patch.setattr(mentoria, "avisar_submissao_final", falhar_apos_gravar)
        resposta = enviar(client, final, reenvio=reenvio, chave="retry", arquivo=pdf(120))
    assert resposta.status_code == 422, resposta.text

    equipe = s.equipes[0]
    estado = sql(
        "SELECT (SELECT count(*) FROM entregas_mentoria WHERE equipe_id=:e) AS entregas,"
        " (SELECT count(*) FROM submissoes_finais WHERE equipe_id=:e) AS identidades,"
        " (SELECT count(*) FROM versoes_submissao_final v JOIN submissoes_finais s"
        " ON s.entrega_id=v.entrega_id WHERE s.equipe_id=:e) AS versoes",
        e=equipe,
    )[0]
    assert dict(estado) == dict.fromkeys(("entregas", "identidades", "versoes"), int(reenvio))
    auth = headers(final.lider)
    vigente = client.get(final.url, headers=auth)
    if original is None:
        assert vigente.status_code == 404
    else:
        assert vigente.json() == original
        assert client.get(original["relatorio"]["url"], headers=auth).content == pdf()

    nova = enviar(client, final, reenvio=reenvio, chave="retry", arquivo=pdf(120))
    assert nova.status_code == 201, nova.text
    assert nova.json()["numero_versao"] == (2 if reenvio else 1)
    assert client.get(nova.json()["relatorio"]["url"], headers=auth).content == pdf(120)


def test_revalidacao_separada_com_cooldown_e_sem_mutar_historico(client, final, monkeypatch, sql):
    original = enviar(client, final).json()
    anterior = sql("SELECT * FROM versoes_submissao_final WHERE id=:v", v=original["versao_id"])
    caminho = final.url + f"/versoes/{original['versao_id']}/revalidar-repositorio"

    async def restrito(url):
        raise HTTPException(422, "Restrito")

    monkeypatch.setattr(mentoria, "validar_repositorio", restrito)
    resposta = client.post(caminho, headers=headers(final.lider))
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["estado"] == "INDISPONIVEL_RESTRITO"
    assert client.post(caminho, headers=headers(final.lider)).status_code == 429
    atual = client.get(final.url, headers=headers(final.lider)).json()
    assert atual["repositorio"].pop("estado_revalidacao") == "INDISPONIVEL_RESTRITO"
    assert atual["repositorio"].pop("revalidado_em") == resposta.json()["verificado_em"]
    assert original["repositorio"].pop("estado_revalidacao") is None
    assert original["repositorio"].pop("revalidado_em") is None
    assert atual == original
    assert (
        sql("SELECT * FROM versoes_submissao_final WHERE id=:v", v=original["versao_id"])
        == anterior
    )


def test_banco_impede_alterar_ou_apagar_versao(client, final, sql):
    versao = enviar(client, final).json()["versao_id"]
    for comando in (
        "UPDATE versoes_submissao_final SET numero=99 WHERE id=:v",
        "DELETE FROM versoes_submissao_final WHERE id=:v",
    ):
        with pytest.raises(DBAPIError, match="versao_submissao_final_imutavel"):
            sql(comando, v=versao)


def test_mentor_vigente_recebe_um_aviso_por_versao(client, final, s, sql):
    mentor = s.mentor()
    acompanhar(client, s, mentor)
    assert enviar(client, final, chave="v1").status_code == 201
    assert enviar(client, final, reenvio=True, chave="v2").status_code == 201
    assert enviar(client, final, reenvio=True, chave="v2").status_code == 201
    avisos = sql(
        "SELECT chave_idempotencia FROM notificacoes WHERE usuario_id=:u "
        "AND referencia_tipo='SUBMISSAO_FINAL_MENTORIA'",
        u=mentor["id"],
    )
    assert len(avisos) == 2


def test_prazo_inclusivo_permite_reenvio(client, final, sql, monkeypatch):
    assert enviar(client, final).status_code == 201
    prazo = sql("SELECT data_limite FROM marcos_mentoria WHERE id=:m", m=final.marco)[0][
        "data_limite"
    ]
    monkeypatch.setattr(mentoria, "agora_utc", lambda: prazo)
    resposta = enviar(client, final, reenvio=True)
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["numero_versao"] == 2


@pytest.mark.parametrize("mesma_chave", [False, True])
def test_primeiros_envios_concorrentes_nao_duplicam_entrega(client, final, mesma_chave):
    barreira = Barrier(2)

    def primeiro(n):
        barreira.wait(timeout=10)
        return enviar(client, final, chave="igual" if mesma_chave else str(n))

    with ThreadPoolExecutor(max_workers=2) as pool:
        respostas = list(pool.map(primeiro, [1, 2]))
    assert sorted(r.status_code for r in respostas) == ([201, 201] if mesma_chave else [201, 409])
    if mesma_chave:
        assert respostas[0].json() == respostas[1].json()


def test_idempotencia_retorna_resultado_apos_prazo(client, final, sql):
    primeira = enviar(client, final, chave="primeira").json()
    segunda = enviar(client, final, reenvio=True, chave="segunda").json()
    sql(
        "UPDATE marcos_mentoria SET data_limite=now()-interval '1 second' WHERE id=:m",
        m=final.marco,
    )
    assert enviar(client, final, chave="primeira").json() == primeira
    assert enviar(client, final, reenvio=True, chave="segunda").json() == segunda


def test_cooldown_nao_pode_ser_contornado_trocando_versao(client, final):
    primeira = enviar(client, final).json()
    segunda = enviar(client, final, reenvio=True).json()
    base = final.url + "/versoes/"
    auth = headers(final.lider)
    assert (
        client.post(
            base + primeira["versao_id"] + "/revalidar-repositorio", headers=auth
        ).status_code
        == 200
    )
    assert (
        client.post(
            base + segunda["versao_id"] + "/revalidar-repositorio", headers=auth
        ).status_code
        == 429
    )


def test_gestores_de_outra_organizacao_nao_acessam_versoes(
    client, final, s, sql, organizacao, usuario_no_banco
):
    versao = enviar(client, final).json()["versao_id"]
    proprietaria, externa = organizacao(), organizacao()
    gestor = usuario_no_banco(papel="ORGANIZADOR")
    sql("UPDATE hackathon SET organizacao_id=:o WHERE id=:h", o=proprietaria, h=s.h)
    sql("UPDATE usuarios SET organizacao_id=:o WHERE id=:u", o=externa, u=gestor["id"])
    for caminho in ("/versoes", f"/versoes/{versao}", f"/versoes/{versao}/relatorio"):
        assert client.get(final.url + caminho, headers=headers(gestor)).status_code in (403, 404)
    assert client.post(
        final.url + f"/versoes/{versao}/revalidar-repositorio", headers=headers(gestor)
    ).status_code in (403, 404)


def test_revalidacoes_concorrentes_respeitam_cooldown(client, final):
    versao = enviar(client, final).json()["versao_id"]
    barreira = Barrier(2)

    def revalidar(_):
        barreira.wait(timeout=10)
        return client.post(
            final.url + f"/versoes/{versao}/revalidar-repositorio", headers=headers(final.lider)
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(revalidar, [1, 2])) == [200, 429]


def test_revalidacao_registra_falha_temporaria(client, final, monkeypatch, sql):
    versao = enviar(client, final).json()["versao_id"]

    async def indisponivel(url):
        raise HTTPException(503, "Falha temporária")

    monkeypatch.setattr(mentoria, "validar_repositorio", indisponivel)
    resposta = client.post(
        final.url + f"/versoes/{versao}/revalidar-repositorio", headers=headers(final.lider)
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["estado"] == "FALHA_TEMPORARIA"
    assert (
        sql("SELECT estado FROM verificacoes_repositorio_final WHERE versao_id=:v", v=versao)[0][
            "estado"
        ]
        == "FALHA_TEMPORARIA"
    )


@pytest.mark.parametrize("estado", ["ACESSIVEL", "INDISPONIVEL_RESTRITO", "FALHA_TEMPORARIA"])
def test_consultas_expoem_ultima_revalidacao_da_versao_sem_github(
    client, final, sql, monkeypatch, estado
):
    primeira = enviar(client, final).json()
    segunda = enviar(client, final, reenvio=True).json()
    auth = headers(final.lider)
    assert primeira["repositorio"]["estado_revalidacao"] is None
    assert primeira["repositorio"]["revalidado_em"] is None
    versao_id = segunda["versao_id"]
    sql(
        "INSERT INTO verificacoes_repositorio_final VALUES (:v, now()-interval '2 minutes',"
        " 'ACESSIVEL')",
        v=versao_id,
    )

    async def validar(url):
        if estado != "ACESSIVEL":
            raise HTTPException(422 if estado == "INDISPONIVEL_RESTRITO" else 503, estado)

    monkeypatch.setattr(mentoria, "validar_repositorio", validar)
    resposta = client.post(final.url + f"/versoes/{versao_id}/revalidar-repositorio", headers=auth)
    assert resposta.status_code == 200, resposta.text

    async def nao_consultar(url):
        pytest.fail("Consultas de leitura não podem acessar o GitHub")

    monkeypatch.setattr(mentoria, "validar_repositorio", nao_consultar)
    atual = client.get(final.url, headers=auth).json()
    detalhe = client.get(final.url + f"/versoes/{versao_id}", headers=auth).json()
    historico = client.get(final.url + "/versoes", headers=auth).json()
    assert atual == detalhe == historico[0]
    assert historico[1] == primeira
    assert atual["repositorio"] == segunda["repositorio"] | {
        "estado_revalidacao": estado,
        "revalidado_em": resposta.json()["verificado_em"],
    }
    assert len(final.chamadas) == 2


def test_banco_bloqueia_insercao_direta_apos_fixacao_e_preserva_versoes(client, final, sql):
    primeira = enviar(client, final).json()
    segunda = enviar(client, final, reenvio=True).json()
    anteriores = sql(
        "SELECT * FROM versoes_submissao_final WHERE entrega_id=:e ORDER BY numero",
        e=primeira["id"],
    )
    sql(
        "UPDATE submissoes_finais SET versao_avaliacao_id=:v WHERE entrega_id=:e",
        v=segunda["versao_id"],
        e=primeira["id"],
    )
    with pytest.raises(DBAPIError, match="versao_final_avaliacao_iniciada"):
        sql(INSERIR_COPIA, v=segunda["versao_id"])
    assert (
        sql(
            "SELECT * FROM versoes_submissao_final WHERE entrega_id=:e ORDER BY numero",
            e=primeira["id"],
        )
        == anteriores
    )


@pytest.mark.parametrize("confirmar_fixacao", [True, False])
def test_insercao_aguarda_fixacao_concorrente(client, final, sql, confirmar_fixacao):
    versao = enviar(client, final).json()

    async def verificar():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with engine.connect() as fixacao, engine.connect() as insercao:
                await fixacao.execute(
                    text("UPDATE submissoes_finais SET versao_avaliacao_id=:v WHERE entrega_id=:e"),
                    {"v": versao["versao_id"], "e": versao["id"]},
                )
                pid = (await insercao.execute(text("SELECT pg_backend_pid()"))).scalar_one()
                tarefa = asyncio.create_task(
                    insercao.execute(text(INSERIR_COPIA), {"v": versao["versao_id"]})
                )
                try:
                    async with asyncio.timeout(10):
                        while not (
                            await fixacao.execute(
                                text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"), {"pid": pid}
                            )
                        ).scalar_one():
                            await asyncio.sleep(0.01)
                    assert not tarefa.done()
                    if confirmar_fixacao:
                        await fixacao.commit()
                        with pytest.raises(DBAPIError, match="versao_final_avaliacao_iniciada"):
                            await tarefa
                    else:
                        await fixacao.rollback()
                        assert (await tarefa).scalar_one() is not None
                        await insercao.commit()
                finally:
                    await fixacao.rollback()
                    await asyncio.gather(tarefa, return_exceptions=True)
                    await insercao.rollback()
        finally:
            await engine.dispose()

    asyncio.run(verificar())
    assert sql(
        "SELECT count(*) AS n FROM versoes_submissao_final WHERE entrega_id=:e", e=versao["id"]
    )[0]["n"] == (1 if confirmar_fixacao else 2)
