from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.const.enums import (
    FuncaoMembro,
    StatusComprovante,
    TipoIntegrante,
    TipoTermo,
)
from app.models.solicitacao_dados import (
    EventoSolicitacaoDadosTipo,
    SituacaoSolicitacaoDados,
    TipoSolicitacaoDados,
)
from app.schemas.usuario import UsuarioResponse


class VinculoEquipeResponse(BaseModel):
    equipe_id: UUID
    hackathon_id: UUID
    equipe_nome: str | None
    funcao: FuncaoMembro | None
    tipo_integrante: TipoIntegrante
    entrou_em: datetime | None


class DeclaracaoPessoalResponse(BaseModel):
    id: UUID
    hackathon_id: UUID
    tipo: TipoIntegrante
    instituicao: str | None
    curso: str | None
    periodo: int | None
    organizacao: str | None
    cargo: str | None
    declarada_em: datetime | None


class ComprovantePessoalResponse(BaseModel):
    id: UUID
    hackathon_id: UUID
    arquivo_url: str
    tipo_vinculo: TipoIntegrante
    status: StatusComprovante
    motivo_recusa: str | None
    enviado_em: datetime | None
    validado_em: datetime | None


class AceitePessoalResponse(BaseModel):
    id: UUID
    termo_id: UUID
    hackathon_id: UUID
    tipo: TipoTermo
    versao: str
    titulo: str
    aceito_em: datetime


class DadosPessoaisResponse(BaseModel):
    perfil: UsuarioResponse
    equipes: list[VinculoEquipeResponse]
    declaracoes: list[DeclaracaoPessoalResponse]
    comprovantes: list[ComprovantePessoalResponse]
    aceites: list[AceitePessoalResponse]


class SolicitacaoDadosCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hackathon_id: UUID
    tipo: TipoSolicitacaoDados


class RespostaSolicitacaoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resposta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        max_length=5000
    )


class EventoSolicitacaoResponse(BaseModel):
    tipo: EventoSolicitacaoDadosTipo
    ocorrido_em: datetime
    mensagem: str


class SolicitacaoDadosResponse(BaseModel):
    id: UUID
    protocolo: str
    hackathon_id: UUID
    tipo: TipoSolicitacaoDados
    situacao: SituacaoSolicitacaoDados
    criada_em: datetime
    respondida_em: datetime | None
    resposta: str | None
    historico: list[EventoSolicitacaoResponse]


class SolicitacaoDadosAdminResponse(SolicitacaoDadosResponse):
    usuario_id: UUID
    respondida_por: UUID | None
