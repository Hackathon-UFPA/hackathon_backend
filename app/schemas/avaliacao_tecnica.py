from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.const.enums import ClassificacaoProjetoFinal, StatusAvaliacao
from app.schemas.avaliacao import NotaCriterio


class AvaliacaoTecnicaRascunho(BaseModel):
    """Conteúdo completo da avaliação: substitui o que estava salvo (não é um PATCH)."""

    model_config = ConfigDict(extra="forbid")

    notas: list[NotaCriterio] = Field(default_factory=list)
    parecer: str | None = Field(
        default=None, max_length=10000, examples=["Arquitetura sólida e testes automatizados."]
    )
    classificacao: ClassificacaoProjetoFinal | None = Field(
        default=None, examples=[ClassificacaoProjetoFinal.PRODUTOS_STARTUPS]
    )

    @model_validator(mode="after")
    def criterios_distintos(self):
        ids = [n.criterio_id for n in self.notas]
        if len(ids) != len(set(ids)):
            raise ValueError("Não repita critérios na avaliação.")
        return self


class AvaliacaoTecnicaResponse(BaseModel):
    versao_id: UUID
    id: UUID
    submissao_id: UUID
    avaliador_id: UUID
    rubrica_id: UUID
    status: StatusAvaliacao
    nota_final: Decimal | None = Field(
        description="Média ponderada de 0 a 10, calculada no envio; nula no rascunho."
    )
    notas: list[NotaCriterio]
    parecer: str | None
    classificacao: ClassificacaoProjetoFinal | None
    atualizado_em: datetime
    enviada_em: datetime | None
