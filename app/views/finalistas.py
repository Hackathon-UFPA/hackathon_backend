from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.finalista import (
    FinalistaEquipeResponse,
    SelecaoFinalistasCreate,
    SelecaoFinalistasResponse,
)
from app.security.dependencias import usuario_ativo
from app.security.organizacao import gestor_do_hackathon
from app.services.finalista import (
    consultar_finalista_da_equipe,
    consultar_finalistas,
    selecionar_finalistas,
)
from app.utils.openapi import respostas_de_erro

router_admin = APIRouter(prefix="/admin/hackathons/{hackathon_id}/finalistas", tags=["Finalistas"])
router_equipe = APIRouter(prefix="/equipes/{equipe_id}/finalista", tags=["Finalistas"])
ORGANIZADOR = gestor_do_hackathon(PapelUsuario.ORGANIZADOR)


@router_admin.get(
    "",
    response_model=SelecaoFinalistasResponse,
    summary="Consultar a seleção de finalistas",
    responses=respostas_de_erro(
        {401: "Sem autenticação", 403: "Sem acesso à edição", 404: "Edição inexistente"}
    ),
)
async def finalistas(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    """Devolve a seleção de finalistas da edição, por trilha, com a posição no ranking e a agenda
    de apresentação. Acesso: gestores da edição."""
    return await consultar_finalistas(db, hackathon_id)


@router_admin.post(
    "",
    response_model=SelecaoFinalistasResponse,
    summary="Selecionar finalistas e comunicar apresentações",
    description=(
        "BE-S7-01. Exige resultado final homologado. A quantidade é configurada por trilha; "
        "os projetos devem corresponder exatamente às primeiras posições oficiais. "
        "Não aceita edição cancelada nem apresentações no passado. Apresentações online ou "
        "híbridas exigem link HTTPS. "
        "Grava a decisão e avisa todos os integrantes na central na mesma transação. "
        "Repetir o mesmo pedido devolve a seleção existente mesmo após a data marcada ou o "
        "cancelamento da edição; conteúdo diferente responde 409."
    ),
    responses=respostas_de_erro(
        {
            401: "Sem autenticação",
            403: "Sem acesso à edição",
            404: "Edição inexistente",
            409: "Edição cancelada, data passada, resultado indisponível ou seleção já concluída",
            422: "Link online inválido ou corpo malformado",
        }
    ),
)
async def selecionar(
    hackathon_id: UUID,
    dados: SelecaoFinalistasCreate,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    return await selecionar_finalistas(db, organizador, hackathon_id, dados)


@router_equipe.get(
    "",
    response_model=FinalistaEquipeResponse,
    summary="Consultar a apresentação da própria equipe",
    responses=respostas_de_erro(
        {401: "Sem autenticação", 403: "Não é integrante da equipe", 404: "Equipe inexistente"}
    ),
)
async def finalista_da_equipe(
    equipe_id: UUID,
    db: AsyncSession = Depends(get_session),
    usuario: Usuario = Depends(usuario_ativo),
):
    """Devolve a agenda de apresentação da equipe finalista (trilha, posição, data, formato e local
    ou link). Acesso: integrantes da equipe; 404 se a equipe não é finalista."""
    return await consultar_finalista_da_equipe(db, usuario, equipe_id)
