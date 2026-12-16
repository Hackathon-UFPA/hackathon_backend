"""Comunicados do Organizador a públicos da edição (BE-S7-07, RF62, RF60, RNF15 a RNF17).

Ciclo: RASCUNHO → AGENDADO → PUBLICADO, ou CANCELADO antes de a publicação começar. Publicado ou
cancelado não muda nem é apagado (o banco recusa). Para corrigir, cria-se outro comunicado com
`corrige_comunicado_id`.

Publicar (agora ou no horário) é uma só rotina, `_publicar`, sob trava consultiva por comunicado
e `SELECT ... FOR UPDATE`:

1. Na primeira tentativa o segmento é resolvido UMA vez e o conjunto inteiro é gravado em
   `comunicado_destinatarios`. Quem entra no segmento depois nunca recebe, nem em retry.
2. Os avisos (`notificar`, tipo COMUNICADO, chave `comunicado:{id}` por usuário) são criados a
   partir dessa tabela, só para quem ainda não tem o aviso: repetir ou tentar de novo não duplica.
   Tenta o lote; se o lote falhar, isola cada usuário num savepoint.
3. Quando todos têm o aviso, o comunicado vira PUBLICADO. Se algum faltou, fica AGENDADO e o
   agendador completa na próxima rodada.

O canal é só a plataforma: este módulo não usa a fila de e-mails, e o chat nunca é canal de
comunicado."""

import logging
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.config import settings
from app.const.enums import EstadoComunicado, StatusHackathon, TipoNotificacao
from app.controllers import comunicado as controller
from app.controllers.equipe import get_hackathon_by_id
from app.exceptions import comunicado as erros
from app.exceptions.convite import hackathon_nao_encontrado
from app.models import Comunicado, Hackathon, Usuario
from app.schemas.comunicado import (
    ComunicadoAgendar,
    ComunicadoAtualizar,
    ComunicadoCriar,
    ComunicadoResponse,
    DestinatarioResponse,
    Segmento,
)
from app.services import auditoria
from app.services.conteudo import agora_utc
from app.services.notificacao import notificar
from app.validations.inscricao import como_utc

logger = logging.getLogger(__name__)

EDICOES_ENCERRADAS = (StatusHackathon.FINALIZADO, StatusHackathon.CANCELADO)


