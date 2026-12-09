from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.finalista import (
    EstadoFinalista,
    EstadoSelecaoFinalistas,
    FormatoApresentacaoFinalista,
)
from app.schemas.conteudo import DataUtc


class ApresentacaoFinalistaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submissao_id: UUID
    apresentacao_em: datetime
    local_ou_link: str = Field(min_length=1, max_length=2048)
    formato: FormatoApresentacaoFinalista

    @field_validator("apresentacao_em")
    @classmethod
    def exigir_fuso(cls, valor: datetime) -> datetime:
        if valor.tzinfo is None or valor.utcoffset() is None:
            raise ValueError("Informe data e horário com fuso horário")
        return valor

    @field_validator("local_ou_link")
    @classmethod
    def exigir_local(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Informe local ou link da apresentação")
        return valor


class TrilhaFinalistasCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo: str = Field(min_length=1)
    quantidade: int = Field(gt=0)
    apresentacoes: list[ApresentacaoFinalistaCreate] = Field(min_length=1)


class SelecaoFinalistasCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trilhas: list[TrilhaFinalistasCreate] = Field(min_length=1)


class FinalistaResponse(BaseModel):
    finalista_id: UUID
    resultado_final_id: UUID
    submissao_id: UUID
    equipe_id: UUID
    equipe_nome: str | None = None
    titulo: str | None = None
    trilha_codigo: str
    posicao: int
    estado: EstadoFinalista
    apresentacao_em: DataUtc
    local_ou_link: str
    formato: FormatoApresentacaoFinalista


class TrilhaFinalistasResponse(BaseModel):
    codigo: str
    titulo: str
    quantidade: int
    finalistas: list[FinalistaResponse]


class SelecaoFinalistasResponse(BaseModel):
    hackathon_id: UUID
    homologacao_id: UUID | None = None
    selecao_id: UUID | None = None
    estado: EstadoSelecaoFinalistas | None = None
    decidido_por: UUID | None = None
    decidido_em: DataUtc | None = None
    total_notificacoes: int | None = None
    trilhas: list[TrilhaFinalistasResponse] = Field(default_factory=list)


class FinalistaEquipeResponse(BaseModel):
    equipe_id: UUID
    hackathon_id: UUID
    selecao_concluida: bool
    selecionada: bool
    finalista_id: UUID | None = None
    submissao_id: UUID | None = None
    titulo: str | None = None
    trilha_codigo: str | None = None
    trilha_titulo: str | None = None
    posicao: int | None = None
    apresentacao_em: DataUtc | None = None
    local_ou_link: str | None = None
    formato: FormatoApresentacaoFinalista | None = None
