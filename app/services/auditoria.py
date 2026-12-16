"""Trilha única dos fluxos críticos (BE-S7-10, RNF18).

Como usar em um service, antes do commit:

    auditoria.registrar(
        db,
        acao=AcaoAuditoria.EQUIPE_CRIADA,
        ator=usuario,
        referencia=ReferenciaAuditoria.EQUIPE,
        referencia_id=equipe.id,
        hackathon_id=equipe.hackathon_id,
        depois={"nome": equipe.nome},
    )

O evento entra na sessão de quem chama e é confirmado ou desfeito junto com a operação. Se a
auditoria não puder ser gravada, a operação também não vale. Só entram os campos listados em
`app/const/auditoria.py`: outro campo é erro de programação e levanta `CampoNaoAuditavel`."""

from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import CAMPOS_PERMITIDOS, FLUXO_DA_ACAO, AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import PapelUsuario
from app.controllers.auditoria import FiltroAuditoria, adicionar_evento, listar_eventos
from app.models import EventoAuditoria, Usuario
from app.schemas.auditoria import EventoAuditoriaResponse, TrilhaDeAuditoriaResponse
from app.security.organizacao import garantir_hackathon_da_organizacao
from app.validations.inscricao import como_utc


class CampoNaoAuditavel(ValueError):
    """O campo não está na lista de permitidos para o tipo de registro."""


def _normalizar(valor: Any, permitidos: frozenset[str]) -> Any:
    """Converte para JSON conferindo os nomes de campo em todos os níveis. Datas saem em UTC."""
    if isinstance(valor, dict):
        recusados = sorted(set(valor) - permitidos)
        if recusados:
            raise CampoNaoAuditavel(f"Campos fora da auditoria: {', '.join(recusados)}")
        return {campo: _normalizar(item, permitidos) for campo, item in valor.items()}
    if isinstance(valor, Enum):
        return valor.value
    if isinstance(valor, datetime):
        return como_utc(valor).astimezone(UTC).isoformat()
    if isinstance(valor, UUID):
        return str(valor)
    if isinstance(valor, Decimal):
        # 40 e 40.00 são o mesmo peso: sem isso, reenviar o mesmo valor pareceria uma alteração
        return format(valor.normalize(), "f")
    if isinstance(valor, list | tuple | set | frozenset):
        return [_normalizar(item, permitidos) for item in valor]
    return valor


def retrato(objeto: object, campos: Iterable[str]) -> dict[str, Any]:
    """Valores atuais dos campos. Tire um antes de alterar o objeto e outro depois."""
    return {campo: getattr(objeto, campo) for campo in campos}


def registrar(
    db: AsyncSession,
    *,
    acao: AcaoAuditoria,
    ator: Usuario | None,
    referencia: ReferenciaAuditoria,
    referencia_id: UUID,
    hackathon_id: UUID | None = None,
    organizacao_id: UUID | None = None,
    antes: dict[str, Any] | None = None,
    depois: dict[str, Any] | None = None,
) -> None:
    """Acrescenta o evento à transação de quem chama, sem commit. `ator=None` é a própria
    plataforma. Sem `organizacao_id`, o banco copia a da edição."""
    permitidos = CAMPOS_PERMITIDOS[referencia]
    adicionar_evento(
        db,
        EventoAuditoria(
            organizacao_id=organizacao_id,
            hackathon_id=hackathon_id,
            fluxo=FLUXO_DA_ACAO[acao],
            acao=acao.value,
            ator_id=ator.id if ator else None,
            ator_papel=ator.papel if ator else None,
            referencia_tipo=referencia.value,
            referencia_id=referencia_id,
            antes=_normalizar(antes, permitidos) if antes is not None else None,
            depois=_normalizar(depois, permitidos) if depois is not None else None,
        ),
    )


def registrar_alteracao(
    db: AsyncSession,
    *,
    acao: AcaoAuditoria,
    referencia: ReferenciaAuditoria,
    antes: dict[str, Any],
    depois: dict[str, Any],
    contexto: dict[str, Any] | None = None,
    **evento: Any,
) -> bool:
    """Como `registrar`, só com os campos que mudaram. Sem mudança, não grava nada e devolve
    False. `contexto` identifica o item alterado e entra em `depois`."""
    permitidos = CAMPOS_PERMITIDOS[referencia]
    de, para = _normalizar(antes, permitidos), _normalizar(depois, permitidos)
    mudou = [campo for campo in para if de.get(campo) != para[campo]]
    if not mudou:
        return False
    registrar(
        db,
        acao=acao,
        referencia=referencia,
        antes={campo: de.get(campo) for campo in mudou},
        depois={**(contexto or {}), **{campo: para[campo] for campo in mudou}},
        **evento,
    )
    return True


async def registrar_consulta_do_painel(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, lista: str, filtro: object | None = None
) -> None:
    """RF59: quem consultou o painel administrativo, qual lista e com quais filtros. O texto
    buscado pode ser o nome de alguém, então só fica registrado que houve busca. Com commit: a
    consulta não altera mais nada."""
    valores = {c: v for c, v in vars(filtro).items() if v is not None} if filtro else {}
    com_busca = valores.pop("busca", None) is not None
    registrar(
        db,
        acao=AcaoAuditoria.PAINEL_CONSULTADO,
        ator=usuario,
        referencia=ReferenciaAuditoria.EDICAO,
        referencia_id=hackathon_id,
        hackathon_id=hackathon_id,
        depois={"lista": lista, "filtros": valores, "com_busca": com_busca},
    )
    await db.commit()


def _sem_fuso(momento: datetime | None) -> datetime | None:
    return como_utc(momento).astimezone(UTC).replace(tzinfo=None) if momento else None


async def consultar_trilha(
    db: AsyncSession, usuario: Usuario, filtro: FiltroAuditoria, limite: int, deslocamento: int
) -> TrilhaDeAuditoriaResponse:
    """Eventos da organização de quem pede; DEV vê todas. Pedir a edição de outra organização
    responde 403, como nas demais rotas administrativas."""
    await garantir_hackathon_da_organizacao(db, usuario, filtro.hackathon_id)
    filtro = FiltroAuditoria(
        **{**vars(filtro), "de": _sem_fuso(filtro.de), "ate": _sem_fuso(filtro.ate)}
    )
    total, linhas = await listar_eventos(
        db,
        filtro,
        limite,
        deslocamento,
        organizacao_id=usuario.organizacao_id,
        todas_as_organizacoes=usuario.papel == PapelUsuario.DEV,
    )
    return TrilhaDeAuditoriaResponse(
        total=total,
        limite=limite,
        deslocamento=deslocamento,
        itens=[
            EventoAuditoriaResponse(**evento.model_dump(), ator_nome=ator_nome)
            for evento, ator_nome in linhas
        ],
    )
