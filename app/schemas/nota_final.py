from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.const.nota_final import CodigoPendenciaNotaFinal


class PesosNotaFinalUpdate(BaseModel):
    """Pesos por comitê em porcentagem. Precisam somar exatamente 100 (Q23)."""

    model_config = ConfigDict(extra="forbid")

    peso_comite_cientifico: Decimal = Field(
        ge=0, le=100, max_digits=5, decimal_places=2, examples=["40"]
    )
    peso_comite_tecnico: Decimal = Field(
        ge=0, le=100, max_digits=5, decimal_places=2, examples=["60"]
    )

    @model_validator(mode="after")
    def _somar_cem(self) -> Self:
        if self.peso_comite_cientifico + self.peso_comite_tecnico != Decimal(100):
            raise ValueError("Os pesos dos comitês precisam somar exatamente 100.")
        return self


class VisibilidadeNotaFinalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visivel_para_equipes: bool


class PesosNotaFinalResponse(BaseModel):
    hackathon_id: UUID
    peso_comite_cientifico: Decimal | None = None
    peso_comite_tecnico: Decimal | None = None
    travados: bool = Field(
        description="Verdadeiro depois da abertura da avaliação: os pesos não mudam mais"
    )


class VisibilidadeNotaFinalResponse(BaseModel):
    hackathon_id: UUID
    visivel_para_equipes: bool


class PendenciaNotaFinalResponse(BaseModel):
    codigo: CodigoPendenciaNotaFinal
    mensagem: str
    submissao_id: UUID | None = None


class ComposicaoNotaFinalResponse(BaseModel):
    """Como a nota final foi formada, fase por fase. Nunca identifica avaliador nem traz a nota
    individual de cada um: só as médias de cada comitê."""

    nota_cientifica: Decimal = Field(description="Média oficial do Comitê Científico (RF31)")
    peso_cientifico: Decimal
    nota_tecnica: Decimal | None = Field(
        default=None, description="Média do Comitê Técnico; null enquanto houver avaliação pendente"
    )
    peso_tecnico: Decimal
    avaliacoes_tecnicas: int = Field(description="Avaliações técnicas válidas concluídas")
    nota_final: Decimal | None = Field(
        default=None,
        description=(
            "(nota científica x peso científico + nota técnica x peso técnico) / 100, duas casas "
            "(HALF_UP) só no fim. Fica nula enquanto a avaliação ou classificação técnica "
            "estiver pendente."
        ),
    )


class ProjetoRankingResponse(BaseModel):
    submissao_id: UUID
    equipe_id: UUID
    equipe_nome: str | None = None
    titulo: str | None = None
    tema_id: UUID | None = None
    tema_titulo: str | None = None
    posicao: int | None = Field(
        default=None, description="Posição na trilha após a consolidação da edição"
    )
    composicao: ComposicaoNotaFinalResponse


class TrilhaRankingResponse(BaseModel):
    codigo: str
    titulo: str
    projetos: list[ProjetoRankingResponse]


class RankingResponse(BaseModel):
    hackathon_id: UUID
    peso_comite_cientifico: Decimal | None = None
    peso_comite_tecnico: Decimal | None = None
    homologado: bool = Field(description="O resultado científico (RF31) já foi homologado")
    pode_liberar_para_equipes: bool = Field(description="Verdadeiro sem nenhuma pendência")
    visivel_para_equipes: bool
    pendencias: list[PendenciaNotaFinalResponse]
    trilhas: list[TrilhaRankingResponse]
    projetos_pendentes: list[ProjetoRankingResponse]
    projetos_nao_aprovados: list[ProjetoRankingResponse]


class NotaFinalEquipeResponse(BaseModel):
    """A equipe vê só a composição da própria nota, e só depois da liberação (RN26)."""

    equipe_id: UUID
    hackathon_id: UUID
    visivel: bool
    submissao_id: UUID | None = None
    titulo: str | None = None
    composicao: ComposicaoNotaFinalResponse | None = None
