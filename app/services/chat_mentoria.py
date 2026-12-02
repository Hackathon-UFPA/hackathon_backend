"""Chat privado equipe–mentor com histórico (BE-S6-05, RF43, RF38, RF60, RN16).

Participam o mentor com atribuição vigente, os integrantes da equipe e DEV. O gestor da
organização NÃO participa: a conversa é privada. Quem está fora recebe o mesmo 404 de uma equipe
inexistente. Mensagens são imutáveis (Q30, pendente: guardar tudo, sem apagar nem moderar).

O envio toma um lock por equipe: dentro da equipe `seq` cresce na ordem de commit, e o cursor
(`depois_de`) nunca perde mensagem. O limite de envio é contado no próprio banco, dentro desse lock.
"""

import logging
import math
from collections import defaultdict
from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.const.enums import PapelUsuario, TipoNotificacao
from app.controllers import chat_mentoria as controller
from app.controllers.atribuicao_mentor import vigente
from app.controllers.equipe import get_equipe_by_id
from app.controllers.feedback_mentoria import vigente_travada
from app.controllers.membro_equipe import get_membro, listar_membros
from app.controllers.notificacao import marcar_do_chat_como_lidas
from app.exceptions.atribuicao_mentor import conflito_mentoria
from app.exceptions.chat_mentoria import cursor_invalido, limite_de_mensagens, seq_inexistente
from app.exceptions.convite import equipe_nao_encontrada
from app.exceptions.db import erro_de_integridade_sql
from app.models import AtribuicaoMentor, Equipe, Hackathon, MensagemChatMentoria, Usuario
from app.schemas.chat_mentoria import (
    LeituraChatCreate,
    LeituraChatResponse,
    MensagemChatCreate,
    MensagemChatResponse,
    NaoLidasChatResponse,
    ResumoChatEquipe,
    ResumoChatResponse,
)
from app.security.organizacao import mesma_organizacao
from app.services.atribuicao_mentor import exigir_edicao_nao_encerrada
from app.services.conteudo import agora_utc
from app.services.hackathon import obter_acessivel
from app.services.mentoria import _equipe_autorizada
from app.services.notificacao import notificar

logger = logging.getLogger(__name__)

TITULO_NOTIFICACAO = "Nova mensagem na mentoria"


def resposta(
    mensagem: MensagemChatMentoria, autor_nome: str | None, usuario_id: UUID
) -> MensagemChatResponse:
    return MensagemChatResponse(
        seq=mensagem.seq,
        autor_nome=autor_nome,
        minha=mensagem.autor_id == usuario_id,
        conteudo=mensagem.conteudo,
        criado_em=mensagem.criado_em,
    )


async def _autorizar(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID
) -> tuple[Equipe, Hackathon]:
    """Participante da conversa ou 404 (o mesmo de uma equipe inexistente)."""
    equipe = await get_equipe_by_id(db, equipe_id)
    if equipe is None:
        equipe_nao_encontrada()
    try:
        hackathon = await obter_acessivel(db, equipe.hackathon_id, usuario)
    except HTTPException:
        equipe_nao_encontrada()
    if usuario.papel == PapelUsuario.DEV:
        return equipe, hackathon
    if usuario.papel == PapelUsuario.MENTOR and mesma_organizacao(
        usuario, hackathon.organizacao_id
    ):
        atribuicao = await vigente(db, equipe.id)
        if atribuicao is not None and atribuicao.mentor_id == usuario.id:
            return equipe, hackathon
    if usuario.papel == PapelUsuario.PARTICIPANTE:
        if await get_membro(db, equipe.id, usuario.id) is not None:
            return equipe, hackathon
    equipe_nao_encontrada()


