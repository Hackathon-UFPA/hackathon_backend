from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, FetchedValue, ForeignKeyConstraint, Text
from sqlmodel import Field, SQLModel


class MensagemChatMentoria(SQLModel, table=True):
    """Mensagem imutável do chat equipe–mentor (RF43). O banco recusa UPDATE e DELETE.
    `seq` é gerado pelo banco e serve de cursor."""

    __tablename__ = "mensagens_chat_mentoria"
    __table_args__ = (
        ForeignKeyConstraint(
            ["equipe_id", "hackathon_id"],
            ["equipes.id", "equipes.hackathon_id"],
            name="fk_mensagens_chat_mentoria_equipe_edicao",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    seq: int | None = Field(
        default=None,
        sa_type=BigInteger,
        nullable=False,
        sa_column_kwargs={"server_default": FetchedValue()},
    )
    equipe_id: UUID = Field(nullable=False)
    hackathon_id: UUID = Field(nullable=False)
    autor_id: UUID = Field(foreign_key="usuarios.id", nullable=False)
    atribuicao_id: UUID | None = Field(default=None, foreign_key="atribuicoes_mentor.id")
    conteudo: str = Field(sa_type=Text, nullable=False)
    criado_em: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    chave_idempotencia: str | None = Field(default=None, max_length=128)


class LeituraChatMentoria(SQLModel, table=True):
    """Ponteiro de leitura de um usuário em uma equipe. Só avança."""

    __tablename__ = "leituras_chat_mentoria"

    equipe_id: UUID = Field(foreign_key="equipes.id", primary_key=True)
    usuario_id: UUID = Field(foreign_key="usuarios.id", primary_key=True)
    ultima_seq_lida: int = Field(default=0, sa_type=BigInteger, nullable=False)
    atualizada_em: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=False,
        sa_column_kwargs={"server_default": FetchedValue()},
    )
