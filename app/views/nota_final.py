from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.nota_final import (
    NotaFinalEquipeResponse,
    PesosNotaFinalResponse,
    PesosNotaFinalUpdate,
    RankingResponse,
    VisibilidadeNotaFinalResponse,
    VisibilidadeNotaFinalUpdate,
)
from app.security.dependencias import usuario_ativo
from app.security.organizacao import gestor_do_hackathon
from app.services.nota_final import (
    configurar_pesos,
    consultar_nota_final_da_equipe,
    consultar_pesos,
    consultar_ranking,
    definir_visibilidade,
)
from app.utils.openapi import respostas_de_erro

router_admin = APIRouter(prefix="/admin/hackathons/{hackathon_id}", tags=["Nota final"])
router_equipe = APIRouter(prefix="/equipes/{equipe_id}/nota-final", tags=["Nota final"])

ERRO_401 = "Sem token, ou token inválido, vencido ou de conta desativada"
ERRO_403 = "Conta pendente, ou quem pede não tem permissão para esta rota"
ORGANIZADOR = gestor_do_hackathon(PapelUsuario.ORGANIZADOR)


@router_admin.get(
    "/nota-final/pesos",
    response_model=PesosNotaFinalResponse,
    summary="Consultar os pesos da nota final",
    description=(
        "RN20. Organizador (e DEV). Pesos por comitê (null enquanto não configurados) e se já "
        "estão travados pela abertura da avaliação."
    ),
    responses=respostas_de_erro({401: ERRO_401, 403: ERRO_403, 404: "Hackathon não encontrado"}),
)
async def pesos_da_nota_final(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await consultar_pesos(db, hackathon_id)


@router_admin.put(
    "/nota-final/pesos",
    response_model=PesosNotaFinalResponse,
    summary="Definir os pesos da nota final por comitê",
    description=(
        "RF51, RN20, Q23. Organizador (e DEV). Pesos em porcentagem, de 0 a 100 com até duas "
        "casas, que precisam somar exatamente 100. Sem valor padrão. Só podem ser definidos ou "
        "alterados ANTES da abertura da avaliação: com qualquer avaliação já criada, com o "
        "resultado homologado ou com o hackathon FINALIZADO/CANCELADO, mudar os valores responde "
        "409 (reenviar os valores já gravados responde 200)."
    ),
    responses=respostas_de_erro(
        {
            401: ERRO_401,
            403: ERRO_403,
            404: "Hackathon não encontrado",
            409: "Pesos travados pela abertura da avaliação",
            422: "Pesos fora de 0 a 100, com mais de duas casas ou que não somam 100",
        }
    ),
)
async def definir_pesos(
    hackathon_id: UUID,
    dados: PesosNotaFinalUpdate,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await configurar_pesos(
        db, hackathon_id, dados.peso_comite_cientifico, dados.peso_comite_tecnico
    )


@router_admin.get(
    "/ranking",
    response_model=RankingResponse,
    summary="Ranking por trilha e composição da nota final",
    description=(
        "RF50, RF51. Organizador (e DEV). Um ranking separado por trilha (o tema da proposta), "
        "só com os projetos aprovados na homologação. Cada projeto traz a composição: nota "
        "científica (média oficial homologada), nota técnica, pesos e nota final, com duas "
        "casas (HALF_UP) arredondada só no fim. Posições sem empate: maior nota final, depois "
        "maior nota técnica, maior nota científica, quem enviou antes e o id. Projeto sem todas "
        "as avaliações técnicas fica sem nota final nem posição e gera pendência. Traz só as "
        "médias de cada comitê: nunca a nota individual nem a identidade de um avaliador."
    ),
    responses=respostas_de_erro({401: ERRO_401, 403: ERRO_403, 404: "Hackathon não encontrado"}),
)
async def ranking_por_trilha(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await consultar_ranking(db, hackathon_id)


@router_admin.put(
    "/nota-final/visibilidade",
    response_model=VisibilidadeNotaFinalResponse,
    summary="Liberar ou ocultar a nota final para as equipes",
    description=(
        "RN26. Organizador (e DEV). Controla se cada equipe consulta a composição da própria "
        "nota. Liberar exige pesos configurados e nenhuma pendência no ranking (409 caso "
        "contrário), para que ninguém veja uma nota provisória. Ocultar vale a qualquer momento."
    ),
    responses=respostas_de_erro(
        {
            401: ERRO_401,
            403: ERRO_403,
            404: "Hackathon não encontrado",
            409: "Pesos não configurados ou ranking com pendências",
        }
    ),
)
async def visibilidade_da_nota_final(
    hackathon_id: UUID,
    dados: VisibilidadeNotaFinalUpdate,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await definir_visibilidade(db, hackathon_id, dados.visivel_para_equipes)


@router_equipe.get(
    "",
    response_model=NotaFinalEquipeResponse,
    summary="Consultar a composição da nota final da própria equipe",
    description=(
        "RN26. Integrantes da equipe (e DEV). Antes da liberação pelo Organizador, ou com a nota "
        "ainda incompleta, responde 200 com `visivel = false` e nenhum dado de avaliação. "
        "Depois, traz as notas de cada comitê, os pesos e a nota final da própria equipe. Não "
        "traz posição, dados de outras equipes nem nota ou identidade de avaliadores."
    ),
    responses=respostas_de_erro(
        {
            401: ERRO_401,
            403: "Conta pendente ou quem pede não é integrante da equipe",
            404: "Equipe não encontrada",
        }
    ),
)
async def nota_final_da_equipe(
    equipe_id: UUID,
    db: AsyncSession = Depends(get_session),
    usuario: Usuario = Depends(usuario_ativo),
):
    return await consultar_nota_final_da_equipe(db, usuario, equipe_id)
