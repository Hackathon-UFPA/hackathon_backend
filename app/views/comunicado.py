from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import EstadoComunicado, PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.comunicado import (
    ComunicadoAgendar,
    ComunicadoAtualizar,
    ComunicadoCriar,
    ComunicadoResponse,
    DestinatarioResponse,
)
from app.security.organizacao import gestor_do_hackathon
from app.services import comunicado as service
from app.utils.openapi import respostas_de_erro

router = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/comunicados",
    tags=["Comunicados"],
    responses=respostas_de_erro(
        {
            401: "Sem token, ou token inválido, vencido ou de conta desativada.",
            403: "Perfil sem permissão, conta pendente ou edição de outra organização.",
            404: "Edição ou comunicado inexistente.",
        }
    ),
)

Db = Annotated[AsyncSession, Depends(get_session)]
Gestor = Annotated[Usuario, Depends(gestor_do_hackathon(PapelUsuario.ORGANIZADOR))]
Conflito = respostas_de_erro({409: "O estado do comunicado ou da edição não permite a ação."})


@router.post(
    "",
    response_model=ComunicadoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Criar rascunho de comunicado",
    description=(
        "BE-S7-07. Cria o comunicado em RASCUNHO. `segmento` vazio é a edição inteira. Texto "
        "simples (HTML é recusado; o frontend deve escapar ao exibir). `canais` aceita só "
        "`PLATAFORMA`. `corrige_comunicado_id` aponta para um comunicado PUBLICADO da mesma "
        "edição. Edição FINALIZADA ou CANCELADA responde 409."
    ),
    responses=Conflito,
)
async def criar(hackathon_id: UUID, dados: ComunicadoCriar, db: Db, ator: Gestor):
    return await service.criar(db, hackathon_id, dados, ator)


@router.get(
    "",
    response_model=list[ComunicadoResponse],
    summary="Histórico de comunicados da edição",
    description="Mais recentes primeiro. Total em `X-Total-Count`. Sem destinatários.",
)
async def listar(
    response: Response,
    hackathon_id: UUID,
    db: Db,
    _: Gestor,
    estado: EstadoComunicado | None = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    deslocamento: Annotated[int, Query(ge=0)] = 0,
):
    itens, total = await service.listar(db, hackathon_id, estado, limite, deslocamento)
    response.headers["X-Total-Count"] = str(total)
    return itens


@router.get(
    "/{comunicado_id}",
    response_model=ComunicadoResponse,
    summary="Detalhe do comunicado, com a contagem de destinatários",
    description="`total_destinatarios` (fixado) e `entregues` (avisos já criados). Sem a lista.",
)
async def detalhar(hackathon_id: UUID, comunicado_id: UUID, db: Db, _: Gestor):
    return await service.detalhar(db, hackathon_id, comunicado_id)


@router.patch(
    "/{comunicado_id}",
    response_model=ComunicadoResponse,
    summary="Editar rascunho",
    description="Só em RASCUNHO. Depois de agendado ou publicado, crie um comunicado de correção.",
    responses=Conflito,
)
async def atualizar(
    hackathon_id: UUID, comunicado_id: UUID, dados: ComunicadoAtualizar, db: Db, _: Gestor
):
    return await service.atualizar(db, hackathon_id, comunicado_id, dados)


@router.post(
    "/{comunicado_id}/agendar",
    response_model=ComunicadoResponse,
    summary="Agendar a publicação",
    description=(
        "RASCUNHO ou AGENDADO (ainda não iniciado) → AGENDADO. A data precisa ser futura (422). "
        "O agendador publica no horário, nunca antes."
    ),
    responses=Conflito,
)
async def agendar(
    hackathon_id: UUID, comunicado_id: UUID, dados: ComunicadoAgendar, db: Db, ator: Gestor
):
    return await service.agendar(db, hackathon_id, comunicado_id, dados, ator)


@router.post(
    "/{comunicado_id}/publicar",
    response_model=ComunicadoResponse,
    summary="Publicar agora",
    description=(
        "Fixa o conjunto de destinatários e cria um aviso na central de cada um. Idempotente: "
        "repetir não duplica avisos. Se algum aviso falhar, o estado segue AGENDADO e o agendador "
        "conclui só quem falta. Segmento sem destinatários ou acima do limite: 422. Se outra "
        "execução está publicando: 409."
    ),
    responses=Conflito,
)
async def publicar(hackathon_id: UUID, comunicado_id: UUID, db: Db, ator: Gestor):
    return await service.publicar(db, hackathon_id, comunicado_id, ator)


@router.post(
    "/{comunicado_id}/cancelar",
    response_model=ComunicadoResponse,
    summary="Cancelar antes da publicação",
    description=(
        "RASCUNHO ou AGENDADO que ainda não começou a publicar. Publicado não se cancela: crie "
        "um comunicado de correção."
    ),
    responses=Conflito,
)
async def cancelar(hackathon_id: UUID, comunicado_id: UUID, db: Db, ator: Gestor):
    return await service.cancelar(db, hackathon_id, comunicado_id, ator)


@router.get(
    "/{comunicado_id}/destinatarios",
    response_model=list[DestinatarioResponse],
    summary="Lista administrativa de destinatários (auditada)",
    description=(
        "Só `usuario_id` e `nome`, nunca e-mail. Cada consulta entra na trilha de auditoria. "
        "Total em `X-Total-Count`. Os destinatários nunca veem esta lista."
    ),
)
async def destinatarios(
    response: Response,
    hackathon_id: UUID,
    comunicado_id: UUID,
    db: Db,
    ator: Gestor,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    deslocamento: Annotated[int, Query(ge=0)] = 0,
):
    itens, total = await service.listar_destinatarios(
        db, hackathon_id, comunicado_id, ator, limite, deslocamento
    )
    response.headers["X-Total-Count"] = str(total)
    return itens
