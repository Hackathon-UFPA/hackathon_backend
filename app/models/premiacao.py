from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Column, ForeignKeyConstraint, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.const.enums import EstadoDecisaoPremiacao, TipoEventoPremiacao, pg_enum
from app.db.defaults import AGORA_UTC


class Premio(SQLModel, table=True):
    """Prêmio do catálogo de uma edição, vinculado a uma trilha (BE-S7-02)."""

    __tablename__ = "premios"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False, ondelete="CASCADE")
    trilha_codigo: str = Field(sa_type=Text, nullable=False)
    nome: str = Field(sa_type=Text, nullable=False)
    descricao: str | None = Field(default=None, sa_type=Text)
    valor: Decimal | None = Field(default=None, sa_type=Numeric(12, 2))
    criado_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    criado_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    atualizado_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )


class AtribuicaoPremio(SQLModel, table=True):
    """Prêmio concedido a um finalista da mesma trilha (BE-S7-02)."""

    __tablename__ = "atribuicoes_premio"
    __table_args__ = (
        ForeignKeyConstraint(
            ["premio_id", "trilha_codigo"],
            ["premios.id", "premios.trilha_codigo"],
            name="fk_atribuicao_premio_trilha",
        ),
        ForeignKeyConstraint(
            ["premio_id", "hackathon_id"],
            ["premios.id", "premios.hackathon_id"],
            name="fk_atribuicao_premio_edicao",
        ),
        ForeignKeyConstraint(
            ["finalista_id", "trilha_codigo"],
            ["finalistas.id", "finalistas.trilha_codigo"],
            name="fk_atribuicao_finalista_trilha",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False, ondelete="CASCADE")
    premio_id: UUID = Field(nullable=False, unique=True)
    finalista_id: UUID = Field(nullable=False, unique=True)
    trilha_codigo: str = Field(sa_type=Text, nullable=False)
    atribuido_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    atribuido_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )


class DecisaoPremiacao(SQLModel, table=True):
    """Decisão do Organizador que aprova a premiação da edição. Única e imutável."""

    __tablename__ = "decisoes_premiacao"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(
        foreign_key="hackathon.id", nullable=False, unique=True, ondelete="CASCADE"
    )
    estado: EstadoDecisaoPremiacao = Field(
        default=EstadoDecisaoPremiacao.APROVADA,
        sa_type=pg_enum(EstadoDecisaoPremiacao, "estado_decisao_premiacao"),
        nullable=False,
    )
    decidido_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    decidido_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    observacao: str | None = Field(default=None, sa_type=Text)
    hash_requisicao: str = Field(sa_type=Text, nullable=False)
    total_premios: int = Field(nullable=False)
    total_atribuicoes: int = Field(nullable=False)


class EventoPremiacao(SQLModel, table=True):
    """Histórico append-only das mudanças da premiação. Não referencia o prêmio por chave
    estrangeira, para sobreviver à remoção dele."""

    __tablename__ = "eventos_premiacao"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False, ondelete="CASCADE")
    tipo: TipoEventoPremiacao = Field(
        sa_type=pg_enum(TipoEventoPremiacao, "tipo_evento_premiacao"), nullable=False
    )
    premio_id: UUID | None = Field(default=None)
    usuario_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    ocorrido_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    dados: dict = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
