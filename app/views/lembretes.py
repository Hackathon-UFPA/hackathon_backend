from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.lembretes import ExecucaoLembreteResponse, RodadaLembreteResponse
from app.security.organizacao import gestor_do_hackathon
from app.services import lembretes_prazo as service
from app.utils.openapi import respostas_de_erro

router = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/lembretes",
    tags=["Lembretes de prazo"],
    responses=respostas_de_erro(
        {
            401: "Sem token, ou token inválido, vencido ou de conta desativada.",
            403: "Perfil sem permissão, conta pendente ou edição de outra organização.",
            404: "Hackathon inexistente.",
        }
    ),
)

Db = Annotated[AsyncSession, Depends(get_session)]
Gestor = Annotated[Usuario, Depends(gestor_do_hackathon(PapelUsuario.ORGANIZADOR))]


@router.get(
    "/execucoes",
    response_model=list[ExecucaoLembreteResponse],
    summary="Consultar rodadas de lembretes da edição",
    description=(
        "BE-S7-06. Rodadas do agendador e disparos manuais que tinham avisos a enviar ou "
        "falharam, da mais recente à mais antiga. Rodadas vazias não são gravadas. Total em "
        "`X-Total-Count`. Restrito ao Organizador da edição (e DEV)."
    ),
)
async def listar_execucoes(
    response: Response,
    hackathon_id: UUID,
    db: Db,
    _: Gestor,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    deslocamento: Annotated[int, Query(ge=0)] = 0,
):
    itens, total = await service.consultar_execucoes(db, hackathon_id, limite, deslocamento)
    response.headers["X-Total-Count"] = str(total)
    return itens


@router.post(
    "/executar",
    response_model=RodadaLembreteResponse,
    summary="Executar uma rodada de lembretes agora",
    description=(
        "BE-S7-06. Roda na hora a mesma rodada do agendador, só para esta edição. Idempotente: "
        "repetir não duplica avisos (`enviados = 0`). Usa a mesma trava do agendador: se já há "
        "rodada em andamento, responde 409 sem esperar. Só avisa dentro das janelas de "
        "antecedência e nunca depois do prazo."
    ),
    responses=respostas_de_erro({409: "Já existe uma rodada de lembretes em andamento."}),
)
async def executar(hackathon_id: UUID, db: Db, _: Gestor):
    return await service.disparar_manualmente(db, hackathon_id)
