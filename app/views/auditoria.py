from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import FluxoAuditoria
from app.controllers.auditoria import FiltroAuditoria
from app.db.db import get_session
from app.models import Usuario
from app.schemas.auditoria import TrilhaDeAuditoriaResponse
from app.security.dependencias import exigir_papeis
from app.security.permissoes import PERFIS_QUE_CONSULTAM_AUDITORIA
from app.services import auditoria as service
from app.utils.openapi import respostas_de_erro

router = APIRouter(prefix="/admin/auditoria", tags=["Auditoria"])


@router.get(
    "",
    response_model=TrilhaDeAuditoriaResponse,
    summary="Trilha de auditoria dos fluxos críticos",
    description=(
        "RNF18. Quem fez o quê, quando (UTC) e em qual registro, com os valores de antes e de "
        "depois, do mais recente para o mais antigo. Cobre equipes, envio e versões da proposta, "
        "avaliações, resultados, fases da edição, mentoria, premiação, exportações e consultas ao "
        "painel. Organizador vê os eventos da própria organização; DEV, os de todas. Filtros "
        "combináveis; `referencia_id` traz a história de um registro. Não traz senha, token, "
        "e-mail, nota, parecer nem o conteúdo da proposta. A trilha é só de leitura: não há rota "
        "para alterar ou apagar eventos."
    ),
    responses=respostas_de_erro(
        {
            401: "Sem token, ou token inválido, vencido ou de conta desativada",
            403: "Perfil sem permissão, conta pendente ou edição de outra organização",
            422: "Filtro ou paginação inválidos",
        }
    ),
)
async def consultar(
    db: Annotated[AsyncSession, Depends(get_session)],
    usuario: Annotated[Usuario, Depends(exigir_papeis(*PERFIS_QUE_CONSULTAM_AUDITORIA))],
    hackathon_id: Annotated[UUID | None, Query(description="Só os eventos desta edição")] = None,
    fluxo: FluxoAuditoria | None = None,
    acao: AcaoAuditoria | None = None,
    ator_id: Annotated[UUID | None, Query(description="Quem fez")] = None,
    referencia_tipo: ReferenciaAuditoria | None = None,
    referencia_id: Annotated[UUID | None, Query(description="Registro afetado")] = None,
    de: Annotated[
        datetime | None, Query(description="A partir de, inclusive. Sem fuso, vale como UTC")
    ] = None,
    ate: Annotated[
        datetime | None, Query(description="Até, inclusive. Sem fuso, vale como UTC")
    ] = None,
    limite: Annotated[int, Query(ge=1, le=100, description="Itens por página")] = 50,
    deslocamento: Annotated[int, Query(ge=0, description="Itens a pular")] = 0,
):
    filtro = FiltroAuditoria(
        hackathon_id, fluxo, acao, ator_id, referencia_tipo, referencia_id, de, ate
    )
    return await service.consultar_trilha(db, usuario, filtro, limite, deslocamento)
