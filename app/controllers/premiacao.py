from uuid import UUID

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    AtribuicaoPremio,
    DecisaoPremiacao,
    EventoPremiacao,
    Finalista,
    Premio,
    SelecaoFinalistas,
)


async def get_premio(db: AsyncSession, hackathon_id: UUID, premio_id: UUID) -> Premio | None:
    return (
        await db.exec(
            select(Premio).where(Premio.id == premio_id, Premio.hackathon_id == hackathon_id)
        )
    ).first()


async def get_premio_por_nome(
    db: AsyncSession, hackathon_id: UUID, trilha_codigo: str, nome: str
) -> Premio | None:
    """Mesma regra do índice único: ignora caixa e espaços nas pontas."""
    return (
        await db.exec(
            select(Premio).where(
                Premio.hackathon_id == hackathon_id,
                Premio.trilha_codigo == trilha_codigo,
                func.lower(func.btrim(col(Premio.nome))) == nome.strip().lower(),
            )
        )
    ).first()


async def listar_premios(db: AsyncSession, hackathon_id: UUID) -> list[Premio]:
    return list(
        (
            await db.exec(
                select(Premio)
                .where(Premio.hackathon_id == hackathon_id)
                .order_by(col(Premio.trilha_codigo), col(Premio.criado_em), col(Premio.id))
            )
        ).all()
    )


async def listar_atribuicoes(db: AsyncSession, hackathon_id: UUID) -> list[AtribuicaoPremio]:
    return list(
        (
            await db.exec(
                select(AtribuicaoPremio).where(AtribuicaoPremio.hackathon_id == hackathon_id)
            )
        ).all()
    )


async def get_atribuicao_do_premio(db: AsyncSession, premio_id: UUID) -> AtribuicaoPremio | None:
    return (
        await db.exec(select(AtribuicaoPremio).where(AtribuicaoPremio.premio_id == premio_id))
    ).first()


async def get_atribuicao_do_finalista(
    db: AsyncSession, finalista_id: UUID
) -> AtribuicaoPremio | None:
    return (
        await db.exec(select(AtribuicaoPremio).where(AtribuicaoPremio.finalista_id == finalista_id))
    ).first()


async def get_finalista_da_edicao(
    db: AsyncSession, hackathon_id: UUID, finalista_id: UUID
) -> Finalista | None:
    return (
        await db.exec(
            select(Finalista)
            .join(SelecaoFinalistas, col(SelecaoFinalistas.id) == col(Finalista.selecao_id))
            .where(Finalista.id == finalista_id, SelecaoFinalistas.hackathon_id == hackathon_id)
        )
    ).first()


async def get_decisao(db: AsyncSession, hackathon_id: UUID) -> DecisaoPremiacao | None:
    return (
        await db.exec(select(DecisaoPremiacao).where(DecisaoPremiacao.hackathon_id == hackathon_id))
    ).first()


def registrar_evento(db: AsyncSession, evento: EventoPremiacao) -> None:
    db.add(evento)


async def listar_eventos(db: AsyncSession, hackathon_id: UUID) -> list[EventoPremiacao]:
    return list(
        (
            await db.exec(
                select(EventoPremiacao)
                .where(EventoPremiacao.hackathon_id == hackathon_id)
                .order_by(col(EventoPremiacao.ocorrido_em), col(EventoPremiacao.id))
            )
        ).all()
    )
