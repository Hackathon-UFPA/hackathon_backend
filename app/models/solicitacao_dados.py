from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.const.enums import pg_enum
from app.db.defaults import AGORA_UTC


class TipoSolicitacaoDados(StrEnum):
    ACESSO = "ACESSO"
    EXCLUSAO = "EXCLUSAO"


class SituacaoSolicitacaoDados(StrEnum):
    ABERTA = "ABERTA"
    RESPONDIDA = "RESPONDIDA"


class EventoSolicitacaoDadosTipo(StrEnum):
    CRIADA = "CRIADA"
    RESPONDIDA = "RESPONDIDA"


class SolicitacaoDadosPessoais(SQLModel, table=True):
    __tablename__ = "solicitacoes_dados_pessoais"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    protocolo: str = Field(sa_type=Text, nullable=False, unique=True)
    usuario_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False)
    tipo: TipoSolicitacaoDados = Field(
        sa_type=pg_enum(TipoSolicitacaoDados, "tipo_solicitacao_dados"), nullable=False
    )
    situacao: SituacaoSolicitacaoDados = Field(
        default=SituacaoSolicitacaoDados.ABERTA,
        sa_type=pg_enum(SituacaoSolicitacaoDados, "situacao_solicitacao_dados"),
        nullable=False,
    )
    criada_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    respondida_em: datetime | None = Field(default=None)
    respondida_por: UUID | None = Field(default=None, foreign_key="usuarios.id")
    resposta: str | None = Field(default=None, sa_type=Text)


class EventoSolicitacaoDados(SQLModel, table=True):
    __tablename__ = "eventos_solicitacao_dados"
    __table_args__ = (
        UniqueConstraint("solicitacao_id", "tipo", name="uq_evento_solicitacao_tipo"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    solicitacao_id: UUID = Field(foreign_key="solicitacoes_dados_pessoais.id", nullable=False)
    tipo: EventoSolicitacaoDadosTipo = Field(
        sa_type=pg_enum(EventoSolicitacaoDadosTipo, "evento_solicitacao_dados"),
        nullable=False,
    )
    ator_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    ocorrido_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    mensagem: str = Field(sa_type=Text, nullable=False)
