from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.const.enums import TipoEventoPremiacao
from app.schemas.conteudo import DataUtc


class EstadoPremiacao(StrEnum):
    """Estado exposto pela API: sem decisão registrada, a premiação segue em elaboração."""

    EM_ELABORACAO = "EM_ELABORACAO"
    APROVADA = "APROVADA"


def _texto_limpo(valor: str | None) -> str | None:
    if valor is None:
        return None
    valor = valor.strip()
    return valor or None


class PremioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trilha_codigo: str = Field(min_length=1, max_length=100)
    nome: str = Field(min_length=1, max_length=160)
    descricao: str | None = Field(default=None, max_length=2000)
    valor: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)

    @field_validator("trilha_codigo", "nome")
    @classmethod
    def exigir_texto(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Informe um texto")
        return valor

    @field_validator("descricao")
    @classmethod
    def limpar_descricao(cls, valor: str | None) -> str | None:
        return _texto_limpo(valor)


class PremioUpdate(BaseModel):
    """A trilha não muda: um prêmio de outra trilha é outro prêmio."""

    model_config = ConfigDict(extra="forbid")

    nome: str | None = Field(default=None, min_length=1, max_length=160)
    descricao: str | None = Field(default=None, max_length=2000)
    valor: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)

    @field_validator("nome")
    @classmethod
    def exigir_nome(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            raise ValueError("Informe um nome")
        return valor

    @field_validator("descricao")
    @classmethod
    def limpar_descricao(cls, valor: str | None) -> str | None:
        return _texto_limpo(valor)

    @model_validator(mode="after")
    def exigir_alteracao(self):
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para alterar")
        if "nome" in self.model_fields_set and self.nome is None:
            raise ValueError("O nome não pode ficar vazio")
        return self


class AtribuicaoPremioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finalista_id: UUID


class AprovacaoPremiacaoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observacao: str | None = Field(default=None, max_length=2000)

    @field_validator("observacao")
    @classmethod
    def limpar_observacao(cls, valor: str | None) -> str | None:
        return _texto_limpo(valor)


class VencedorPremioResponse(BaseModel):
    atribuicao_id: UUID
    finalista_id: UUID
    equipe_id: UUID
    equipe_nome: str | None = None
    submissao_id: UUID
    titulo: str | None = None
    posicao: int
    atribuido_por: UUID
    atribuido_em: DataUtc


class PremioResponse(BaseModel):
    premio_id: UUID
    hackathon_id: UUID
    trilha_codigo: str
    nome: str
    descricao: str | None = None
    valor: Decimal | None = None
    criado_por: UUID
    criado_em: DataUtc
    atualizado_em: DataUtc
    vencedor: VencedorPremioResponse | None = None


class PremiacaoResponse(BaseModel):
    hackathon_id: UUID
    estado: EstadoPremiacao
    selecao_finalistas_concluida: bool
    decidido_por: UUID | None = None
    decidido_em: DataUtc | None = None
    observacao: str | None = None
    total_premios: int
    total_atribuicoes: int
    premios: list[PremioResponse] = Field(default_factory=list)


class EventoPremiacaoResponse(BaseModel):
    evento_id: UUID
    tipo: TipoEventoPremiacao
    premio_id: UUID | None = None
    usuario_id: UUID
    ocorrido_em: DataUtc
    dados: dict


class HistoricoPremiacaoResponse(BaseModel):
    hackathon_id: UUID
    eventos: list[EventoPremiacaoResponse] = Field(default_factory=list)
