from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.publicacao_resultado import PublicacaoAdminResponse, ResultadosPublicosResponse
from app.security.organizacao import gestor_do_hackathon
from app.services.publicacao_resultado import (
    consultar_publicacao,
    publicar_resultados,
    resultados_publicos,
)
from app.utils.openapi import respostas_de_erro

TAG = "Publicação de resultados"
router_admin = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/publicacao-resultados", tags=[TAG]
)
router_publico = APIRouter(prefix="/publico/hackathons/{hackathon_id}", tags=[TAG])

ERRO_401 = "Sem token, ou token inválido, vencido ou de conta desativada"
ERRO_403 = "Conta pendente, ou quem pede não é Organizador da organização dona da edição"
ORGANIZADOR = gestor_do_hackathon(PapelUsuario.ORGANIZADOR)


@router_admin.get(
    "",
    response_model=PublicacaoAdminResponse,
    summary="Consultar a publicação dos resultados (prévia ou publicada)",
    description=(
        "BE-S7-03. Organizador (e DEV). Antes da publicação, mostra as `pendencias`, "
        "`pode_publicar` e, sem pendências, a prévia exata do que o público verá. Depois, "
        "devolve o retrato publicado, que não muda mais, com quem publicou e quando."
    ),
    responses=respostas_de_erro({401: ERRO_401, 403: ERRO_403, 404: "Hackathon não encontrado"}),
)
async def publicacao(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await consultar_publicacao(db, hackathon_id)


@router_admin.post(
    "/publicar",
    response_model=PublicacaoAdminResponse,
    summary="Publicar vencedores e resultados finais",
    description=(
        "BE-S7-03 (RF56, RN21, RN22). Organizador (e DEV). Exige o resultado final homologado, "
        "a seleção de finalistas concluída, a premiação aprovada e a edição divulgada e não "
        "cancelada. Grava um retrato único e imutável com trilhas, vencedores, prêmios e "
        "agenda das apresentações, sem integrantes, notas nem pareceres. A posição só entra "
        "se o Organizador a autorizou na homologação. Repetir o pedido devolve a publicação "
        "existente (200), inclusive depois do cancelamento. Sem corpo."
    ),
    responses=respostas_de_erro(
        {
            401: ERRO_401,
            403: ERRO_403,
            404: "Hackathon não encontrado",
            409: "Pendências para publicar (a mensagem lista todas)",
        }
    ),
)
async def publicar(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    return await publicar_resultados(db, organizador, hackathon_id)


@router_publico.get(
    "/resultados",
    response_model=ResultadosPublicosResponse,
    summary="Vencedores e resultados finais (público)",
    description=(
        "**Não exige login** (RF56, RF10). Antes da publicação responde 200 com "
        "`publicado = false` e `trilhas` vazia: nada dos vencedores é exposto, mesmo com a "
        "premiação aprovada. Depois, devolve o retrato publicado: por trilha, os vencedores "
        "com o prêmio e os finalistas com data, formato e local da apresentação (o link de "
        "apresentações online não é divulgado). `cronograma` traz a linha do tempo pública. "
        "Edição em rascunho ou inexistente responde 404."
    ),
    responses=respostas_de_erro({404: "Edição inexistente ou em rascunho"}),
)
async def resultados(hackathon_id: UUID, db: AsyncSession = Depends(get_session)):
    return await resultados_publicos(db, hackathon_id)
