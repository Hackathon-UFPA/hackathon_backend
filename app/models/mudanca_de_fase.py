from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Text
from sqlmodel import Field, SQLModel

from app.const.enums import FaseDoEdital, StatusHackathon, TipoMudancaDeFase, pg_enum
from app.db.defaults import AGORA_UTC


class MudancaDeFase(SQLModel, table=True):
    """Uma mudança de fase da edição: transição de status, reabertura das inscrições ou
    prorrogação de prazo (RF59). Quem, quando (UTC do servidor), de onde para onde e por quê.

    O banco recusa alterar e apagar: é o histórico que a auditoria consulta."""

    __tablename__ = "mudancas_de_fase"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False)
    usuario_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    tipo: TipoMudancaDeFase = Field(
        sa_type=pg_enum(TipoMudancaDeFase, "tipo_mudanca_de_fase"), nullable=False
    )
    status_anterior: StatusHackathon = Field(
        sa_type=pg_enum(StatusHackathon, "status_hackathon"), nullable=False
    )
    status_novo: StatusHackathon = Field(
        sa_type=pg_enum(StatusHackathon, "status_hackathon"), nullable=False
    )
    fase: FaseDoEdital | None = Field(default=None, sa_type=pg_enum(FaseDoEdital, "fase_do_edital"))
    fim_anterior: datetime | None = Field(default=None)
    fim_novo: datetime | None = Field(default=None)
    justificativa: str | None = Field(default=None, sa_type=Text)
    criada_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
