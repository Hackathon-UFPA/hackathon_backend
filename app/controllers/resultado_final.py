from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import SituacaoResultadoFinal
from app.models import HomologacaoResultadoFinal, ResultadoProjetoFinal


async def get_homologacao_final(
    db: AsyncSession, hackathon_id: UUID
) -> HomologacaoResultadoFinal | None:
    consulta = select(HomologacaoResultadoFinal).where(
        HomologacaoResultadoFinal.hackathon_id == hackathon_id
    )
    return (await db.exec(consulta)).first()


async def adicionar_homologacao_final(
    db: AsyncSession,
    homologacao: HomologacaoResultadoFinal,
    resultados: list[ResultadoProjetoFinal],
) -> None:
    # Sem relationship, o ORM não ordena os INSERTs: a homologação precisa existir antes dos
    # resultados, que apontam para ela. Depois de gravada ela não muda mais (trigger).
    db.add(homologacao)
    await db.flush()
    db.add_all(resultados)
    await db.flush()


async def listar_resultados_finais(
    db: AsyncSession, homologacao_id: UUID
) -> list[ResultadoProjetoFinal]:
    """Classificados por trilha e posição; depois os não aprovados, pelo id."""
    consulta = (
        select(ResultadoProjetoFinal)
        .where(ResultadoProjetoFinal.homologacao_id == homologacao_id)
        .order_by(
            col(ResultadoProjetoFinal.trilha_codigo).nulls_last(),
            col(ResultadoProjetoFinal.posicao).nulls_last(),
            col(ResultadoProjetoFinal.submissao_id),
        )
    )
    return list((await db.exec(consulta)).all())


async def listar_classificados(
    db: AsyncSession, homologacao_id: UUID
) -> list[ResultadoProjetoFinal]:
    consulta = (
        select(ResultadoProjetoFinal)
        .where(
            ResultadoProjetoFinal.homologacao_id == homologacao_id,
            ResultadoProjetoFinal.situacao == SituacaoResultadoFinal.CLASSIFICADO,
        )
        .order_by(col(ResultadoProjetoFinal.trilha_codigo), col(ResultadoProjetoFinal.posicao))
    )
    return list((await db.exec(consulta)).all())


async def get_resultado_final_da_equipe(
    db: AsyncSession, homologacao_id: UUID, equipe_id: UUID
) -> ResultadoProjetoFinal | None:
    consulta = select(ResultadoProjetoFinal).where(
        ResultadoProjetoFinal.homologacao_id == homologacao_id,
        ResultadoProjetoFinal.equipe_id == equipe_id,
    )
    return (await db.exec(consulta)).first()
