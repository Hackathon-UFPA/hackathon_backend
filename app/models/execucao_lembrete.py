from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Text, func
from sqlmodel import Field, SQLModel


class ExecucaoLembrete(SQLModel, table=True):
    """Rodada do agendador de lembretes numa edição (BE-S7-06). Só rodadas com avisos a enviar
    ou com falhas são gravadas. Não guarda destinatários nem texto de aviso."""

    __tablename__ = "execucoes_lembrete"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False)
    origem: str = Field(sa_type=Text, nullable=False)
    referencia_agora: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    iniciada_em: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=False,
        sa_column_kwargs={"server_default": func.now()},
    )
    concluida_em: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=False,
        sa_column_kwargs={"server_default": func.now()},
    )
    candidatos: int = Field(default=0, nullable=False)
    enviados: int = Field(default=0, nullable=False)
    falhas: int = Field(default=0, nullable=False)
    erro: str | None = Field(default=None, sa_type=Text)
