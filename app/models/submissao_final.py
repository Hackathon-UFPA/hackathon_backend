from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    UniqueConstraint,
)
from sqlmodel import Field, SQLModel

from app.const.enums import TipoMarcoMentoria, pg_enum


class SubmissaoFinal(SQLModel, table=True):
    """Identidade estável da entrega final e versão fixada para avaliação técnica."""

    __tablename__ = "submissoes_finais"
    __table_args__ = (
        ForeignKeyConstraint(
            ["entrega_id", "marco_id", "equipe_id", "hackathon_id"],
            [
                "entregas_mentoria.id",
                "entregas_mentoria.marco_id",
                "entregas_mentoria.equipe_id",
                "entregas_mentoria.hackathon_id",
            ],
            name="fk_submissoes_finais_entrega",
        ),
        ForeignKeyConstraint(
            ["marco_id", "hackathon_id", "tipo_marco"],
            ["marcos_mentoria.id", "marcos_mentoria.hackathon_id", "marcos_mentoria.tipo"],
            name="fk_submissoes_finais_marco_final",
        ),
        ForeignKeyConstraint(
            ["submissao_id", "equipe_id", "hackathon_id"],
            ["submissoes.id", "submissoes.equipe_id", "submissoes.hackathon_id"],
            name="fk_submissoes_finais_proposta",
        ),
        UniqueConstraint("submissao_id", name="uq_submissoes_finais_proposta"),
        UniqueConstraint("entrega_id", "submissao_id"),
        UniqueConstraint("submissao_id", "versao_avaliacao_id"),
        ForeignKeyConstraint(
            ["versao_avaliacao_id", "submissao_id"],
            ["versoes_submissao_final.id", "versoes_submissao_final.submissao_id"],
            name="fk_submissao_final_versao_fixada",
            use_alter=True,
        ),
        CheckConstraint("tipo_marco = 'FINAL'", name="ck_submissoes_finais_marco_final"),
    )

    entrega_id: UUID = Field(primary_key=True)
    marco_id: UUID = Field(nullable=False)
    equipe_id: UUID = Field(nullable=False, index=True)
    hackathon_id: UUID = Field(nullable=False)
    submissao_id: UUID = Field(nullable=False)
    versao_avaliacao_id: UUID | None = Field(default=None)
    tipo_marco: TipoMarcoMentoria = Field(
        default=TipoMarcoMentoria.FINAL,
        sa_type=pg_enum(TipoMarcoMentoria, "tipo_marco_mentoria"),
        nullable=False,
    )


class VersaoSubmissaoFinal(SQLModel, table=True):
    __tablename__ = "versoes_submissao_final"
    __table_args__ = (
        ForeignKeyConstraint(
            ["entrega_id", "submissao_id"],
            ["submissoes_finais.entrega_id", "submissoes_finais.submissao_id"],
            name="fk_versao_final_identidade",
        ),
        UniqueConstraint("entrega_id", "numero"),
        UniqueConstraint("enviado_por", "chave_idempotencia"),
        UniqueConstraint("id", "submissao_id"),
        CheckConstraint("numero > 0"),
        CheckConstraint("enviado_em <= data_limite_no_envio"),
        CheckConstraint("relatorio_tamanho_bytes BETWEEN 1 AND 10485760"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    entrega_id: UUID = Field(foreign_key="submissoes_finais.entrega_id", nullable=False)
    submissao_id: UUID = Field(foreign_key="submissoes_finais.submissao_id", nullable=False)
    numero: int = Field(nullable=False)
    enviado_por: UUID = Field(foreign_key="usuarios.id", nullable=False)
    enviado_em: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    data_limite_no_envio: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    protocolo: UUID = Field(default_factory=uuid4, unique=True, nullable=False)
    chave_idempotencia: str | None = Field(default=None, max_length=128)
    conteudo_hash: str = Field(max_length=64, nullable=False)
    repositorio_url: str = Field(max_length=2048, nullable=False)
    repositorio_validado_em: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    relatorio_pdf: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    relatorio_tamanho_bytes: int | None = Field(
        default=None,
        sa_column=Column(Integer, Computed("octet_length(relatorio_pdf)"), nullable=False),
    )


class VerificacaoRepositorio(SQLModel, table=True):
    __tablename__ = "verificacoes_repositorio_final"
    __table_args__ = (
        CheckConstraint("estado IN ('ACESSIVEL', 'INDISPONIVEL_RESTRITO', 'FALHA_TEMPORARIA')"),
    )

    versao_id: UUID = Field(foreign_key="versoes_submissao_final.id", primary_key=True)
    verificado_em: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    estado: str = Field(max_length=32, nullable=False)
