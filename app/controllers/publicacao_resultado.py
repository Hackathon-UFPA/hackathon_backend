from uuid import UUID

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import PublicacaoResultado


async def get_publicacao(db: AsyncSession, hackathon_id: UUID) -> PublicacaoResultado | None:
    return (
        await db.exec(
            select(PublicacaoResultado).where(PublicacaoResultado.hackathon_id == hackathon_id)
        )
    ).first()


async def adicionar_publicacao(db: AsyncSession, publicacao: PublicacaoResultado) -> None:
    db.add(publicacao)
    await db.flush()
    await db.refresh(publicacao)