async def _repeticao(
    db: AsyncSession, usuario_id: UUID, equipe_id: UUID, dados: MensagemChatCreate, chave: str
) -> MensagemChatResponse | None:
    linha = await controller.get_por_chave(db, usuario_id, chave)
    if linha is None:
        return None
    mensagem, nome = linha
    if mensagem.equipe_id != equipe_id or mensagem.conteudo != dados.conteudo:
        conflito_mentoria("A Idempotency-Key já foi usada com outro conteúdo.")
    return resposta(mensagem, nome, usuario_id)


async def _exigir_dentro_do_limite(db: AsyncSession, usuario_id: UUID, equipe_id: UUID) -> None:
    limite = settings.CHAT_MENTORIA_LIMITE_MENSAGENS
    janela = timedelta(seconds=settings.CHAT_MENTORIA_JANELA_SEGUNDOS)
    agora = agora_utc()
    recentes = await controller.envios_recentes(db, usuario_id, equipe_id, agora - janela, limite)
    if len(recentes) >= limite:
        # Uma vaga abre quando a mais antiga das `limite` mensagens sai da janela.
        espera = (recentes[-1] + janela - agora).total_seconds()
        limite_de_mensagens(max(1, math.ceil(espera)))


async def _notificar_mensagem(
    db: AsyncSession, equipe: Equipe, autor_id: UUID, atribuicao: AtribuicaoMentor | None
) -> None:
    """Aviso in-app (nunca e-mail) e sem o texto. Destinatários: mentor vigente e integrantes,
    menos o autor. A chave inclui o ponteiro de leitura do destinatário: enquanto ele não lê, as
    novas mensagens caem na mesma chave (um aviso por conversa). Se o destinatário marcou esse
    aviso como lido na central sem abrir o chat, a nova mensagem o reabre (não lido, `criado_em`
    renovado). Uma falha aqui não derruba a mensagem (savepoint)."""
    try:
        async with db.begin_nested():
            destinatarios = {m.usuario_id for m in await listar_membros(db, equipe.id)}
            if atribuicao is not None:
                destinatarios.add(atribuicao.mentor_id)
            destinatarios.discard(autor_id)
            if not destinatarios:
                return
            ponteiros = await controller.ponteiros(db, equipe.id, sorted(destinatarios))
            por_ponteiro: dict[int, list[UUID]] = defaultdict(list)
            for usuario_id, seq in ponteiros.items():
                por_ponteiro[seq].append(usuario_id)
            for seq, usuarios in por_ponteiro.items():
                await notificar(
                    db,
                    usuarios,
                    TipoNotificacao.CHAT,
                    TITULO_NOTIFICACAO,
                    "Há novas mensagens no chat da mentoria da equipe. "
                    f"Consulte em GET /equipes/{equipe.id}/mentoria/chat/mensagens.",
                    chave=f"chat_mentoria:{equipe.id}:{seq}",
                    referencia_tipo="CHAT_MENTORIA",
                    referencia_id=equipe.id,
                    dados={"equipe_id": equipe.id},
                    reabrir=True,
                )
    except Exception:
        logger.exception("Não foi possível avisar sobre a mensagem do chat da equipe %s", equipe.id)


