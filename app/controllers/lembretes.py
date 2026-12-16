"""Consultas dos lembretes de prazo (BE-S7-06). Só leitura, mais o registro das rodadas."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, func, not_
from sqlalchemy import select as sa_select
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import FuncaoMembro, SituacaoEquipe, StatusHackathon, StatusProposta
from app.models import (
    EntregaMentoria,
    Equipe,
    ExecucaoLembrete,
    Hackathon,
    MarcoMentoria,
    MembroEquipe,
    Notificacao,
    ResultadoProposta,
    Submissao,
    Usuario,
)

# Edições em que lembrete não faz sentido: ainda não publicada, encerrada ou cancelada
EDICOES_SEM_LEMBRETE = (
    StatusHackathon.RASCUNHO,
    StatusHackathon.FINALIZADO,
    StatusHackathon.CANCELADO,
)
# Número fixo da trava da rodada (compartilhada por todas as instâncias e pelo disparo manual)
CHAVE_TRAVA_RODADA = 7_060_001


async def adquirir_trava_da_rodada(db: AsyncSession) -> bool:
    """Trava consultiva da transação: some no commit ou rollback, inclusive se o processo cair.
    Não espera: devolve False se outra rodada está em andamento."""
    resultado = await db.exec(sa_select(func.pg_try_advisory_xact_lock(CHAVE_TRAVA_RODADA)))
    return bool(resultado.scalar())


async def edicoes_com_lembrete(db: AsyncSession, hackathon_id: UUID | None) -> list[Hackathon]:
    consulta = select(Hackathon).where(col(Hackathon.status).not_in(EDICOES_SEM_LEMBRETE))
    if hackathon_id is not None:
        consulta = consulta.where(Hackathon.id == hackathon_id)
    return list((await db.exec(consulta.order_by(Hackathon.id))).all())


async def marcos_ate(db: AsyncSession, hackathon_id: UUID, inicio: datetime, fim: datetime):
    consulta = select(MarcoMentoria).where(
        MarcoMentoria.hackathon_id == hackathon_id,
        MarcoMentoria.data_limite > inicio,
        MarcoMentoria.data_limite <= fim,
    )
    return list(
        (await db.exec(consulta.order_by(MarcoMentoria.data_limite, MarcoMentoria.id))).all()
    )


def _sem_aviso(chave: str):
    return not_(
        exists().where(
            Notificacao.usuario_id == MembroEquipe.usuario_id,
            Notificacao.chave_idempotencia == chave,
        )
    )


def _pendentes(hackathon_id: UUID, situacao: SituacaoEquipe, chave: str, *condicoes):
    """(equipe, usuário) de integrantes ativos, ainda sem o aviso desta chave."""
    return (
        select(MembroEquipe.equipe_id, MembroEquipe.usuario_id)
        .join(Equipe, col(Equipe.id) == col(MembroEquipe.equipe_id))
        .join(Usuario, col(Usuario.id) == col(MembroEquipe.usuario_id))
        .where(
            Equipe.hackathon_id == hackathon_id,
            Equipe.situacao == situacao,
            col(Usuario.ativo).is_(True),
            _sem_aviso(chave),
            *condicoes,
        )
        .order_by(MembroEquipe.equipe_id, MembroEquipe.usuario_id)
    )


async def pendentes_do_marco(
    db: AsyncSession, hackathon_id: UUID, marco_id: UUID, chave: str
) -> list[tuple[UUID, UUID]]:
    """Equipes elegíveis (homologadas e aprovadas) sem entrega do marco: todos os integrantes."""
    consulta = _pendentes(
        hackathon_id,
        SituacaoEquipe.HOMOLOGADA,
        chave,
        exists().where(
            ResultadoProposta.equipe_id == Equipe.id,
            ResultadoProposta.hackathon_id == hackathon_id,
            col(ResultadoProposta.aprovada).is_(True),
        ),
        not_(
            exists().where(
                EntregaMentoria.equipe_id == Equipe.id, EntregaMentoria.marco_id == marco_id
            )
        ),
    )
    return [(e, u) for e, u in (await db.exec(consulta)).all()]


async def pendentes_de_proposta(
    db: AsyncSession, hackathon_id: UUID, chave: str
) -> list[tuple[UUID, UUID]]:
    """Equipes homologadas sem proposta enviada (ausente ou em rascunho): todos os integrantes."""
    consulta = _pendentes(
        hackathon_id,
        SituacaoEquipe.HOMOLOGADA,
        chave,
        not_(
            exists().where(
                Submissao.equipe_id == Equipe.id, Submissao.status == StatusProposta.ENVIADA
            )
        ),
    )
    return [(e, u) for e, u in (await db.exec(consulta)).all()]


async def pendentes_de_inscricao(
    db: AsyncSession, hackathon_id: UUID, chave: str
) -> list[tuple[UUID, UUID]]:
    """Equipes ainda em formação (inscrição não concluída): só o líder."""
    consulta = _pendentes(
        hackathon_id,
        SituacaoEquipe.EM_FORMACAO,
        chave,
        MembroEquipe.funcao == FuncaoMembro.LIDER,
    )
    return [(e, u) for e, u in (await db.exec(consulta)).all()]


def registrar_execucao(db: AsyncSession, execucao: ExecucaoLembrete) -> None:
    db.add(execucao)


async def listar_execucoes(
    db: AsyncSession, hackathon_id: UUID, limite: int, deslocamento: int
) -> list[ExecucaoLembrete]:
    consulta = (
        select(ExecucaoLembrete)
        .where(ExecucaoLembrete.hackathon_id == hackathon_id)
        .order_by(col(ExecucaoLembrete.iniciada_em).desc(), col(ExecucaoLembrete.id).desc())
        .limit(limite)
        .offset(deslocamento)
    )
    return list((await db.exec(consulta)).all())


async def contar_execucoes(db: AsyncSession, hackathon_id: UUID) -> int:
    consulta = (
        select(func.count())
        .select_from(ExecucaoLembrete)
        .where(ExecucaoLembrete.hackathon_id == hackathon_id)
    )
    return (await db.exec(consulta)).one()
