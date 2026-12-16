"""Consultas dos comunicados (BE-S7-07). A resolução do segmento é uma única consulta."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, func, union
from sqlalchemy import select as sa_select
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import (
    EstadoComunicado,
    EtapaFunil,
    SituacaoConta,
    SituacaoEquipe,
    StatusProposta,
)
from app.models import (
    AtribuicaoMentor,
    Comunicado,
    ComunicadoDestinatario,
    DesignacaoAvaliacao,
    DesignacaoProjetoFinal,
    Equipe,
    Finalista,
    MembroEquipe,
    Notificacao,
    ResultadoProjetoFinal,
    ResultadoProposta,
    Submissao,
    Tema,
    Usuario,
)
from app.schemas.comunicado import PapelSegmento, Segmento

# Primeiro número do par da trava consultiva por comunicado (o segundo é o hash do id).
# Compartilhada pelo agendador e pela publicação manual: só um deles trabalha num comunicado.
CHAVE_TRAVA_COMUNICADOS = 7_070_001
LOTE_DE_AVISOS = 500


def chave_do_aviso(comunicado_id: UUID) -> str:
    return f"comunicado:{comunicado_id}"


async def adquirir_trava_do_comunicado(db: AsyncSession, comunicado_id: UUID) -> bool:
    """Trava da transação, sem espera: False se outra execução está publicando este comunicado."""
    resultado = await db.exec(
        sa_select(
            func.pg_try_advisory_xact_lock(
                CHAVE_TRAVA_COMUNICADOS, func.hashtext(str(comunicado_id))
            )
        )
    )
    return bool(resultado.scalar())


async def get_comunicado(
    db: AsyncSession, hackathon_id: UUID, comunicado_id: UUID, *, travar: bool = False
) -> Comunicado | None:
    consulta = select(Comunicado).where(
        Comunicado.id == comunicado_id, Comunicado.hackathon_id == hackathon_id
    )
    if travar:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    return (await db.exec(consulta)).first()


async def listar_comunicados(
    db: AsyncSession,
    hackathon_id: UUID,
    estado: EstadoComunicado | None,
    limite: int,
    deslocamento: int,
) -> tuple[list[Comunicado], int]:
    filtro = [Comunicado.hackathon_id == hackathon_id]
    if estado is not None:
        filtro.append(Comunicado.estado == estado)
    itens = (
        await db.exec(
            select(Comunicado)
            .where(*filtro)
            .order_by(col(Comunicado.criado_em).desc(), col(Comunicado.id).desc())
            .limit(limite)
            .offset(deslocamento)
        )
    ).all()
    total = (await db.exec(select(func.count()).select_from(Comunicado).where(*filtro))).one()
    return list(itens), total


async def agendados_vencidos(
    db: AsyncSession, agora: datetime, hackathon_id: UUID | None
) -> list[tuple[UUID, UUID]]:
    """(hackathon, comunicado) dos AGENDADO cuja hora chegou, na ordem do agendamento."""
    consulta = select(Comunicado.hackathon_id, Comunicado.id).where(
        Comunicado.estado == EstadoComunicado.AGENDADO, Comunicado.agendado_para <= agora
    )
    if hackathon_id is not None:
        consulta = consulta.where(Comunicado.hackathon_id == hackathon_id)
    linhas = await db.exec(consulta.order_by(Comunicado.agendado_para, Comunicado.id))
    return [(h, c) for h, c in linhas.all()]


async def contar_temas_da_edicao(db: AsyncSession, hackathon_id: UUID, ids: list[UUID]) -> int:
    consulta = (
        select(func.count())
        .select_from(Tema)
        .where(Tema.hackathon_id == hackathon_id, col(Tema.id).in_(ids))
    )
    return (await db.exec(consulta)).one()


async def contar_equipes_da_edicao(db: AsyncSession, hackathon_id: UUID, ids: list[UUID]) -> int:
    consulta = (
        select(func.count())
        .select_from(Equipe)
        .where(Equipe.hackathon_id == hackathon_id, col(Equipe.id).in_(ids))
    )
    return (await db.exec(consulta)).one()


async def trilhas_da_edicao(db: AsyncSession, hackathon_id: UUID) -> set[str]:
    consulta = (
        select(ResultadoProjetoFinal.trilha_codigo)
        .where(
            ResultadoProjetoFinal.hackathon_id == hackathon_id,
            col(ResultadoProjetoFinal.trilha_codigo).is_not(None),
        )
        .distinct()
    )
    return set((await db.exec(consulta)).all())


def _condicao_da_etapa(etapa: EtapaFunil, hackathon_id: UUID):
    if etapa == EtapaFunil.INSCRICAO_CONCLUIDA:
        return col(Equipe.inscricao_concluida_em).is_not(None)
    if etapa == EtapaFunil.HOMOLOGADA:
        return Equipe.situacao == SituacaoEquipe.HOMOLOGADA
    if etapa == EtapaFunil.PROPOSTA_ENVIADA:
        return exists().where(
            Submissao.equipe_id == Equipe.id, Submissao.status == StatusProposta.ENVIADA
        )
    if etapa == EtapaFunil.PROPOSTA_APROVADA:
        return exists().where(
            ResultadoProposta.equipe_id == Equipe.id,
            ResultadoProposta.hackathon_id == hackathon_id,
            col(ResultadoProposta.aprovada).is_(True),
        )
    return exists().where(
        Finalista.resultado_final_id == ResultadoProjetoFinal.id,
        ResultadoProjetoFinal.equipe_id == Equipe.id,
        ResultadoProjetoFinal.hackathon_id == hackathon_id,
    )


def _filtros_de_equipe(hackathon_id: UUID, segmento: Segmento) -> list:
    filtros = [Equipe.hackathon_id == hackathon_id]
    if segmento.situacao_equipe:
        filtros.append(col(Equipe.situacao).in_(segmento.situacao_equipe))
    if segmento.etapa:
        filtros.append(or_(*(_condicao_da_etapa(e, hackathon_id) for e in segmento.etapa)))
    if segmento.tema_ids:
        filtros.append(
            exists().where(
                Submissao.equipe_id == Equipe.id, col(Submissao.tema_id).in_(segmento.tema_ids)
            )
        )
    if segmento.trilha_codigos:
        filtros.append(
            exists().where(
                ResultadoProjetoFinal.equipe_id == Equipe.id,
                ResultadoProjetoFinal.hackathon_id == hackathon_id,
                col(ResultadoProjetoFinal.trilha_codigo).in_(segmento.trilha_codigos),
            )
        )
    if segmento.equipe_ids:
        filtros.append(col(Equipe.id).in_(segmento.equipe_ids))
    return filtros


def consulta_do_segmento(hackathon_id: UUID, segmento: Segmento):
    """SELECT único dos usuários ativos que o segmento alcança. O vínculo com a edição vem de
    equipe (participante), atribuição vigente (mentor) ou designação (comitês); quem não tem
    vínculo com a edição não é alcançado. Organizador e DEV nunca são destinatários."""
    papeis = set(
        segmento.papeis
        or ([PapelSegmento.PARTICIPANTE] if segmento.filtros_de_equipe else list(PapelSegmento))
    )
    vinculos = []
    if PapelSegmento.PARTICIPANTE in papeis:
        vinculos.append(
            sa_select(MembroEquipe.usuario_id)
            .join(Equipe, col(Equipe.id) == col(MembroEquipe.equipe_id))
            .where(*_filtros_de_equipe(hackathon_id, segmento))
        )
    if PapelSegmento.MENTOR in papeis:
        vinculos.append(
            sa_select(AtribuicaoMentor.mentor_id).where(
                AtribuicaoMentor.hackathon_id == hackathon_id,
                col(AtribuicaoMentor.encerrada_em).is_(None),
            )
        )
    if papeis & {PapelSegmento.COMITE_TECNICO, PapelSegmento.COMITE_CIENTIFICO}:
        vinculos.append(
            sa_select(DesignacaoAvaliacao.avaliador_id).where(
                DesignacaoAvaliacao.hackathon_id == hackathon_id
            )
        )
        vinculos.append(
            sa_select(DesignacaoProjetoFinal.avaliador_id).where(
                DesignacaoProjetoFinal.hackathon_id == hackathon_id,
                col(DesignacaoProjetoFinal.removida_em).is_(None),
            )
        )
    alcancados = (vinculos[0] if len(vinculos) == 1 else union(*vinculos)).subquery()
    return (
        select(Usuario.id)
        .where(
            col(Usuario.id).in_(sa_select(alcancados.c[0])),
            col(Usuario.ativo).is_(True),
            Usuario.situacao_conta == SituacaoConta.ATIVA,
            col(Usuario.papel).in_([p.value for p in papeis]),
        )
        .order_by(Usuario.id)
    )


async def resolver_segmento(
    db: AsyncSession, hackathon_id: UUID, segmento: Segmento, limite: int
) -> list[UUID]:
    """Até `limite + 1` ids (o excedente só serve para o service recusar o segmento grande)."""
    consulta = consulta_do_segmento(hackathon_id, segmento).limit(limite + 1)
    return list((await db.exec(consulta)).all())


async def fixar_destinatarios(db: AsyncSession, comunicado_id: UUID, usuario_ids: list[UUID]):
    for inicio in range(0, len(usuario_ids), 2000):
        lote = usuario_ids[inicio : inicio + 2000]
        await db.exec(
            insert(ComunicadoDestinatario)
            .values([{"comunicado_id": comunicado_id, "usuario_id": u} for u in lote])
            .on_conflict_do_nothing()
        )


def _sem_aviso(comunicado_id: UUID):
    return ~exists().where(
        Notificacao.usuario_id == ComunicadoDestinatario.usuario_id,
        Notificacao.chave_idempotencia == chave_do_aviso(comunicado_id),
    )


async def destinatarios_sem_aviso(db: AsyncSession, comunicado_id: UUID) -> list[UUID]:
    """Do conjunto FIXADO, quem ainda não tem o aviso. Nunca consulta o segmento de novo."""
    consulta = (
        select(ComunicadoDestinatario.usuario_id)
        .where(ComunicadoDestinatario.comunicado_id == comunicado_id, _sem_aviso(comunicado_id))
        .order_by(ComunicadoDestinatario.usuario_id)
    )
    return list((await db.exec(consulta)).all())


async def contar_entregues(db: AsyncSession, comunicado_id: UUID) -> int:
    consulta = (
        select(func.count())
        .select_from(Notificacao)
        .where(
            Notificacao.chave_idempotencia == chave_do_aviso(comunicado_id),
            col(Notificacao.usuario_id).in_(
                select(ComunicadoDestinatario.usuario_id).where(
                    ComunicadoDestinatario.comunicado_id == comunicado_id
                )
            ),
        )
    )
    return (await db.exec(consulta)).one()


async def listar_destinatarios(
    db: AsyncSession, comunicado_id: UUID, limite: int, deslocamento: int
) -> tuple[list[tuple[UUID, str | None]], int]:
    """Só id e nome. Nunca o e-mail."""
    base = (
        select(Usuario.id, Usuario.nome)
        .join(ComunicadoDestinatario, col(ComunicadoDestinatario.usuario_id) == col(Usuario.id))
        .where(ComunicadoDestinatario.comunicado_id == comunicado_id)
    )
    linhas = (
        await db.exec(base.order_by(Usuario.nome, Usuario.id).limit(limite).offset(deslocamento))
    ).all()
    total = (
        await db.exec(
            select(func.count())
            .select_from(ComunicadoDestinatario)
            .where(ComunicadoDestinatario.comunicado_id == comunicado_id)
        )
    ).one()
    return [(i, n) for i, n in linhas], total
