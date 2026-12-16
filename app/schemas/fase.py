"""Contratos das fases do edital (BE-S7-05, RF59)."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.const.enums import FaseDoEdital, StatusHackathon, TipoMudancaDeFase
from app.const.fases import TAMANHO_MAXIMO_DA_JUSTIFICATIVA, TAMANHO_MINIMO_DA_JUSTIFICATIVA
from app.schemas.conteudo import DataUtc


def _exigir_fuso(momento: datetime) -> datetime:
    if momento.tzinfo is None:
        raise ValueError("informe o fuso horário, por exemplo 2026-12-20T23:59:00-03:00")
    return momento


def _justificativa(texto: str | None) -> str | None:
    """Texto livre: sem espaços nas pontas; em branco vale como não informado."""
    if texto is None:
        return None
    texto = texto.strip()
    if not texto:
        return None
    if not TAMANHO_MINIMO_DA_JUSTIFICATIVA <= len(texto) <= TAMANHO_MAXIMO_DA_JUSTIFICATIVA:
        raise ValueError(
            f"a justificativa tem de {TAMANHO_MINIMO_DA_JUSTIFICATIVA} a "
            f"{TAMANHO_MAXIMO_DA_JUSTIFICATIVA} caracteres"
        )
    return texto


DataComFuso = Annotated[datetime, AfterValidator(_exigir_fuso)]
Justificativa = Annotated[str | None, AfterValidator(_justificativa)]


class SituacaoDaFase(StrEnum):
    """Calculada pelas datas na hora da consulta; não existe no banco."""

    SEM_PRAZO = "SEM_PRAZO"
    NAO_INICIADA = "NAO_INICIADA"
    EM_ANDAMENTO = "EM_ANDAMENTO"
    ENCERRADA = "ENCERRADA"


class TransicaoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_destino: StatusHackathon
    justificativa: Justificativa = Field(
        default=None, description="Obrigatória na reabertura das inscrições"
    )
    novo_fim_inscricoes: DataComFuso | None = Field(
        default=None,
        description="Só na reabertura das inscrições: novo fim do prazo, no futuro, com fuso",
    )


def _justificativa_obrigatoria(texto: str) -> str:
    limpo = _justificativa(texto)
    if limpo is None:
        raise ValueError("a justificativa é obrigatória")
    return limpo


class ProrrogacaoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    novo_fim: DataComFuso = Field(description="Novo fim da fase, depois do atual, com fuso")
    justificativa: Annotated[str, AfterValidator(_justificativa_obrigatoria)]


class FaseNoEdital(BaseModel):
    fase: FaseDoEdital
    inicio: DataUtc | None
    fim: DataUtc | None
    situacao: SituacaoDaFase
    prorrogavel: bool = Field(
        description="Verdadeiro quando a rota de prorrogação aceita esta fase agora"
    )


class TransicaoPermitida(BaseModel):
    status_destino: StatusHackathon
    tipo: TipoMudancaDeFase
    exige_justificativa: bool
    exige_novo_fim_inscricoes: bool


class FasesResponse(BaseModel):
    hackathon_id: UUID
    status: StatusHackathon | None
    resultado_cientifico_homologado: bool = Field(
        description="Depois dele, as datas do edital e a reabertura das inscrições ficam travadas"
    )
    fases: list[FaseNoEdital]
    transicoes: list[TransicaoPermitida] = Field(
        description="Mudanças de status aceitas agora, na rota de transições"
    )


class MudancaDeFaseResponse(BaseModel):
    id: UUID
    tipo: TipoMudancaDeFase
    usuario_id: UUID
    usuario_nome: str | None
    status_anterior: StatusHackathon
    status_novo: StatusHackathon
    fase: FaseDoEdital | None
    fim_anterior: DataUtc | None
    fim_novo: DataUtc | None
    justificativa: str | None
    criada_em: DataUtc


class HistoricoDeFasesResponse(BaseModel):
    total: int = Field(description="Registros da edição, antes da paginação")
    limite: int
    deslocamento: int
    itens: list[MudancaDeFaseResponse]
