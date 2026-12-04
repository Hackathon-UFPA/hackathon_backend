import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from app.jobs import email
from app.utils import lifespan as ciclo

pytestmark = pytest.mark.unit


def test_lote_cheio_e_processado_sem_espera(monkeypatch):
    async def executar():
        parar = asyncio.Event()
        totais = iter([2, 2, 0])

        async def processar():
            return SimpleNamespace(total=next(totais))

        async def aguardar(sinal, *, timeout):
            parar.set()
            await sinal

        lote = AsyncMock(side_effect=processar)
        espera = AsyncMock(side_effect=aguardar)
        monkeypatch.setattr(email.settings, "EMAIL_LOTE", 2)
        monkeypatch.setattr(email, "processar_lote", lote)
        monkeypatch.setattr(email, "asyncio", SimpleNamespace(wait_for=espera))

        await email.worker_de_email(parar)

        assert lote.await_count == 3
        espera.assert_awaited_once()
        assert espera.call_args.kwargs == {"timeout": email.settings.EMAIL_INTERVALO_SEGUNDOS}

    asyncio.run(executar())


def test_worker_continua_apos_falha_e_intervalo_expirado(monkeypatch, caplog):
    async def executar():
        parar = asyncio.Event()
        lote = AsyncMock(side_effect=[RuntimeError("falha no lote"), SimpleNamespace(total=0)])

        async def aguardar(sinal, *, timeout):
            if espera.await_count == 1:
                sinal.close()
                raise TimeoutError
            parar.set()
            await sinal

        espera = AsyncMock(side_effect=aguardar)
        monkeypatch.setattr(email, "processar_lote", lote)
        monkeypatch.setattr(email, "asyncio", SimpleNamespace(wait_for=espera))

        await email.worker_de_email(parar)

        assert lote.await_count == espera.await_count == 2

    with caplog.at_level(logging.ERROR, logger=email.__name__):
        asyncio.run(executar())

    assert caplog.messages == ["Falha ao processar a fila de e-mail"]


@pytest.mark.parametrize("worker_ativo", [False, True])
def test_lifespan_sinaliza_worker_antes_de_fechar_conexoes(monkeypatch, worker_ativo):
    eventos = []

    async def worker(parar):
        eventos.append("início")
        await parar.wait()
        eventos.append("parada")

    async def fechar_conexoes():
        eventos.append("conexões fechadas")

    monkeypatch.setattr(ciclo.settings, "EMAIL_WORKER_ATIVO", worker_ativo)
    monkeypatch.setattr(ciclo, "worker_de_email", worker)
    monkeypatch.setattr(ciclo, "async_engine", SimpleNamespace(dispose=fechar_conexoes))

    async def executar():
        async with ciclo.lifespan(FastAPI()):
            await asyncio.sleep(0)
            assert eventos == (["início"] if worker_ativo else [])

    asyncio.run(executar())

    assert eventos == (["início", "parada"] if worker_ativo else []) + ["conexões fechadas"]


def test_lifespan_cancela_worker_que_nao_para(monkeypatch, caplog):
    async def executar():
        iniciou = asyncio.Event()
        cancelou = asyncio.Event()

        async def worker(parar):
            iniciou.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                cancelou.set()
                raise

        async def fechar_conexoes():
            assert cancelou.is_set()

        fechar = AsyncMock(side_effect=fechar_conexoes)
        monkeypatch.setattr(ciclo.settings, "EMAIL_WORKER_ATIVO", True)
        monkeypatch.setattr(ciclo.settings, "SMTP_TIMEOUT_SEGUNDOS", -5)
        monkeypatch.setattr(ciclo, "worker_de_email", worker)
        monkeypatch.setattr(ciclo, "async_engine", SimpleNamespace(dispose=fechar))

        async with ciclo.lifespan(FastAPI()):
            await asyncio.wait_for(iniciou.wait(), timeout=1)

        fechar.assert_awaited_once()

    asyncio.run(executar())

    assert "O worker de e-mail não encerrou a tempo e foi cancelado" in caplog.messages
