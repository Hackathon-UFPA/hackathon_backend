"""Consultas do chat privado equipe–mentor (RF43)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, union
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    AtribuicaoMentor,
    Equipe,
    LeituraChatMentoria,
    MembroEquipe,
    MensagemChatMentoria,
    Usuario,
)

Mensagem = MensagemChatMentoria
LinhaMensagem = tuple[MensagemChatMentoria, str | None]


async def travar_equipe(db: AsyncSession, equipe_id: UUID) -> None:
    """Lock da transação por equipe: serializa os envios, então `seq` cresce na ordem de commit."""
    chave = func.hashtextextended(f"chat_mentoria:{equipe_id}", 0)
    await db.exec(select(func.pg_advisory_xact_lock(chave)))


async def get_por_chave(db: AsyncSession, autor_id: UUID, chave: str) -> LinhaMensagem | None:
    consulta = (
        select(Mensagem, Usuario.nome)
        .join(Usuario, col(Usuario.id) == col(Mensagem.autor_id))
        .where(Mensagem.autor_id == autor_id, Mensagem.chave_idempotencia == chave)
    )
    return (await db.exec(consulta)).first()


async def envios_recentes(
    db: AsyncSession, autor_id: UUID, equipe_id: UUID, desde: datetime, limite: int
) -> list[datetime]:
    """Datas das últimas `limite` mensagens do autor na equipe a partir de `desde`, da mais
    recente à mais antiga."""
    consulta = (
        select(Mensagem.criado_em)
        .where(
            Mensagem.autor_id == autor_id,
            Mensagem.equipe_id == equipe_id,
            Mensagem.criado_em > desde,
        )
        .order_by(col(Mensagem.criado_em).desc())
        .limit(limite)
    )
    return list((await db.exec(consulta)).all())


async def inserir(db: AsyncSession, mensagem: MensagemChatMentoria) -> int:
    """Grava sem commit e devolve o `seq` gerado pelo banco."""
    comando = (
        insert(Mensagem)
        .values(
            id=mensagem.id,
            equipe_id=mensagem.equipe_id,
            hackathon_id=mensagem.hackathon_id,
            autor_id=mensagem.autor_id,
            atribuicao_id=mensagem.atribuicao_id,
            conteudo=mensagem.conteudo,
            criado_em=mensagem.criado_em,
            chave_idempotencia=mensagem.chave_idempotencia,
        )
        .returning(col(Mensagem.seq))
    )
    return (await db.exec(comando)).scalar_one()


async def listar(
    db: AsyncSession,
    equipe_id: UUID,
    limite: int,
    antes_de: int | None,
    depois_de: int | None,
) -> list[LinhaMensagem]:
    """Sempre em ordem crescente de `seq` dentro da página. Sem cursor, as mais recentes;
    `antes_de` pagina para trás e `depois_de` serve ao polling."""
    consulta = (
        select(Mensagem, Usuario.nome)
        .join(Usuario, col(Usuario.id) == col(Mensagem.autor_id))
        .where(Mensagem.equipe_id == equipe_id)
        .limit(limite)
    )
    if depois_de is not None:
        linhas = (
            await db.exec(consulta.where(col(Mensagem.seq) > depois_de).order_by(col(Mensagem.seq)))
        ).all()
        return list(linhas)
    if antes_de is not None:
        consulta = consulta.where(col(Mensagem.seq) < antes_de)
    linhas = (await db.exec(consulta.order_by(col(Mensagem.seq).desc()))).all()
    return list(reversed(linhas))


async def ultima_seq(db: AsyncSession, equipe_id: UUID) -> int:
    consulta = select(func.coalesce(func.max(Mensagem.seq), 0)).where(
        Mensagem.equipe_id == equipe_id
    )
    return (await db.exec(consulta)).one()


def _ponteiro(equipe_id: UUID, usuario_id: UUID):
    return (
        select(func.coalesce(func.max(LeituraChatMentoria.ultima_seq_lida), 0))
        .where(
            LeituraChatMentoria.equipe_id == equipe_id,
            LeituraChatMentoria.usuario_id == usuario_id,
        )
        .scalar_subquery()
    )


async def contar_nao_lidas(db: AsyncSession, equipe_id: UUID, usuario_id: UUID) -> int:
    consulta = select(func.count()).where(
        Mensagem.equipe_id == equipe_id,
        Mensagem.autor_id != usuario_id,
        col(Mensagem.seq) > _ponteiro(equipe_id, usuario_id),
    )
    return (await db.exec(consulta)).one()


async def avancar_leitura(
    db: AsyncSession, equipe_id: UUID, usuario_id: UUID, ate_seq: int
) -> None:
    """O ponteiro só avança: um valor menor ou igual ao atual não muda nada. Sem commit."""
    comando = insert(LeituraChatMentoria).values(
        equipe_id=equipe_id, usuario_id=usuario_id, ultima_seq_lida=ate_seq
    )
    comando = comando.on_conflict_do_update(
        index_elements=["equipe_id", "usuario_id"],
        set_={"ultima_seq_lida": ate_seq, "atualizada_em": func.now()},
        where=LeituraChatMentoria.ultima_seq_lida < ate_seq,
    )
    await db.exec(comando)


async def ponteiros(db: AsyncSession, equipe_id: UUID, usuario_ids: list[UUID]) -> dict[UUID, int]:
    consulta = select(LeituraChatMentoria.usuario_id, LeituraChatMentoria.ultima_seq_lida).where(
        LeituraChatMentoria.equipe_id == equipe_id,
        col(LeituraChatMentoria.usuario_id).in_(usuario_ids),
    )
    encontrados = {u: seq for u, seq in (await db.exec(consulta)).all()}
    return {u: encontrados.get(u, 0) for u in usuario_ids}


async def resumo(db: AsyncSession, usuario_id: UUID):
    """Uma consulta agrupada: equipes do usuário (mentor vigente ou integrante) com as não lidas
    e a data da última mensagem. Sem consulta por equipe."""
    minhas = union(
        select(col(AtribuicaoMentor.equipe_id).label("equipe_id")).where(
            AtribuicaoMentor.mentor_id == usuario_id,
            col(AtribuicaoMentor.encerrada_em).is_(None),
        ),
        select(col(MembroEquipe.equipe_id).label("equipe_id")).where(
            MembroEquipe.usuario_id == usuario_id
        ),
    ).subquery("minhas")
    ponteiro = func.coalesce(LeituraChatMentoria.ultima_seq_lida, 0)
    nao_lidas = func.count(Mensagem.id).filter(
        Mensagem.autor_id != usuario_id, col(Mensagem.seq) > ponteiro
    )
    consulta = (
        select(
            Equipe.id,
            Equipe.nome,
            Equipe.hackathon_id,
            nao_lidas.label("nao_lidas"),
            func.max(Mensagem.criado_em).label("ultima_mensagem_em"),
        )
        .select_from(minhas)
        .join(Equipe, col(Equipe.id) == minhas.c.equipe_id)
        .outerjoin(Mensagem, col(Mensagem.equipe_id) == col(Equipe.id))
        .outerjoin(
            LeituraChatMentoria,
            (col(LeituraChatMentoria.equipe_id) == col(Equipe.id))
            & (LeituraChatMentoria.usuario_id == usuario_id),
        )
        .group_by(Equipe.id, Equipe.nome, Equipe.hackathon_id, LeituraChatMentoria.ultima_seq_lida)
        .order_by(
            func.max(Mensagem.criado_em).desc().nulls_last(), col(Equipe.nome), col(Equipe.id)
        )
    )
    return list((await db.exec(consulta)).all())
