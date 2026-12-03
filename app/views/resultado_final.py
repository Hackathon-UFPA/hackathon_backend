from uuid import UUID

from fastapi import APIRouter, Body, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.resultado_final import (
    HomologacaoResultadoFinalCreate,
    ResultadoFinalEquipeResponse,
    ResultadoFinalPublicoResponse,
    ResultadoFinalResponse,
)
from app.security.dependencias import usuario_ativo
from app.security.organizacao import gestor_do_hackathon
from app.services.resultado_final import (
    consultar_resultado_final,
    consultar_resultado_final_da_equipe,
    consultar_resultado_final_publico,
    homologar_resultado_final,
)
from app.utils.openapi import respostas_de_erro

router_admin = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/resultado-final", tags=["Resultado final"]
)
router_publico = APIRouter(prefix="/hackathons/{hackathon_id}", tags=["Resultado final"])
router_equipe = APIRouter(prefix="/equipes/{equipe_id}/resultado-final", tags=["Resultado final"])

ERRO_401 = "Sem token, ou token inválido, vencido ou de conta desativada"
ERRO_403 = "Conta pendente, ou quem pede não tem permissão para esta rota"
ORGANIZADOR = gestor_do_hackathon(PapelUsuario.ORGANIZADOR)


@router_admin.get(
    "",
    response_model=ResultadoFinalResponse,
    summary="Consultar o resultado final (prévia ou homologado)",
    description=(
        "BE-S6-12. Organizador (e DEV). Antes da homologação, mostra a prévia calculada pelo "
        "ranking da nota final (situação, trilha, posição e composição de cada projeto), as "
        "`pendencias` e `pode_homologar`. Depois, devolve o retrato oficial, que não muda mais, "
        "com quem homologou, quando, os pesos usados e quantos avisos foram criados."
    ),
    responses=respostas_de_erro({401: ERRO_401, 403: ERRO_403, 404: "Hackathon não encontrado"}),
)
async def resultado_final(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await consultar_resultado_final(db, hackathon_id)


@router_admin.post(
    "/homologar",
    response_model=ResultadoFinalResponse,
    summary="Homologar o resultado final",
    description=(
        "BE-S6-12 (RF52, RF53, RN14, RN20, RN22, RN26). Organizador (e DEV). Oficializa o "
        "ranking quando todas as avaliações técnicas elegíveis estão concluídas e consolidadas. "
        "Grava um retrato imutável (pesos, notas, trilha, posição e pareceres anônimos) e, na "
        "mesma transação, avisa todos os integrantes das equipes na central de notificações "
        "(tipo RESULTADO_FINAL). Se não for possível avisar, nada é gravado. Depois disso, "
        "designações, conflitos, substituições e avaliações técnicas respondem 409. "
        "`divulgar_posicoes` (padrão false) decide se a posição aparece para as equipes e na "
        "lista pública; corpo vazio vale como false."
    ),
    responses=respostas_de_erro(
        {
            401: ERRO_401,
            403: ERRO_403,
            404: "Hackathon não encontrado",
            409: "Resultado final já homologado ou ranking com pendências",
            422: "Corpo com campo desconhecido",
        }
    ),
)
async def homologar(
    hackathon_id: UUID,
    dados: HomologacaoResultadoFinalCreate | None = Body(default=None),
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    divulgar_posicoes = dados.divulgar_posicoes if dados is not None else False
    return await homologar_resultado_final(db, organizador, hackathon_id, divulgar_posicoes)


@router_publico.get(
    "/resultado-final",
    response_model=ResultadoFinalPublicoResponse,
    summary="Resultado final (público)",
    description=(
        "BE-S6-12. Não exige login. Antes da homologação responde 200 com `divulgado = false` "
        "e nenhuma trilha: nada do resultado final é exposto. Depois, lista por trilha os "
        "projetos classificados com equipe, título e tema. Nunca traz notas, pareceres nem "
        "projetos não aprovados. A posição só aparece se o Organizador autorizou na "
        "homologação; sem ela, a ordem é alfabética pela equipe."
    ),
    responses=respostas_de_erro({404: "Hackathon não encontrado"}),
)
async def resultado_final_publico(hackathon_id: UUID, db: AsyncSession = Depends(get_session)):
    return await consultar_resultado_final_publico(db, hackathon_id)


@router_equipe.get(
    "",
    response_model=ResultadoFinalEquipeResponse,
    summary="Consultar o resultado final da própria equipe",
    description=(
        "BE-S6-12 (RN26). Integrantes da equipe (e DEV). Antes da homologação responde 200 "
        "com `divulgado = false` e nenhum dado de avaliação. Depois, traz a situação "
        "(CLASSIFICADO ou NAO_APROVADO), a trilha, a composição da própria nota e os pareceres "
        "do Comitê Técnico sem identificar quem os escreveu nem a nota de cada avaliador. A "
        "posição só aparece se o Organizador autorizou."
    ),
    responses=respostas_de_erro(
        {
            401: ERRO_401,
            403: "Conta pendente ou quem pede não é integrante da equipe",
            404: "Equipe não encontrada, ou sem projeto no resultado final homologado",
        }
    ),
)
async def resultado_final_da_equipe(
    equipe_id: UUID,
    db: AsyncSession = Depends(get_session),
    usuario: Usuario = Depends(usuario_ativo),
):
    return await consultar_resultado_final_da_equipe(db, usuario, equipe_id)