async def _edicao(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    edicao = await get_hackathon_by_id(db, hackathon_id)
    if edicao is None:
        hackathon_nao_encontrado()
    return edicao


def _exigir_edicao_aberta(edicao: Hackathon) -> None:
    if edicao.status in EDICOES_ENCERRADAS:
        erros.edicao_encerrada()


async def _validar_segmento(db: AsyncSession, hackathon_id: UUID, segmento: Segmento) -> None:
    """Temas, equipes e trilhas do segmento precisam ser da edição."""
    if segmento.tema_ids:
        ids = set(segmento.tema_ids)
        if await controller.contar_temas_da_edicao(db, hackathon_id, list(ids)) != len(ids):
            erros.tema_fora_da_edicao()
    if segmento.equipe_ids:
        ids = set(segmento.equipe_ids)
        if await controller.contar_equipes_da_edicao(db, hackathon_id, list(ids)) != len(ids):
            erros.equipe_fora_da_edicao()
    if segmento.trilha_codigos:
        existentes = await controller.trilhas_da_edicao(db, hackathon_id)
        for codigo in segmento.trilha_codigos:
            if codigo not in existentes:
                erros.trilha_invalida(codigo)


def _segmento_do_comunicado(comunicado: Comunicado) -> Segmento:
    return Segmento.model_validate(comunicado.segmento)


def _resposta(comunicado: Comunicado, entregues: int | None = None) -> ComunicadoResponse:
    resposta = ComunicadoResponse.model_validate(comunicado)
    resposta.entregues = entregues
    return resposta


def _registrar(
    db: AsyncSession,
    acao: AcaoAuditoria,
    comunicado: Comunicado,
    ator: Usuario | None,
    **extra,
) -> None:
    """Auditoria sem título, corpo, destinatários nem e-mail: só estado, datas, contagem e os
    NOMES dos filtros do segmento."""
    auditoria.registrar(
        db,
        acao=acao,
        ator=ator,
        referencia=ReferenciaAuditoria.COMUNICADO,
        referencia_id=comunicado.id,
        hackathon_id=comunicado.hackathon_id,
        depois={
            "estado": comunicado.estado,
            "segmento": sorted(comunicado.segmento),
            "canais": comunicado.canais,
            "total_destinatarios": comunicado.total_destinatarios,
            **extra,
        },
    )


async def _obter(
    db: AsyncSession, hackathon_id: UUID, comunicado_id: UUID, *, travar: bool = False
) -> Comunicado:
    comunicado = await controller.get_comunicado(db, hackathon_id, comunicado_id, travar=travar)
    if comunicado is None:
        erros.comunicado_nao_encontrado()
    return comunicado


async def criar(
    db: AsyncSession, hackathon_id: UUID, dados: ComunicadoCriar, ator: Usuario
) -> ComunicadoResponse:
    _exigir_edicao_aberta(await _edicao(db, hackathon_id))
    await _validar_segmento(db, hackathon_id, dados.segmento)
    if dados.corrige_comunicado_id is not None:
        original = await controller.get_comunicado(db, hackathon_id, dados.corrige_comunicado_id)
        if original is None or original.estado != EstadoComunicado.PUBLICADO:
            erros.correcao_invalida()
    comunicado = Comunicado(
        hackathon_id=hackathon_id,
        criado_por=ator.id,
        titulo=dados.titulo,
        corpo=dados.corpo,
        segmento=dados.segmento.model_dump(mode="json", exclude_none=True),
        canais=[c.value for c in dados.canais],
        corrige_comunicado_id=dados.corrige_comunicado_id,
    )
    db.add(comunicado)
    await db.flush()
    _registrar(
        db,
        AcaoAuditoria.COMUNICADO_CRIADO,
        comunicado,
        ator,
        corrige_comunicado_id=comunicado.corrige_comunicado_id,
    )
    await db.commit()
    await db.refresh(comunicado)
    return _resposta(comunicado)


async def atualizar(
    db: AsyncSession,
    hackathon_id: UUID,
    comunicado_id: UUID,
    dados: ComunicadoAtualizar,
) -> ComunicadoResponse:
    comunicado = await _obter(db, hackathon_id, comunicado_id, travar=True)
    if comunicado.estado != EstadoComunicado.RASCUNHO:
        await db.rollback()
        erros.estado_invalido("editar", comunicado.estado)
    campos = dados.model_dump(exclude_unset=True, exclude_none=True)
    if dados.segmento is not None:
        await _validar_segmento(db, hackathon_id, dados.segmento)
        campos["segmento"] = dados.segmento.model_dump(mode="json", exclude_none=True)
    if "canais" in campos:
        campos["canais"] = [c.value for c in dados.canais]
    for campo, valor in campos.items():
        setattr(comunicado, campo, valor)
    comunicado.atualizado_em = agora_utc()
    await db.commit()
    await db.refresh(comunicado)
    return _resposta(comunicado)


async def agendar(
    db: AsyncSession,
    hackathon_id: UUID,
    comunicado_id: UUID,
    dados: ComunicadoAgendar,
    ator: Usuario,
) -> ComunicadoResponse:
    _exigir_edicao_aberta(await _edicao(db, hackathon_id))
    comunicado = await _obter(db, hackathon_id, comunicado_id, travar=True)
    if comunicado.estado not in (EstadoComunicado.RASCUNHO, EstadoComunicado.AGENDADO) or (
        comunicado.destinatarios_fixados_em is not None
    ):
        await db.rollback()
        erros.estado_invalido("agendar", comunicado.estado)
    quando = como_utc(dados.agendado_para)
    if quando <= agora_utc():
        await db.rollback()
        erros.data_no_passado()
    await _validar_segmento(db, hackathon_id, _segmento_do_comunicado(comunicado))
    comunicado.estado = EstadoComunicado.AGENDADO
    comunicado.agendado_para = quando
    comunicado.agendado_por = ator.id
    comunicado.atualizado_em = agora_utc()
    await db.flush()
    _registrar(
        db,
        AcaoAuditoria.COMUNICADO_AGENDADO,
        comunicado,
        ator,
        agendado_para=quando,
    )
    await db.commit()
    await db.refresh(comunicado)
    return _resposta(comunicado)


async def cancelar(
    db: AsyncSession, hackathon_id: UUID, comunicado_id: UUID, ator: Usuario
) -> ComunicadoResponse:
    comunicado = await _obter(db, hackathon_id, comunicado_id, travar=True)
    if comunicado.estado not in (EstadoComunicado.RASCUNHO, EstadoComunicado.AGENDADO):
        await db.rollback()
        erros.estado_invalido("cancelar", comunicado.estado)
    if comunicado.destinatarios_fixados_em is not None:
        await db.rollback()
        erros.cancelamento_apos_inicio()
    _cancelar(db, comunicado, ator, agora_utc())
    await db.commit()
    await db.refresh(comunicado)
    return _resposta(comunicado)


def _cancelar(db: AsyncSession, comunicado: Comunicado, ator: Usuario | None, agora: datetime):
    comunicado.estado = EstadoComunicado.CANCELADO
    comunicado.cancelado_em = agora
    comunicado.cancelado_por = ator.id if ator else None
    comunicado.atualizado_em = agora
    _registrar(db, AcaoAuditoria.COMUNICADO_CANCELADO, comunicado, ator)


async def _fixar_destinatarios(db: AsyncSession, comunicado: Comunicado, agora: datetime) -> None:
    limite = settings.COMUNICADO_MAX_DESTINATARIOS
    ids = await controller.resolver_segmento(
        db, comunicado.hackathon_id, _segmento_do_comunicado(comunicado), limite
    )
    if not ids:
        erros.segmento_sem_destinatarios()
    if len(ids) > limite:
        erros.segmento_acima_do_limite(len(ids), limite)
    await controller.fixar_destinatarios(db, comunicado.id, ids)
    comunicado.destinatarios_fixados_em = agora
    comunicado.total_destinatarios = len(ids)
    await db.flush()


async def _criar_avisos(db: AsyncSession, comunicado: Comunicado) -> int:
    """Cria o aviso de quem do conjunto fixado ainda não tem. Lote primeiro; se o lote falhar,
    um savepoint por usuário isola o erro. Devolve quantos usuários seguem sem aviso."""
    pendentes = await controller.destinatarios_sem_aviso(db, comunicado.id)
    argumentos = {
        "chave": controller.chave_do_aviso(comunicado.id),
        "referencia_tipo": "COMUNICADO",
        "referencia_id": comunicado.id,
        "dados": {"comunicado_id": comunicado.id, "hackathon_id": comunicado.hackathon_id},
    }
    falhas = 0
    for inicio in range(0, len(pendentes), controller.LOTE_DE_AVISOS):
        lote = pendentes[inicio : inicio + controller.LOTE_DE_AVISOS]
        if (
            await notificar(
                db,
                lote,
                TipoNotificacao.COMUNICADO,
                comunicado.titulo,
                comunicado.corpo,
                **argumentos,
            )
            is not None
        ):
            continue
        for usuario_id in lote:
            criado = await notificar(
                db,
                [usuario_id],
                TipoNotificacao.COMUNICADO,
                comunicado.titulo,
                comunicado.corpo,
                **argumentos,
            )
            falhas += criado is None
    return falhas


async def _publicar(
    db: AsyncSession,
    comunicado: Comunicado,
    ator: Usuario | None,
    agora: datetime,
) -> Comunicado:
    """Sem commit. O comunicado já está travado. Idempotente: PUBLICADO volta como está."""
    if comunicado.estado == EstadoComunicado.PUBLICADO:
        return comunicado
    if comunicado.estado == EstadoComunicado.CANCELADO:
        erros.estado_invalido("publicar", comunicado.estado)
    if comunicado.destinatarios_fixados_em is None:
        await _validar_segmento(db, comunicado.hackathon_id, _segmento_do_comunicado(comunicado))
        await _fixar_destinatarios(db, comunicado, agora)
    faltam = await _criar_avisos(db, comunicado)
    if faltam == 0:
        comunicado.estado = EstadoComunicado.PUBLICADO
        comunicado.publicado_em = agora
        comunicado.publicado_por = ator.id if ator else None
        comunicado.atualizado_em = agora
        await db.flush()
        _registrar(db, AcaoAuditoria.COMUNICADO_PUBLICADO, comunicado, ator)
    else:
        # Publicação parcial: o agendador completa só quem falta, sem duplicar nem reler o segmento
        logger.warning(
            "Comunicado %s: %d destinatário(s) sem aviso, novo retry", comunicado.id, faltam
        )
        if comunicado.estado == EstadoComunicado.RASCUNHO:
            comunicado.estado = EstadoComunicado.AGENDADO
            comunicado.agendado_para = agora
            comunicado.agendado_por = ator.id if ator else None
        comunicado.atualizado_em = agora
        await db.flush()
    return comunicado


async def publicar(
    db: AsyncSession, hackathon_id: UUID, comunicado_id: UUID, ator: Usuario
) -> ComunicadoResponse:
    """Publica agora. Repetir devolve o resultado, sem duplicar avisos. Se algum destinatário
    falhar, o comunicado segue AGENDADO e o agendador conclui."""
    edicao = await _edicao(db, hackathon_id)
    await _obter(db, hackathon_id, comunicado_id)
    if not await controller.adquirir_trava_do_comunicado(db, comunicado_id):
        await db.rollback()
        erros.publicacao_em_andamento()
    comunicado = await _obter(db, hackathon_id, comunicado_id, travar=True)
    try:
        if comunicado.estado != EstadoComunicado.PUBLICADO:
            _exigir_edicao_aberta(edicao)
        comunicado = await _publicar(db, comunicado, ator, agora_utc())
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    await db.refresh(comunicado)
    return _resposta(comunicado, await controller.contar_entregues(db, comunicado.id))


async def publicar_agendados(
    db: AsyncSession, agora: datetime, *, hackathon_id: UUID | None = None
) -> int:
    """Passo do agendador: publica os AGENDADO cuja hora chegou (`agendado_para <= agora`, nunca
    antes). Cada comunicado tem a própria transação e trava; um erro não afeta os outros.
    Edição encerrada: o agendado ainda não iniciado vira CANCELADO (pela plataforma). Segmento
    que ficou vazio ou grande demais também o cancela. Devolve quantos concluiu."""
    agora = como_utc(agora)
    publicados = 0
    for h, comunicado_id in await controller.agendados_vencidos(db, agora, hackathon_id):
        try:
            if not await controller.adquirir_trava_do_comunicado(db, comunicado_id):
                await db.rollback()
                continue
            comunicado = await controller.get_comunicado(db, h, comunicado_id, travar=True)
            if comunicado is None or comunicado.estado != EstadoComunicado.AGENDADO:
                await db.rollback()
                continue
            edicao = await get_hackathon_by_id(db, h)
            if edicao.status in EDICOES_ENCERRADAS and comunicado.destinatarios_fixados_em is None:
                _cancelar(db, comunicado, None, agora)
            else:
                try:
                    await _publicar(db, comunicado, None, agora)
                except HTTPException as erro:
                    # Segmento vazio ou acima do limite: não adianta tentar de novo
                    await db.rollback()
                    comunicado = await controller.get_comunicado(db, h, comunicado_id, travar=True)
                    logger.warning("Comunicado %s cancelado: %s", comunicado_id, erro.detail)
                    _cancelar(db, comunicado, None, agora)
            estado = comunicado.estado
            await db.commit()
            publicados += estado == EstadoComunicado.PUBLICADO
        except Exception:
            await db.rollback()
            logger.exception("Falha ao publicar o comunicado %s", comunicado_id)
    return publicados


async def listar(
    db: AsyncSession,
    hackathon_id: UUID,
    estado: EstadoComunicado | None,
    limite: int,
    deslocamento: int,
) -> tuple[list[ComunicadoResponse], int]:
    await _edicao(db, hackathon_id)
    itens, total = await controller.listar_comunicados(
        db, hackathon_id, estado, limite, deslocamento
    )
    return [_resposta(c) for c in itens], total


async def detalhar(db: AsyncSession, hackathon_id: UUID, comunicado_id: UUID) -> ComunicadoResponse:
    comunicado = await _obter(db, hackathon_id, comunicado_id)
    return _resposta(comunicado, await controller.contar_entregues(db, comunicado.id))


async def listar_destinatarios(
    db: AsyncSession,
    hackathon_id: UUID,
    comunicado_id: UUID,
    ator: Usuario,
    limite: int,
    deslocamento: int,
) -> tuple[list[DestinatarioResponse], int]:
    """Consulta administrativa: cada leitura entra na trilha de auditoria (sem a lista)."""
    comunicado = await _obter(db, hackathon_id, comunicado_id)
    itens, total = await controller.listar_destinatarios(db, comunicado.id, limite, deslocamento)
    auditoria.registrar(
        db,
        acao=AcaoAuditoria.COMUNICADO_DESTINATARIOS_CONSULTADOS,
        ator=ator,
        referencia=ReferenciaAuditoria.COMUNICADO,
        referencia_id=comunicado.id,
        hackathon_id=hackathon_id,
        depois={"limite": limite, "deslocamento": deslocamento},
    )
    await db.commit()
    return [DestinatarioResponse(usuario_id=i, nome=n) for i, n in itens], total
