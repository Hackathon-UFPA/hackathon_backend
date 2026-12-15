from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import CategoriaEquipe, FaseRubrica, SituacaoEquipe, StatusProposta
from app.controllers.painel_admin import FiltroAvaliacoes, FiltroEquipes, FiltroPropostas
from app.db.db import get_session
from app.models import Usuario
from app.schemas.painel_admin import (
    AndamentoAvaliacao,
    AvaliacoesDoPainelResponse,
    EquipesDoPainelResponse,
    PainelAdminResponse,
    PropostaDaEquipe,
    PropostasDoPainelResponse,
    ResultadoDaProposta,
    SituacaoAvaliacaoNoPainel,
)
from app.security.organizacao import gestor_do_hackathon
from app.security.permissoes import PERFIS_QUE_ACOMPANHAM_PAINEL_ADMIN
from app.services import painel_admin as service
from app.services.auditoria import registrar_consulta_do_painel
from app.utils.openapi import respostas_de_erro

router = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/painel",
    tags=["Painel administrativo"],
    responses=respostas_de_erro(
        {
            401: "Sem token, ou token inválido, vencido ou de conta desativada",
            403: "Perfil sem permissão, conta pendente ou edição de outra organização",
            404: "Edição inexistente",
        }
    ),
)

Db = Annotated[AsyncSession, Depends(get_session)]
Organizador = Annotated[Usuario, Depends(gestor_do_hackathon(*PERFIS_QUE_ACOMPANHAM_PAINEL_ADMIN))]
Limite = Annotated[int, Query(ge=1, le=100, description="Itens por página")]
Deslocamento = Annotated[int, Query(ge=0, description="Itens a pular, para a próxima página")]
Busca = Annotated[
    str | None, Query(max_length=100, description="Parte do texto, sem diferenciar maiúsculas")
]


def _busca(texto: str | None) -> str | None:
    return (texto or "").strip() or None


@router.get(
    "",
    response_model=PainelAdminResponse,
    summary="Indicadores da edição",
    description=(
        "RF58, RF59. Números agregados da edição: usuários, equipes por situação e categoria, "
        "propostas por tema e status, avaliações científicas e técnicas, submissões finais, "
        "resultados homologados e pendências. Os valores vêm do banco na hora da consulta. "
        "Organizador da organização dona da edição (e DEV). Não traz e-mails, notas, pareceres "
        "nem outros dados pessoais: para detalhar um número, use as listas abaixo."
    ),
)
async def indicadores(hackathon_id: UUID, db: Db, organizador: Organizador):
    resposta = await service.painel(db, hackathon_id)
    await registrar_consulta_do_painel(db, organizador, hackathon_id, "indicadores")
    return resposta


@router.get(
    "/equipes",
    response_model=EquipesDoPainelResponse,
    summary="Equipes da edição",
    description=(
        "RF58. Equipes com situação, categoria, quantidade de integrantes e situação da proposta, "
        "em ordem alfabética. Filtros combináveis por `situacao`, `categoria`, `proposta`, "
        "`tema_id` e `busca` (parte do nome). `total` conta as equipes que atendem aos filtros, "
        "antes da paginação. Não traz integrantes, e-mails nem comprovantes."
    ),
    responses=respostas_de_erro({422: "Filtro ou paginação inválidos"}),
)
async def equipes(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    situacao: SituacaoEquipe | None = None,
    categoria: CategoriaEquipe | None = None,
    proposta: PropostaDaEquipe | None = None,
    tema_id: UUID | None = None,
    busca: Busca = None,
    limite: Limite = 50,
    deslocamento: Deslocamento = 0,
):
    filtro = FiltroEquipes(situacao, categoria, proposta, tema_id, _busca(busca))
    resposta = await service.listar_equipes(db, hackathon_id, filtro, limite, deslocamento)
    await registrar_consulta_do_painel(db, organizador, hackathon_id, "equipes", filtro)
    return resposta


@router.get(
    "/propostas",
    response_model=PropostasDoPainelResponse,
    summary="Propostas da edição",
    description=(
        "RF58. Propostas com tema, status, andamento da avaliação e decisão homologada, em ordem "
        "alfabética da equipe. Filtros combináveis por `status`, `tema_id`, `resultado`, "
        "`avaliacao` e `busca` (parte do título ou do nome da equipe). `avaliacao=SEM_AVALIADORES` "
        "lista as propostas enviadas que ainda não foram distribuídas. Não traz o conteúdo da "
        "proposta, notas nem pareceres."
    ),
    responses=respostas_de_erro({422: "Filtro ou paginação inválidos"}),
)
async def propostas(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    status: StatusProposta | None = None,
    tema_id: UUID | None = None,
    resultado: ResultadoDaProposta | None = None,
    avaliacao: AndamentoAvaliacao | None = None,
    busca: Busca = None,
    limite: Limite = 50,
    deslocamento: Deslocamento = 0,
):
    filtro = FiltroPropostas(status, tema_id, resultado, avaliacao, _busca(busca))
    resposta = await service.listar_propostas(db, hackathon_id, filtro, limite, deslocamento)
    await registrar_consulta_do_painel(db, organizador, hackathon_id, "propostas", filtro)
    return resposta


@router.get(
    "/avaliacoes",
    response_model=AvaliacoesDoPainelResponse,
    summary="Avaliações designadas",
    description=(
        "RF58. Uma linha por avaliador designado, nas duas fases: `PROPOSTA` (Comitê Científico) "
        "e `PROJETO_FINAL` (Comitê Técnico, só designações vigentes). `situacao` é `PENDENTE` "
        "(sem avaliação iniciada), `RASCUNHO` ou `ENVIADA`. Filtros combináveis por `fase`, "
        "`situacao` e `avaliador_id`. Ordem: fase, nome da equipe e do avaliador. Não traz "
        "nota, parecer, recomendação nem e-mail do avaliador."
    ),
    responses=respostas_de_erro({422: "Filtro ou paginação inválidos"}),
)
async def avaliacoes(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    fase: FaseRubrica | None = None,
    situacao: SituacaoAvaliacaoNoPainel | None = None,
    avaliador_id: UUID | None = None,
    limite: Limite = 50,
    deslocamento: Deslocamento = 0,
):
    filtro = FiltroAvaliacoes(fase, situacao, avaliador_id)
    resposta = await service.listar_avaliacoes(db, hackathon_id, filtro, limite, deslocamento)
    await registrar_consulta_do_painel(db, organizador, hackathon_id, "avaliacoes", filtro)
    return resposta
