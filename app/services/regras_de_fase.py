"""Regras de fase do edital que valem para o cadastro da edição e para a rota de fases
(BE-S7-05, RF59). Fica separado do serviço da edição para os dois usarem sem se importarem."""

from datetime import UTC, datetime

from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import FaseDoEdital
from app.const.fases import CAMPOS_DA_FASE, CAMPOS_DE_PRAZO, STATUS_FINAIS
from app.controllers.resultado import get_homologacao
from app.exceptions.fase import (
    edicao_terminada,
    prazo_so_por_prorrogacao,
    resultado_homologado_bloqueia,
    status_so_pelas_fases,
)
from app.models import Hackathon
from app.schemas.hackathon import HackathonUpdate
from app.validations.inscricao import como_utc


def em_utc(momento: datetime) -> datetime:
    return como_utc(momento).astimezone(UTC)


def prazo_mudou(atual: datetime | None, novo: datetime | None) -> bool:
    if atual is None or novo is None:
        return atual is not novo
    return em_utc(atual) != em_utc(novo)


def fase_iniciada(hackathon: Hackathon, fase: FaseDoEdital, agora: datetime) -> bool:
    """A fase começou quando a data de início dela já passou. A homologação das equipes começa
    quando as inscrições terminam."""
    inicio = getattr(hackathon, CAMPOS_DA_FASE[fase][0])
    return inicio is not None and em_utc(inicio) <= agora


async def conferir_alteracao_direta(
    db: AsyncSession, hackathon: Hackathon, dados: HackathonUpdate, agora: datetime
) -> None:
    """O `PATCH` da edição não muda o status nem o prazo de uma fase em andamento: isso passa
    pela rota de fases, que exige justificativa e deixa histórico. Prazos ficam travados na
    edição finalizada ou cancelada e depois da homologação do resultado científico.

    Chamar com a linha da edição travada, antes de aplicar as alterações."""
    campos = dados.model_fields_set
    if "status" in campos and hackathon.status is not None and dados.status != hackathon.status:
        status_so_pelas_fases()

    mudados = [
        campo
        for campo in CAMPOS_DE_PRAZO
        if campo in campos and prazo_mudou(getattr(hackathon, campo), getattr(dados, campo))
    ]
    if not mudados:
        return
    if hackathon.status in STATUS_FINAIS:
        edicao_terminada("o prazo")
    if await get_homologacao(db, hackathon.id) is not None:
        resultado_homologado_bloqueia("o prazo")
    for fase, (_, fim) in CAMPOS_DA_FASE.items():
        if fim in mudados and fase_iniciada(hackathon, fase, agora):
            prazo_so_por_prorrogacao(fase)
