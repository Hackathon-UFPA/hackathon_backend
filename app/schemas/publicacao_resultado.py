from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.const.enums import FormatoApresentacaoFinalista
from app.const.publicacao_resultado import CodigoPendenciaPublicacao
from app.schemas.conteudo import DataUtc, FaseCronogramaResponse

DESCRICAO_POSICAO = "Só quando o Organizador autorizou divulgar posições na homologação"


class PremioPublicoResponse(BaseModel):
    nome: str
    descricao: str | None = None
    valor: Decimal | None = None


class ProjetoPublicadoResponse(BaseModel):
    """Projeto como o público o vê: equipe, título e tema. Sem integrantes, notas nem
    pareceres."""

    submissao_id: UUID
    equipe: str | None = None
    titulo: str | None = None
    tema: str | None = None
    posicao: int | None = Field(default=None, description=DESCRICAO_POSICAO)


class VencedorPublicoResponse(ProjetoPublicadoResponse):
    premio: PremioPublicoResponse


class FinalistaPublicoResponse(ProjetoPublicadoResponse):
    apresentacao_em: DataUtc
    formato: FormatoApresentacaoFinalista
    local: str | None = Field(
        default=None,
        description=(
            "Local da apresentação presencial. Nulo em ONLINE e HIBRIDO: o link da sala não é "
            "divulgado ao público"
        ),
    )


class TrilhaPublicadaResponse(BaseModel):
    codigo: str
    titulo: str
    vencedores: list[VencedorPublicoResponse] = Field(
        description="Prêmios atribuídos, na ordem do catálogo da trilha"
    )
    finalistas: list[FinalistaPublicoResponse] = Field(
        description="Pela posição se divulgada; senão, em ordem alfabética da equipe"
    )


class ConteudoPublicacaoResponse(BaseModel):
    """O retrato gravado na publicação. A prévia do Organizador tem o mesmo formato."""

    posicoes_divulgadas: bool
    trilhas: list[TrilhaPublicadaResponse]


class PendenciaPublicacaoResponse(BaseModel):
    codigo: CodigoPendenciaPublicacao
    mensagem: str


class PublicacaoAdminResponse(BaseModel):
    hackathon_id: UUID
    publicado: bool
    publicado_em: DataUtc | None = None
    publicado_por: UUID | None = None
    pode_publicar: bool = Field(description="Verdadeiro sem nenhuma pendência")
    pendencias: list[PendenciaPublicacaoResponse]
    total_vencedores: int = 0
    total_finalistas: int = 0
    conteudo: ConteudoPublicacaoResponse | None = Field(
        default=None,
        description=(
            "Depois da publicação, o retrato oficial. Antes, a prévia do que será publicado, "
            "só quando não há pendência"
        ),
    )


class ResultadosPublicosResponse(BaseModel):
    hackathon_id: UUID
    hackathon_nome: str
    publicado: bool
    publicado_em: DataUtc | None = None
    posicoes_divulgadas: bool = False
    trilhas: list[TrilhaPublicadaResponse] = Field(
        description="Vazia antes da publicação: nada dos vencedores é exposto"
    )
    cronograma: list[FaseCronogramaResponse] = Field(
        description="Linha do tempo pública da edição (a mesma de /cronograma), sempre atual"
    )
