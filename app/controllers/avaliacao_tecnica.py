from uuid import UUID

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import AvaliacaoTecnica, NotaCriterioAvaliacaoTecnica


async def get_minha_avaliacao_tecnica(
    db: AsyncSession, submissao_id: UUID, avaliador_id: UUID
) -> AvaliacaoTecnica | None:
    consulta = select(AvaliacaoTecnica).where(
        AvaliacaoTecnica.submissao_id == submissao_id,
        AvaliacaoTecnica.avaliador_id == avaliador_id,
    )
    return (await db.exec(consulta)).first()


async def projetos_com_avaliacao_tecnica(db: AsyncSession, submissao_ids: list[UUID]) -> set[UUID]:
    """Projetos com qualquer avaliação técnica registrada, inclusive rascunho."""
    if not submissao_ids:
        return set()
    consulta = (
        select(AvaliacaoTecnica.submissao_id)
        .where(col(AvaliacaoTecnica.submissao_id).in_(submissao_ids))
        .distinct()
    )
    return set((await db.exec(consulta)).all())


async def listar_notas_tecnicas(
    db: AsyncSession, avaliacao_id: UUID
) -> list[NotaCriterioAvaliacaoTecnica]:
    consulta = (
        select(NotaCriterioAvaliacaoTecnica)
        .where(NotaCriterioAvaliacaoTecnica.avaliacao_id == avaliacao_id)
        .order_by(col(NotaCriterioAvaliacaoTecnica.criterio_id))
    )
    return list((await db.exec(consulta)).all())


async def salvar_avaliacao_tecnica(db: AsyncSession, avaliacao: AvaliacaoTecnica) -> None:
    db.add(avaliacao)
    await db.flush()


async def substituir_notas_tecnicas(
    db: AsyncSession, avaliacao_id: UUID, notas: list[NotaCriterioAvaliacaoTecnica]
) -> None:
    await db.exec(
        delete(NotaCriterioAvaliacaoTecnica).where(
            NotaCriterioAvaliacaoTecnica.avaliacao_id == avaliacao_id
        )
    )
    db.add_all(notas)
    await db.flush()
