from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import FaseDoEdital
from app.db.db import get_session
from app.models import Usuario
from app.schemas.fase import (
    FasesResponse,
    HistoricoDeFasesResponse,
    ProrrogacaoCreate,
    TransicaoCreate,
)
from app.security.organizacao import gestor_do_hackathon
from app.security.permissoes import PERFIS_QUE_GERENCIAM_EDITAL
from app.services import fase as service
from app.utils.openapi import respostas_de_erro

router = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/fases",
    tags=["Fases do edital"],
    responses=respostas_de_erro(
        {
            401: "Sem token, ou token inválido, vencido ou de conta desativada",
            403: "Perfil sem permissão, conta pendente ou edição de outra organização",
            404: "Edição inexistente",
        }
    ),
)

Db = Annotated[AsyncSession, Depends(get_session)]
Gestor = Annotated[Usuario, Depends(gestor_do_hackathon(*PERFIS_QUE_GERENCIAM_EDITAL))]


@router.get(
    "",
    response_model=FasesResponse,
    summary="Situação das fases do edital",
    description=(
        "RF59. Status da edição, situação de cada fase (inscrições, homologação das equipes e "
        "envio de propostas: `SEM_PRAZO`, `NAO_INICIADA`, `EM_ANDAMENTO` ou `ENCERRADA`, pelas "
        "datas), se ela aceita prorrogação agora e as mudanças de status permitidas. Organizador "
        "da organização dona da edição (e DEV)."
    ),
)
async def situacao_das_fases(hackathon_id: UUID, db: Db, _: Gestor):
    return await service.consultar(db, hackathon_id)


@router.get(
    "/historico",
    response_model=HistoricoDeFasesResponse,
    summary="Histórico das mudanças de fase",
    description=(
        "RF59. Cada transição, reabertura e prorrogação, da mais recente para a mais antiga: quem "
        "fez, quando (UTC do servidor), de onde para onde e a justificativa."
    ),
    responses=respostas_de_erro({422: "Paginação inválida"}),
)
async def historico(
    hackathon_id: UUID,
    db: Db,
    _: Gestor,
    limite: Annotated[int, Query(ge=1, le=100, description="Itens por página")] = 50,
    deslocamento: Annotated[int, Query(ge=0, description="Itens a pular")] = 0,
):
    return await service.historico(db, hackathon_id, limite, deslocamento)


@router.post(
    "/transicoes",
    response_model=FasesResponse,
    summary="Mudar o status da edição",
    description=(
        "RF59. Um passo por vez: `RASCUNHO → INSCRICOES → INSCRICOES_ENCERRADAS → ATIVO → "
        "EM_AVALIACAO → FINALIZADO`. `CANCELADO` vale de qualquer estado que não terminou; "
        "`FINALIZADO` e `CANCELADO` são finais. O único retrocesso é reabrir as inscrições "
        "(`INSCRICOES_ENCERRADAS → INSCRICOES`): exige `justificativa` e `novo_fim_inscricoes` "
        "(futuro, com fuso) e só vale antes da homologação do resultado científico. Registra "
        "quem mudou, quando e por quê. As regras são provisórias, até a validação do Squad 1."
    ),
    responses=respostas_de_erro(
        {
            409: "Transição fora do fluxo, resultado já homologado ou edição sem status",
            422: "Justificativa ausente na reabertura, novo prazo inválido ou datas fora de ordem",
        }
    ),
)
async def transicionar(hackathon_id: UUID, dados: TransicaoCreate, db: Db, ator: Gestor):
    return await service.transicionar(db, ator, hackathon_id, dados)


@router.post(
    "/{fase}/prorrogacoes",
    response_model=FasesResponse,
    summary="Prorrogar uma fase",
    description=(
        "RF59. Estende o fim de `INSCRICOES`, `HOMOLOGACAO` ou `PROPOSTAS`, com `justificativa` "
        "obrigatória. Só estende, no futuro, sem passar do fim do evento (`data_fim`) e, nas "
        "propostas, de um marco da mentoria. Bloqueada depois da homologação do resultado "
        "científico e na edição finalizada ou cancelada. As inscrições só se prorrogam com a "
        "edição em `INSCRICOES`; para reabri-las, use as transições."
    ),
    responses=respostas_de_erro(
        {
            409: "Fase sem prazo, fora do status que aceita prorrogação, resultado homologado, "
            "edição terminada, ou novo fim além do evento ou da mentoria",
            422: "Novo fim que não estende o prazo, no passado, sem fuso ou sem justificativa",
        }
    ),
)
async def prorrogar(
    hackathon_id: UUID, fase: FaseDoEdital, dados: ProrrogacaoCreate, db: Db, ator: Gestor
):
    return await service.prorrogar(db, ator, hackathon_id, fase, dados)
