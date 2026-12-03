"""RF60: cada evento de mentoria vira um registro durável (`eventos_notificacao_mentoria`), um
e-mail na fila (BE-S5-05) e uma notificação na central in-app (BE-S5-04)."""

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import TipoEmail, TipoNotificacao
from app.controllers import mentoria as controller_mentoria
from app.controllers.atribuicao_mentor import vigente
from app.controllers.membro_equipe import listar_membros_com_usuario
from app.controllers.notificacao import marcar_avisos_da_equipe_como_lidos
from app.models import (
    AtribuicaoMentor,
    EntregaMentoria,
    Equipe,
    EventoNotificacaoMentoria,
    MarcoMentoria,
    Usuario,
)
from app.services.email import enfileirar, link_front
from app.services.notificacao import notificar

logger = logging.getLogger(__name__)

ACOES = {
    "ATRIBUIDA": "atribuída",
    "SUBSTITUIDA": "atualizada por substituição",
    "ENCERRADA": "encerrada",
}


async def registrar(
    db: AsyncSession,
    atribuicao: AtribuicaoMentor,
    equipe: Equipe,
    tipo: str,
    mentor_anterior: Usuario | None = None,
) -> None:
    destinatarios = {
        usuario.id: usuario for _, usuario in await listar_membros_com_usuario(db, equipe.id)
    }
    mentor = await db.get(Usuario, atribuicao.mentor_id)
    destinatarios[mentor.id] = mentor
    if mentor_anterior is not None:
        destinatarios[mentor_anterior.id] = mentor_anterior
    # Quem deixa a equipe: o mentor anterior numa substituição, ou o próprio mentor ao encerrar.
    if tipo == "ENCERRADA":
        saiu = mentor.id
    else:
        saiu = mentor_anterior.id if mentor_anterior is not None else None
    eventos = []
    for usuario in destinatarios.values():
        evento = EventoNotificacaoMentoria(
            atribuicao_id=atribuicao.id,
            usuario_id=usuario.id,
            tipo=tipo,
            mensagem=f"A mentoria da equipe {equipe.nome or equipe.id} foi {ACOES[tipo]}.",
        )
        db.add(evento)
        eventos.append(evento)
        await db.flush()
        evento.email_enfileirado = await enfileirar(
            db,
            TipoEmail.ATRIBUICAO_MENTOR,
            usuario_id=usuario.id,
            destinatario_email=usuario.email,
            destinatario_nome=usuario.nome,
            contexto={
                "nome": usuario.nome or "participante",
                "equipe_nome": equipe.nome or str(equipe.id),
                "acao": ACOES[tipo],
                "link": link_front("/mentorias"),
            },
            chave=f"mentoria:{atribuicao.id}:{tipo}:{usuario.id}",
        )
        db.add(evento)
    # Central in-app: mesma mensagem do evento, uma notificação por destinatário. Se não for
    # possível gravar, o evento fica com `publicado_na_plataforma_em` nulo (pendente).
    publicadas = await notificar(
        db,
        list(destinatarios),
        TipoNotificacao.MENTOR,
        "Mentoria da equipe",
        f"A mentoria da equipe {equipe.nome or equipe.id} foi {ACOES[tipo]}.",
        chave=f"mentoria:{atribuicao.id}:{tipo}",
        referencia_tipo="ATRIBUICAO_MENTOR",
        referencia_id=atribuicao.id,
        dados={"atribuicao_id": atribuicao.id, "equipe_id": equipe.id, "evento": tipo},
    )
    if publicadas is not None:
        agora = datetime.now(UTC)
        for evento in eventos:
            evento.publicado_na_plataforma_em = agora
            db.add(evento)
    if saiu is not None:
        await _silenciar_avisos_de_quem_saiu(db, saiu, equipe.id)


async def _silenciar_avisos_de_quem_saiu(
    db: AsyncSession, mentor_id: UUID, equipe_id: UUID
) -> None:
    """O mentor que deixou a equipe não acessa mais o chat nem as entregas dela: os avisos
    desses assuntos viram lidos. O aviso da própria mudança de mentoria continua não lido. Falha
    aqui só vai para o log (savepoint)."""
    try:
        async with db.begin_nested():
            await marcar_avisos_da_equipe_como_lidos(db, mentor_id, equipe_id)
    except Exception:
        logger.exception("Não foi possível silenciar os avisos do mentor da equipe %s", equipe_id)


async def avisar_entrega_parcial(db: AsyncSession, entrega: EntregaMentoria) -> None:
    """RF39: o mentor vigente sabe que a equipe entregou um marco parcial. Só in-app, sem
    e-mail e sem a descrição ou as referências da entrega."""
    atribuicao = await vigente(db, entrega.equipe_id)
    if atribuicao is None:
        return
    await notificar(
        db,
        [atribuicao.mentor_id],
        TipoNotificacao.MENTOR,
        "Nova entrega da equipe",
        "Uma equipe que você acompanha registrou uma entrega parcial. "
        f"Consulte em GET /equipes/{entrega.equipe_id}/mentoria/entregas/{entrega.id}.",
        chave=f"entrega_mentoria:{entrega.id}",
        referencia_tipo="ENTREGA_MENTORIA",
        referencia_id=entrega.id,
        dados={"equipe_id": entrega.equipe_id, "marco_id": entrega.marco_id},
    )


async def avisar_submissao_final(
    db: AsyncSession, entrega: EntregaMentoria, versao_id: UUID | None = None
) -> None:
    """Idem para a submissão final (uma por equipe)."""
    atribuicao = await vigente(db, entrega.equipe_id)
    if atribuicao is None:
        return
    await notificar(
        db,
        [atribuicao.mentor_id],
        TipoNotificacao.MENTOR,
        "Submissão final da equipe",
        "Uma equipe que você acompanha registrou a submissão final. "
        f"Consulte em GET /equipes/{entrega.equipe_id}/mentoria/submissao-final.",
        chave=f"submissao_final_mentoria:{versao_id or entrega.equipe_id}",
        referencia_tipo="SUBMISSAO_FINAL_MENTORIA",
        referencia_id=entrega.id,
        dados={"equipe_id": entrega.equipe_id, "marco_id": entrega.marco_id},
    )


async def avisar_prazo_alterado(db: AsyncSession, marco: MarcoMentoria) -> None:
    """RF65: o prazo de um marco mudou (adiado ou antecipado). Avisa os integrantes das equipes
    elegíveis que ainda não entregaram o marco e os mentores vigentes dessas equipes. A chave
    usa `atualizado_em`, que muda a cada edição, para que A→B→A gere três avisos."""
    integrantes, mentores = await controller_mentoria.destinatarios_do_prazo(
        db, marco.hackathon_id, marco.id
    )
    await notificar(
        db,
        [*integrantes, *mentores],
        TipoNotificacao.MENTOR,
        "Prazo de marco alterado",
        "O prazo de um marco da mentoria foi alterado. Consulte o calendário em "
        f"GET /admin/hackathons/{marco.hackathon_id}/mentoria/marcos.",
        chave=f"marco_prazo:{marco.id}:{marco.atualizado_em.isoformat()}",
        referencia_tipo="MARCO_MENTORIA",
        referencia_id=marco.id,
        dados={"marco_id": marco.id, "hackathon_id": marco.hackathon_id},
    )