async def enviar(
    db: AsyncSession,
    usuario: Usuario,
    equipe_id: UUID,
    dados: MensagemChatCreate,
    chave: str | None,
) -> tuple[MensagemChatResponse, bool]:
    """Devolve a mensagem e se ela foi criada agora (False numa repetição da mesma chave)."""
    equipe, hackathon = await _autorizar(db, usuario, equipe_id)
    # Autor e nome vêm do JWT; o rollback expira objetos da sessão, então guardamos agora.
    usuario_id, nome = usuario.id, usuario.nome
    await controller.travar_equipe(db, equipe.id)
    atribuicao = await vigente_travada(db, equipe.id)
    eh_mentor = usuario.papel == PapelUsuario.MENTOR
    if eh_mentor and (atribuicao is None or atribuicao.mentor_id != usuario_id):
        equipe_nao_encontrada()  # substituído enquanto o pedido esperava o lock
    # A chave vem antes do limite e das regras de estado: um retry idempotente nunca dá 429.
    if chave is not None and (
        repetido := await _repeticao(db, usuario_id, equipe.id, dados, chave)
    ):
        return repetido, False
    if atribuicao is None:
        conflito_mentoria("A equipe não tem mentor vigente.")
    exigir_edicao_nao_encerrada(hackathon)
    if not await _equipe_autorizada(db, equipe):
        conflito_mentoria("A equipe precisa estar homologada e ter proposta aprovada.")
    await _exigir_dentro_do_limite(db, usuario_id, equipe.id)

    mensagem = MensagemChatMentoria(
        equipe_id=equipe.id,
        hackathon_id=equipe.hackathon_id,
        autor_id=usuario_id,
        atribuicao_id=atribuicao.id if eh_mentor else None,
        conteudo=dados.conteudo,
        criado_em=agora_utc(),
        chave_idempotencia=chave,
    )
    try:
        mensagem.seq = await controller.inserir(db, mensagem)
        await _notificar_mensagem(db, equipe, usuario_id, atribuicao)
        await db.commit()
    except IntegrityError as erro:
        await db.rollback()
        if "uq_mensagens_chat_mentoria_autor_chave" in str(erro.orig) and chave is not None:
            repetido = await _repeticao(db, usuario_id, equipe_id, dados, chave)
            if repetido is not None:
                return repetido, False
        erro_de_integridade_sql(erro)
    return resposta(mensagem, nome, usuario_id), True


async def listar(
    db: AsyncSession,
    usuario: Usuario,
    equipe_id: UUID,
    limite: int,
    antes_de: int | None,
    depois_de: int | None,
) -> list[MensagemChatResponse]:
    if antes_de is not None and depois_de is not None:
        cursor_invalido()
    await _autorizar(db, usuario, equipe_id)
    linhas = await controller.listar(db, equipe_id, limite, antes_de, depois_de)
    return [resposta(mensagem, nome, usuario.id) for mensagem, nome in linhas]


async def marcar_lida(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID, dados: LeituraChatCreate | None
) -> LeituraChatResponse:
    """Estado pessoal: funciona mesmo com a edição encerrada. O ponteiro só avança. Ao zerar as
    não lidas, o aviso do chat na central também vira lido."""
    await _autorizar(db, usuario, equipe_id)
    usuario_id = usuario.id
    ultima = await controller.ultima_seq(db, equipe_id)
    ate_seq = dados.ate_seq if dados is not None and dados.ate_seq is not None else ultima
    if ate_seq > ultima:
        seq_inexistente()
    await controller.avancar_leitura(db, equipe_id, usuario_id, ate_seq)
    nao_lidas = await controller.contar_nao_lidas(db, equipe_id, usuario_id)
    if nao_lidas == 0:
        await marcar_do_chat_como_lidas(db, usuario_id, equipe_id)
    await db.commit()
    return LeituraChatResponse(nao_lidas=nao_lidas)


async def nao_lidas(db: AsyncSession, usuario: Usuario, equipe_id: UUID) -> NaoLidasChatResponse:
    await _autorizar(db, usuario, equipe_id)
    return NaoLidasChatResponse(
        nao_lidas=await controller.contar_nao_lidas(db, equipe_id, usuario.id),
        ultima_seq=await controller.ultima_seq(db, equipe_id),
    )


async def resumo(db: AsyncSession, usuario: Usuario) -> ResumoChatResponse:
    linhas = await controller.resumo(db, usuario.id)
    equipes = [
        ResumoChatEquipe(
            equipe_id=equipe_id,
            equipe_nome=nome,
            hackathon_id=hackathon_id,
            nao_lidas=nao_lidas,
            ultima_mensagem_em=ultima,
        )
        for equipe_id, nome, hackathon_id, nao_lidas, ultima in linhas
    ]
    return ResumoChatResponse(total_nao_lidas=sum(e.nao_lidas for e in equipes), equipes=equipes)
