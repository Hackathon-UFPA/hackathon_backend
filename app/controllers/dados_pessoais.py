from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    AceiteTermo,
    AutodeclaracaoVinculo,
    ComprovanteVinculo,
    Equipe,
    EventoSolicitacaoDados,
    MembroEquipe,
    SolicitacaoDadosPessoais,
    Termo,
)
from app.models.solicitacao_dados import SituacaoSolicitacaoDados, TipoSolicitacaoDados


async def vinculos_da_equipe(db: AsyncSession, usuario_id: UUID):
    consulta = (
        select(MembroEquipe, Equipe)
        .join(Equipe, col(Equipe.id) == col(MembroEquipe.equipe_id))
        .where(MembroEquipe.usuario_id == usuario_id)
        .order_by(col(MembroEquipe.entrou_em).nulls_last(), col(Equipe.id))
    )
    return list((await db.exec(consulta)).all())


async def declaracoes_do_titular(db: AsyncSession, usuario_id: UUID):
    consulta = (
        select(AutodeclaracaoVinculo)
        .where(AutodeclaracaoVinculo.usuario_id == usuario_id)
        .order_by(col(AutodeclaracaoVinculo.declarada_em), col(AutodeclaracaoVinculo.id))
    )
    return list((await db.exec(consulta)).all())


async def comprovantes_do_titular(db: AsyncSession, usuario_id: UUID):
    consulta = (
        select(ComprovanteVinculo)
        .where(ComprovanteVinculo.usuario_id == usuario_id)
        .order_by(col(ComprovanteVinculo.enviado_em), col(ComprovanteVinculo.id))
    )
    return list((await db.exec(consulta)).all())


async def aceites_do_titular(db: AsyncSession, usuario_id: UUID):
    consulta = (
        select(AceiteTermo, Termo)
        .join(Termo, col(Termo.id) == col(AceiteTermo.termo_id))
        .where(AceiteTermo.usuario_id == usuario_id)
        .order_by(col(AceiteTermo.aceito_em), col(AceiteTermo.id))
    )
    return list((await db.exec(consulta)).all())


async def tem_vinculo_na_edicao(db: AsyncSession, usuario_id: UUID, hackathon_id: UUID) -> bool:
    consultas = (
        select(MembroEquipe.usuario_id).where(
            MembroEquipe.usuario_id == usuario_id, MembroEquipe.hackathon_id == hackathon_id
        ),
        select(ComprovanteVinculo.usuario_id).where(
            ComprovanteVinculo.usuario_id == usuario_id,
            ComprovanteVinculo.hackathon_id == hackathon_id,
        ),
        select(AutodeclaracaoVinculo.usuario_id).where(
            AutodeclaracaoVinculo.usuario_id == usuario_id,
            AutodeclaracaoVinculo.hackathon_id == hackathon_id,
        ),
        select(AceiteTermo.usuario_id)
        .join(Termo, col(Termo.id) == col(AceiteTermo.termo_id))
        .where(AceiteTermo.usuario_id == usuario_id, Termo.hackathon_id == hackathon_id),
    )
    for consulta in consultas:
        if (await db.exec(consulta.limit(1))).first() is not None:
            return True
    return False


async def get_solicitacao_aberta(
    db: AsyncSession, usuario_id: UUID, hackathon_id: UUID, tipo: TipoSolicitacaoDados
) -> SolicitacaoDadosPessoais | None:
    consulta = select(SolicitacaoDadosPessoais).where(
        SolicitacaoDadosPessoais.usuario_id == usuario_id,
        SolicitacaoDadosPessoais.hackathon_id == hackathon_id,
        SolicitacaoDadosPessoais.tipo == tipo,
        SolicitacaoDadosPessoais.situacao == SituacaoSolicitacaoDados.ABERTA,
    )
    return (await db.exec(consulta)).first()


async def get_solicitacao(
    db: AsyncSession,
    solicitacao_id: UUID,
    *,
    usuario_id: UUID | None = None,
    hackathon_id: UUID | None = None,
    bloquear: bool = False,
) -> SolicitacaoDadosPessoais | None:
    consulta = select(SolicitacaoDadosPessoais).where(SolicitacaoDadosPessoais.id == solicitacao_id)
    if usuario_id is not None:
        consulta = consulta.where(SolicitacaoDadosPessoais.usuario_id == usuario_id)
    if hackathon_id is not None:
        consulta = consulta.where(SolicitacaoDadosPessoais.hackathon_id == hackathon_id)
    if bloquear:
        consulta = consulta.with_for_update()
    return (await db.exec(consulta)).first()


async def listar_solicitacoes_do_titular(
    db: AsyncSession, usuario_id: UUID, limite: int, deslocamento: int
):
    consulta = (
        select(SolicitacaoDadosPessoais)
        .where(SolicitacaoDadosPessoais.usuario_id == usuario_id)
        .order_by(col(SolicitacaoDadosPessoais.criada_em).desc(), col(SolicitacaoDadosPessoais.id))
        .limit(limite)
        .offset(deslocamento)
    )
    return list((await db.exec(consulta)).all())


async def listar_solicitacoes_da_edicao(
    db: AsyncSession,
    hackathon_id: UUID,
    situacao: SituacaoSolicitacaoDados | None,
    limite: int,
    deslocamento: int,
):
    consulta = select(SolicitacaoDadosPessoais).where(
        SolicitacaoDadosPessoais.hackathon_id == hackathon_id
    )
    if situacao is not None:
        consulta = consulta.where(SolicitacaoDadosPessoais.situacao == situacao)
    consulta = (
        consulta.order_by(
            col(SolicitacaoDadosPessoais.criada_em).desc(), col(SolicitacaoDadosPessoais.id)
        )
        .limit(limite)
        .offset(deslocamento)
    )
    return list((await db.exec(consulta)).all())


async def listar_eventos(db: AsyncSession, solicitacao_id: UUID) -> list[EventoSolicitacaoDados]:
    consulta = (
        select(EventoSolicitacaoDados)
        .where(EventoSolicitacaoDados.solicitacao_id == solicitacao_id)
        .order_by(col(EventoSolicitacaoDados.ocorrido_em), col(EventoSolicitacaoDados.id))
    )
    return list((await db.exec(consulta)).all())
