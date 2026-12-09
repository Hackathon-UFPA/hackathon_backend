from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Column, ForeignKeyConstraint, Numeric, SmallInteger, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.const.enums import SituacaoResultadoFinal, pg_enum
from app.db.defaults import AGORA_UTC


class HomologacaoResultadoFinal(SQLModel, table=True):
    """Homologação do resultado técnico definitivo (BE-S6-12). Uma por hackathon, imutável."""

    __tablename__ = "homologacoes_resultado_final"
    __table_args__ = (
        UniqueConstraint(
            "id", "hackathon_id", name="uq_homologacoes_resultado_final_id_hackathon"
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    hackathon_id: UUID = Field(foreign_key="hackathon.id", nullable=False, unique=True)
    homologacao_cientifica_id: UUID = Field(
        foreign_key="homologacoes_resultado.id", nullable=False, unique=True
    )
    homologado_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    homologado_em: datetime | None = Field(
        default=None, nullable=False, sa_column_kwargs={"server_default": AGORA_UTC}
    )
    peso_comite_cientifico: Decimal = Field(sa_type=Numeric(5, 2), nullable=False)
    peso_comite_tecnico: Decimal = Field(sa_type=Numeric(5, 2), nullable=False)
    divulgar_posicoes: bool = Field(nullable=False)
    total_projetos: int = Field(nullable=False)
    total_classificados: int = Field(nullable=False)
    total_nao_aprovados: int = Field(nullable=False)
    total_notificacoes: int = Field(nullable=False)


class ResultadoProjetoFinal(SQLModel, table=True):
    """Retrato do resultado final de um projeto no momento da homologação (BE-S6-12)."""

    __tablename__ = "resultados_projeto_final"
    __table_args__ = (
        UniqueConstraint(
            "id",
            "homologacao_id",
            "trilha_codigo",
            "posicao",
            name="uq_resultados_projeto_final_origem_finalista",
        ),
        UniqueConstraint(
            "homologacao_id",
            "trilha_codigo",
            "posicao",
            name="uq_resultados_projeto_final_posicao",
        ),
        ForeignKeyConstraint(
            ["submissao_id", "equipe_id", "hackathon_id"],
            ["submissoes.id", "submissoes.equipe_id", "submissoes.hackathon_id"],
            name="fk_resultados_projeto_final_submissao_equipe_edicao",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    homologacao_id: UUID = Field(
        foreign_key="homologacoes_resultado_final.id", nullable=False, ondelete="CASCADE"
    )
    hackathon_id: UUID = Field(nullable=False)
    submissao_id: UUID = Field(
        foreign_key="resultados_proposta.submissao_id", nullable=False, unique=True
    )
    equipe_id: UUID = Field(nullable=False)
    equipe_nome: str | None = Field(default=None, sa_type=Text)
    titulo: str | None = Field(default=None, sa_type=Text)
    tema_titulo: str | None = Field(default=None, sa_type=Text)
    situacao: SituacaoResultadoFinal = Field(
        sa_type=pg_enum(SituacaoResultadoFinal, "situacao_resultado_final"), nullable=False
    )
    trilha_codigo: str | None = Field(default=None, sa_type=Text)
    trilha_titulo: str | None = Field(default=None, sa_type=Text)
    posicao: int | None = Field(default=None)
    nota_cientifica: Decimal = Field(sa_type=Numeric(5, 2), nullable=False)
    nota_tecnica: Decimal = Field(sa_type=Numeric(5, 2), nullable=False)
    nota_final: Decimal = Field(sa_type=Numeric(5, 2), nullable=False)
    avaliacoes_tecnicas: int = Field(sa_type=SmallInteger, nullable=False)
    # Pareceres anônimos do Comitê Técnico: [{"parecer": ..., "classificacao": ...}]
    pareceres: list[dict] = Field(default_factory=list, sa_column=Column(JSONB, nullable=False))
