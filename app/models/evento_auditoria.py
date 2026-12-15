from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Column, DateTime, Identity, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.const.enums import FluxoAuditoria, PapelUsuario, pg_enum
from app.db.defaults import AGORA_UTC


class EventoAuditoria(SQLModel, table=True):
    """Evento da trilha única dos fluxos críticos (BE-S7-10, RNF18).

    Só recebe INSERT: o banco recusa alteração, exclusão e TRUNCATE. Não tem chave estrangeira,
    para sobreviver à exclusão da edição, da equipe ou da conta. Grave sempre por
    `app.services.auditoria`, que confere os campos permitidos."""

    __tablename__ = "eventos_auditoria"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    sequencia: int | None = Field(
        default=None, sa_column=Column(BigInteger, Identity(always=True), nullable=False)
    )
    # Vazia no INSERT de um evento de edição: um gatilho copia a organização dela
    organizacao_id: UUID | None = Field(default=None)
    hackathon_id: UUID | None = Field(default=None)
    fluxo: FluxoAuditoria = Field(
        sa_type=pg_enum(FluxoAuditoria, "fluxo_auditoria"), nullable=False
    )
    acao: str = Field(sa_type=Text, nullable=False)
    ator_id: UUID | None = Field(default=None)
    ator_papel: PapelUsuario | None = Field(
        default=None, sa_type=pg_enum(PapelUsuario, "papel_usuario")
    )
    referencia_tipo: str = Field(sa_type=Text, nullable=False)
    referencia_id: UUID = Field(nullable=False)
    antes: dict | None = Field(default=None, sa_column=Column(JSONB(none_as_null=True)))
    depois: dict | None = Field(default=None, sa_column=Column(JSONB(none_as_null=True)))
    # UTC sem fuso, como no banco: com o tipo padrão, o filtro por período exigiria fuso
    ocorrido_em: datetime | None = Field(
        default=None,
        sa_type=DateTime(),
        nullable=False,
        sa_column_kwargs={"server_default": AGORA_UTC},
    )
