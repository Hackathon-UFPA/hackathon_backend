from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column, ForeignKeyConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.db.defaults import AGORA_UTC


class PublicacaoResultado(SQLModel, table=True):
    """Retrato público dos vencedores e finalistas de uma edição (BE-S7-03). Único e imutável."""

    __tablename__ = "publicacoes_resultado"
    __table_args__ = (
        ForeignKeyConstraint(
            ["homologacao_id", "hackathon_id"],
            ["homologacoes_resultado_final.id", "homologacoes_resultado_final.hackathon_id"],
            name="fk_publicacao_homologacao",
        ),
        ForeignKeyConstraint(
            ["selecao_id", "hackathon_id"],
            ["selecoes_finalistas.id", "selecoes_finalistas.hackathon_id"],
            name="fk_publicacao_selecao",
        ),
        ForeignKeyConstraint(
            ["decisao_premiacao_id", "hackathon_id"],
            ["decisoes_premiacao.id", "decisoes_premiacao.hackathon_id"],
            name="fk_publicacao_premiacao",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(
        foreign_key="hackathon.id", nullable=False, unique=True, ondelete="CASCADE"
    )
    homologacao_id: UUID = Field(nullable=False)
    selecao_id: UUID = Field(nullable=False)
    decisao_premiacao_id: UUID = Field(nullable=False)
    publicado_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    publicado_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    posicoes_divulgadas: bool = Field(nullable=False)
    total_vencedores: int = Field(nullable=False)
    total_finalistas: int = Field(nullable=False)
    conteudo: dict = Field(sa_column=Column(JSONB, nullable=False))
