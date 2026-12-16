from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, Column, DateTime, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.const.enums import EstadoComunicado, pg_enum


def _data(**extra):
    return {"sa_type": DateTime(timezone=True), **extra}


class Comunicado(SQLModel, table=True):
    """Comunicado do Organizador a um público da edição (BE-S7-07, RF62). Publicado ou
    cancelado, não muda nem é apagado (o banco recusa): a correção é um novo comunicado."""

    __tablename__ = "comunicados"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False)
    criado_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    titulo: str = Field(sa_type=Text, nullable=False)
    corpo: str = Field(sa_type=Text, nullable=False)
    segmento: dict = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    canais: list[str] = Field(
        default_factory=lambda: ["PLATAFORMA"], sa_column=Column(ARRAY(Text), nullable=False)
    )
    estado: EstadoComunicado = Field(
        default=EstadoComunicado.RASCUNHO,
        sa_type=pg_enum(EstadoComunicado, "estado_comunicado"),
        nullable=False,
    )
    agendado_para: datetime | None = Field(default=None, **_data())
    agendado_por: UUID | None = Field(default=None, foreign_key="usuarios.id")
    publicado_em: datetime | None = Field(default=None, **_data())
    publicado_por: UUID | None = Field(default=None, foreign_key="usuarios.id")
    cancelado_em: datetime | None = Field(default=None, **_data())
    cancelado_por: UUID | None = Field(default=None, foreign_key="usuarios.id")
    destinatarios_fixados_em: datetime | None = Field(default=None, **_data())
    total_destinatarios: int | None = Field(default=None)
    corrige_comunicado_id: UUID | None = Field(default=None, foreign_key="comunicados.id")
    criado_em: datetime | None = Field(
        default=None, nullable=False, **_data(sa_column_kwargs={"server_default": func.now()})
    )
    atualizado_em: datetime | None = Field(
        default=None, nullable=False, **_data(sa_column_kwargs={"server_default": func.now()})
    )


class ComunicadoDestinatario(SQLModel, table=True):
    """Destinatário fixado na primeira tentativa de publicar. Só INSERT."""

    __tablename__ = "comunicado_destinatarios"

    comunicado_id: UUID = Field(foreign_key="comunicados.id", primary_key=True)
    usuario_id: UUID = Field(foreign_key="usuarios.id", primary_key=True)
    criado_em: datetime | None = Field(
        default=None, nullable=False, **_data(sa_column_kwargs={"server_default": func.now()})
    )
