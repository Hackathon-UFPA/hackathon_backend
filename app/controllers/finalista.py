from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Finalista, SelecaoFinalistas, TrilhaSelecaoFinalistas


async def get_selecao(db: AsyncSession, hackathon_id: UUID) -> SelecaoFinalistas | None:
    return (
        await db.exec(
            select(SelecaoFinalistas).where(SelecaoFinalistas.hackathon_id == hackathon_id)
        )
    ).first()


async def listar_trilhas(db: AsyncSession, selecao_id: UUID) -> list[TrilhaSelecaoFinalistas]:
    return list(
        (
            await db.exec(
                select(TrilhaSelecaoFinalistas)
                .where(TrilhaSelecaoFinalistas.selecao_id == selecao_id)
                .order_by(col(TrilhaSelecaoFinalistas.codigo))
            )
        ).all()
    )


async def listar_finalistas(db: AsyncSession, selecao_id: UUID) -> list[Finalista]:
    return list(
        (
            await db.exec(
                select(Finalista)
                .where(Finalista.selecao_id == selecao_id)
                .order_by(col(Finalista.trilha_codigo), col(Finalista.posicao))
            )
        ).all()
    )


async def get_finalista_por_resultado(
    db: AsyncSession, selecao_id: UUID, resultado_final_id: UUID
) -> Finalista | None:
    return (
        await db.exec(
            select(Finalista).where(
                Finalista.selecao_id == selecao_id,
                Finalista.resultado_final_id == resultado_final_id,
            )
        )
    ).first()
