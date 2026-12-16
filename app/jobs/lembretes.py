"""Agendador dos lembretes de prazo (BE-S7-06): roda `executar_rodada` a cada intervalo."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime

from app.const.config import settings
from app.db.db import async_session
from app.services.conteudo import agora_utc
from app.services.lembretes_prazo import executar_rodada

logger = logging.getLogger(__name__)


async def worker_de_lembretes(
    parar: asyncio.Event,
    *,
    agora: Callable[[], datetime] = agora_utc,
    sessao=async_session,
) -> None:
    """Roda até `parar` ser acionado. Um erro numa rodada vai para o log e não derruba o loop.
    `agora` e `sessao` são injetáveis nos testes. Com mais de uma instância, a trava consultiva da
    rodada impede execução simultânea (quem chega depois só espera o próximo intervalo)."""
    logger.info(
        "Agendador de lembretes iniciado (intervalo de %ss)", settings.LEMBRETES_INTERVALO_SEGUNDOS
    )
    while not parar.is_set():
        try:
            async with sessao() as db:
                if await executar_rodada(db, agora()) is None:
                    logger.debug("Lembretes: outra rodada em andamento, pulando esta")
        except Exception:
            logger.exception("Falha ao executar a rodada de lembretes")
        with suppress(TimeoutError):
            await asyncio.wait_for(parar.wait(), timeout=settings.LEMBRETES_INTERVALO_SEGUNDOS)
    logger.info("Agendador de lembretes encerrado")
