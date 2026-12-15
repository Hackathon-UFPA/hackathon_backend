"""Gravação e consulta da trilha de auditoria (BE-S7-10)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import Row, func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import FluxoAuditoria
from app.models import EventoAuditoria, Usuario


@dataclass(frozen=True)
class FiltroAuditoria:
    hackathon_id: UUID | None = None
    fluxo: FluxoAuditoria | None = None
    acao: AcaoAuditoria | None = None
    ator_id: UUID | None = None
    referencia_tipo: ReferenciaAuditoria | None = None
    referencia_id: UUID | None = None
    # Em UTC e sem fuso, como a coluna
    de: datetime | None = None
    ate: datetime | None = None


def adicionar_evento(db: AsyncSession, evento: EventoAuditoria) -> None:
    """Sem commit: o evento vale só se a operação que ele descreve valer."""
    db.add(evento)


async def listar_eventos(
    db: AsyncSession,
    filtro: FiltroAuditoria,
    limite: int,
    deslocamento: int,
    *,
    organizacao_id: UUID | None,
    todas_as_organizacoes: bool,
) -> tuple[int, list[Row]]:
    """Total que atende aos filtros e a página pedida, do mais recente para o mais antigo."""
    condicoes = []
    if not todas_as_organizacoes:
        # `IS NULL` quando quem pede não tem organização: nunca alcança a de outra
        condicoes.append(col(EventoAuditoria.organizacao_id).is_not_distinct_from(organizacao_id))
    for campo in ("hackathon_id", "fluxo", "acao", "ator_id", "referencia_tipo", "referencia_id"):
        valor = getattr(filtro, campo)
        if valor is not None:
            condicoes.append(getattr(EventoAuditoria, campo) == valor)
    if filtro.de is not None:
        condicoes.append(col(EventoAuditoria.ocorrido_em) >= filtro.de)
    if filtro.ate is not None:
        condicoes.append(col(EventoAuditoria.ocorrido_em) <= filtro.ate)

    total = (
        await db.exec(select(func.count()).select_from(EventoAuditoria).where(*condicoes))
    ).one()
    linhas = await db.exec(
        select(EventoAuditoria, col(Usuario.nome).label("ator_nome"))
        .outerjoin(Usuario, col(Usuario.id) == col(EventoAuditoria.ator_id))
        .where(*condicoes)
        .order_by(col(EventoAuditoria.sequencia).desc())
        .limit(limite)
        .offset(deslocamento)
    )
    return total, list(linhas.all())
