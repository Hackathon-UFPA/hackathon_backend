from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.const.enums import ClassificacaoProjetoFinal, SituacaoResultadoFinal
from app.const.resultado_final import CodigoPendenciaResultadoFinal
from app.schemas.nota_final import ComposicaoNotaFinalResponse


class HomologacaoResultadoFinalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    divulgar_posicoes: bool = Field(
        default=False,
        description=(
            "Se a posição de cada projeto na trilha aparece no painel da equipe e na lista "
            "pública. Sem isso, divulga-se só a trilha e a situação (RN26)."
        ),
    )


class PendenciaResultadoFinalResponse(BaseModel):
    codigo: CodigoPendenciaResultadoFinal
    mensagem: str
    submissao_id: UUID | None = None


class ResultadoProjetoFinalResponse(BaseModel):
    """Visão do Organizador: médias de cada comitê, nunca nota ou identidade de avaliador."""

    submissao_id: UUID
    equipe_id: UUID
    equipe_nome: str | None = None
    titulo: str | None = None
    tema_titulo: str | None = None
    situacao: SituacaoResultadoFinal | None = Field(
        default=None, description="Nula enquanto a avaliação ou classificação técnica está pendente"
    )
    trilha_codigo: str | None = None
    trilha_titulo: str | None = None
    posicao: int | None = Field(default=None, description="Posição na trilha (só CLASSIFICADO)")
    composicao: ComposicaoNotaFinalResponse


class ResultadoFinalResponse(BaseModel):
    hackathon_id: UUID
    homologado: bool
    homologado_em: datetime | None = None
    homologado_por: UUID | None = None
    homologado_por_nome: str | None = None
    divulgar_posicoes: bool | None = Field(
        default=None, description="Decisão gravada na homologação; nula antes dela"
    )
    pode_homologar: bool = Field(description="Verdadeiro sem nenhuma pendência")
    pendencias: list[PendenciaResultadoFinalResponse]
    peso_comite_cientifico: Decimal | None = None
    peso_comite_tecnico: Decimal | None = None
    total_projetos: int
    total_classificados: int
    total_nao_aprovados: int
    total_notificacoes: int | None = Field(
        default=None, description="Avisos criados na central pela homologação"
    )
    projetos: list[ResultadoProjetoFinalResponse] = Field(
        description="Por trilha e posição; depois os não aprovados e os pendentes"
    )


class ParecerTecnicoResponse(BaseModel):
    """Parecer de um avaliador do Comitê Técnico, sem identificá-lo e sem a nota individual."""

    parecer: str
    classificacao: ClassificacaoProjetoFinal


class ResultadoFinalEquipeResponse(BaseModel):
    """Painel privado da equipe (RN26): só o próprio resultado, depois da homologação."""

    equipe_id: UUID
    hackathon_id: UUID
    divulgado: bool
    divulgado_em: datetime | None = None
    submissao_id: UUID | None = None
    titulo: str | None = None
    situacao: SituacaoResultadoFinal | None = None
    trilha_codigo: str | None = None
    trilha_titulo: str | None = None
    posicao: int | None = Field(
        default=None, description="Só quando o Organizador autorizou divulgar posições"
    )
    composicao: ComposicaoNotaFinalResponse | None = None
    pareceres: list[ParecerTecnicoResponse] = Field(default_factory=list)


class ProjetoClassificadoPublicoResponse(BaseModel):
    """Público: sem notas, sem pareceres e sem dados de avaliação."""

    submissao_id: UUID
    equipe: str | None = None
    titulo: str | None = None
    tema: str | None = None
    posicao: int | None = Field(
        default=None, description="Só quando o Organizador autorizou divulgar posições"
    )


class TrilhaPublicaResponse(BaseModel):
    codigo: str
    titulo: str
    projetos: list[ProjetoClassificadoPublicoResponse]


class ResultadoFinalPublicoResponse(BaseModel):
    hackathon_id: UUID
    hackathon_nome: str | None = None
    divulgado: bool
    divulgado_em: datetime | None = None
    posicoes_divulgadas: bool = False
    trilhas: list[TrilhaPublicaResponse]
