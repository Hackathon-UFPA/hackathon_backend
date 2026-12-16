"""Consultas das fases do edital (BE-S7-05, RF59)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Row, func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import MarcoMentoria, MudancaDeFase, Usuario


async def existe_marco_antes_de(db: AsyncSession, hackathon_id: UUID, momento: datetime) -> bool:
    """Há marco de mentoria com prazo anterior ao `momento` (que seria o novo fim das propostas)."""
    consulta = (
        select(MarcoMentoria.id)
        .where(MarcoMentoria.hackathon_id == hackathon_id, col(MarcoMentoria.data_limite) < momento)
        .limit(1)
    )
    return (await db.exec(consulta)).first() is not None


def registrar(db: AsyncSession, mudanca: MudancaDeFase) -> None:
    """Acrescenta à transação de quem chama, sem commit."""
    db.add(mudanca)


async def listar_historico(
    db: AsyncSession, hackathon_id: UUID, limite: int, deslocamento: int
) -> tuple[int, list[Row]]:
    total = (
        await db.exec(
            select(func.count())
            .select_from(MudancaDeFase)
            .where(MudancaDeFase.hackathon_id == hackathon_id)
        )
    ).one()
    consulta = (
        select(
            col(MudancaDeFase.id).label("id"),
            col(MudancaDeFase.tipo).label("tipo"),
            col(MudancaDeFase.usuario_id).label("usuario_id"),
            col(Usuario.nome).label("usuario_nome"),
            col(MudancaDeFase.status_anterior).label("status_anterior"),
            col(MudancaDeFase.status_novo).label("status_novo"),
            col(MudancaDeFase.fase).label("fase"),
            col(MudancaDeFase.fim_anterior).label("fim_anterior"),
            col(MudancaDeFase.fim_novo).label("fim_novo"),
            col(MudancaDeFase.justificativa).label("justificativa"),
            col(MudancaDeFase.criada_em).label("criada_em"),
        )
        .join(Usuario, col(Usuario.id) == col(MudancaDeFase.usuario_id))
        .where(MudancaDeFase.hackathon_id == hackathon_id)
        .order_by(col(MudancaDeFase.criada_em).desc(), col(MudancaDeFase.id))
        .limit(limite)
        .offset(deslocamento)
    )
    return total, list((await db.exec(consulta)).all())
