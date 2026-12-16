from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.const.enums import ConjuntoExportacao, pg_enum
from app.db.defaults import AGORA_UTC


class ExportacaoCsv(SQLModel, table=True):
    """Registro de uma exportação em CSV (RF63, RNF18). Não guarda os dados exportados.

    Depois de criada só pode ser fechada uma vez (`concluida_em` e `total_linhas`); o banco
    recusa qualquer outra alteração e a remoção."""

    __tablename__ = "exportacoes_csv"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False)
    usuario_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    conjunto: ConjuntoExportacao = Field(
        sa_type=pg_enum(ConjuntoExportacao, "conjunto_exportacao"), nullable=False
    )
    filtros: dict = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    iniciada_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    concluida_em: datetime | None = Field(default=None)
    total_linhas: int | None = Field(default=None)
