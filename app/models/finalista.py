from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import ForeignKeyConstraint, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.const.enums import pg_enum
from app.db.defaults import AGORA_UTC


class EstadoSelecaoFinalistas(StrEnum):
    CONCLUIDA = "CONCLUIDA"


class EstadoFinalista(StrEnum):
    SELECIONADO = "SELECIONADO"


class FormatoApresentacaoFinalista(StrEnum):
    PRESENCIAL = "PRESENCIAL"
    ONLINE = "ONLINE"
    HIBRIDO = "HIBRIDO"


class SelecaoFinalistas(SQLModel, table=True):
    __tablename__ = "selecoes_finalistas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["homologacao_id", "hackathon_id"],
            ["homologacoes_resultado_final.id", "homologacoes_resultado_final.hackathon_id"],
            name="fk_selecao_finalistas_homologacao_edicao",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(nullable=False, unique=True)
    homologacao_id: UUID = Field(nullable=False, unique=True)
    estado: EstadoSelecaoFinalistas = Field(
        default=EstadoSelecaoFinalistas.CONCLUIDA,
        sa_type=pg_enum(EstadoSelecaoFinalistas, "estado_selecao_finalistas"),
        nullable=False,
    )
    decidido_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    decidido_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    hash_requisicao: str = Field(sa_type=Text, nullable=False)
    total_notificacoes: int = Field(nullable=False)


class TrilhaSelecaoFinalistas(SQLModel, table=True):
    __tablename__ = "trilhas_selecao_finalistas"

    selecao_id: UUID = Field(foreign_key="selecoes_finalistas.id", primary_key=True)
    codigo: str = Field(sa_type=Text, primary_key=True)
    titulo: str = Field(sa_type=Text, nullable=False)
    quantidade: int = Field(nullable=False)


class Finalista(SQLModel, table=True):
    __tablename__ = "finalistas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["selecao_id", "trilha_codigo"],
            ["trilhas_selecao_finalistas.selecao_id", "trilhas_selecao_finalistas.codigo"],
            name="fk_finalista_trilha",
        ),
        ForeignKeyConstraint(
            ["resultado_final_id", "homologacao_id", "trilha_codigo", "posicao"],
            [
                "resultados_projeto_final.id",
                "resultados_projeto_final.homologacao_id",
                "resultados_projeto_final.trilha_codigo",
                "resultados_projeto_final.posicao",
            ],
            name="fk_finalista_resultado_oficial",
        ),
        UniqueConstraint("selecao_id", "trilha_codigo", "posicao", name="uq_finalista_posicao"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    selecao_id: UUID = Field(nullable=False)
    homologacao_id: UUID = Field(nullable=False)
    resultado_final_id: UUID = Field(nullable=False, unique=True)
    trilha_codigo: str = Field(sa_type=Text, nullable=False)
    posicao: int = Field(nullable=False)
    estado: EstadoFinalista = Field(
        default=EstadoFinalista.SELECIONADO,
        sa_type=pg_enum(EstadoFinalista, "estado_finalista"),
        nullable=False,
    )
    apresentacao_em: datetime = Field(nullable=False)
    local_ou_link: str = Field(sa_type=Text, nullable=False)
    formato: FormatoApresentacaoFinalista = Field(
        sa_type=pg_enum(FormatoApresentacaoFinalista, "formato_apresentacao_finalista"),
        nullable=False,
    )
