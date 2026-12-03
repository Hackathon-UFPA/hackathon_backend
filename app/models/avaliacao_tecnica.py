from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import ForeignKeyConstraint, Numeric, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.const.enums import ClassificacaoProjetoFinal, StatusAvaliacao, pg_enum
from app.db.defaults import AGORA_UTC


class AvaliacaoTecnica(SQLModel, table=True):
    """Avaliação de um projeto final pelo Comitê Técnico (BE-S6-10).

    Separada da avaliação científica (`avaliacoes`). Depois de ENVIADA não muda mais: o banco
    bloqueia por trigger alterações na avaliação e nas notas dela (RN12)."""

    __tablename__ = "avaliacoes_tecnicas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["submissao_id", "versao_id"],
            ["submissoes_finais.submissao_id", "submissoes_finais.versao_avaliacao_id"],
            name="fk_avaliacao_tecnica_versao_fixada",
        ),
        ForeignKeyConstraint(
            ["submissao_id", "equipe_id", "hackathon_id"],
            ["submissoes.id", "submissoes.equipe_id", "submissoes.hackathon_id"],
            name="fk_avaliacoes_tecnicas_submissao_equipe_edicao",
        ),
        UniqueConstraint("designacao_id", name="uq_avaliacoes_tecnicas_designacao"),
        ForeignKeyConstraint(
            ["designacao_id", "submissao_id", "equipe_id", "hackathon_id", "avaliador_id"],
            [
                "designacoes_projeto_final.id",
                "designacoes_projeto_final.submissao_id",
                "designacoes_projeto_final.equipe_id",
                "designacoes_projeto_final.hackathon_id",
                "designacoes_projeto_final.avaliador_id",
            ],
            name="fk_avaliacoes_tecnicas_designacao",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    designacao_id: UUID = Field(nullable=False)
    submissao_id: UUID = Field(nullable=False)
    versao_id: UUID = Field(nullable=False)
    equipe_id: UUID = Field(nullable=False)
    hackathon_id: UUID = Field(nullable=False)
    avaliador_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    rubrica_id: UUID = Field(foreign_key="rubricas.id", nullable=False)
    status: StatusAvaliacao = Field(
        default=StatusAvaliacao.RASCUNHO,
        sa_type=pg_enum(StatusAvaliacao, "status_avaliacao"),
        nullable=False,
    )
    nota_final: Decimal | None = Field(default=None, sa_type=Numeric(5, 2))
    parecer: str | None = Field(default=None, sa_type=Text)
    classificacao: ClassificacaoProjetoFinal | None = Field(
        default=None, sa_type=pg_enum(ClassificacaoProjetoFinal, "classificacao_projeto_final")
    )
    criado_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    atualizado_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    enviada_em: datetime | None = Field(default=None)


class NotaCriterioAvaliacaoTecnica(SQLModel, table=True):
    __tablename__ = "notas_criterio_avaliacao_tecnica"
    __table_args__ = (
        UniqueConstraint("avaliacao_id", "criterio_id", name="uq_notas_avaliacao_tecnica_criterio"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    avaliacao_id: UUID = Field(
        foreign_key="avaliacoes_tecnicas.id", nullable=False, ondelete="CASCADE"
    )
    criterio_id: UUID = Field(foreign_key="criterios_rubrica.id", nullable=False)
    nota: Decimal = Field(sa_type=Numeric, nullable=False)
