"""Contratos do chat privado equipe–mentor (RF43).

Nenhuma resposta expõe `atribuicao_id`, e-mail ou id do autor: a mensagem de um mentor anterior
aparece só com o nome dele."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.conteudo import DataUtc

ConteudoMensagem = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class MensagemChatCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conteudo: ConteudoMensagem = Field(examples=["Bom dia! Podemos revisar o fluxo de cadastro?"])


class MensagemChatResponse(BaseModel):
    seq: int = Field(description="Cursor da mensagem: crescente dentro da equipe")
    autor_nome: str | None
    minha: bool = Field(description="True quando o usuário autenticado é o autor")
    conteudo: str
    criado_em: DataUtc


class LeituraChatCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ate_seq: int | None = Field(
        default=None,
        ge=0,
        description="Última `seq` lida. Sem ela, marca tudo o que existe como lido.",
    )


class LeituraChatResponse(BaseModel):
    nao_lidas: int


class NaoLidasChatResponse(BaseModel):
    nao_lidas: int
    ultima_seq: int = Field(description="Maior `seq` da equipe (0 sem mensagens)")


class ResumoChatEquipe(BaseModel):
    equipe_id: UUID
    equipe_nome: str | None
    hackathon_id: UUID
    nao_lidas: int
    ultima_mensagem_em: DataUtc | None


class ResumoChatResponse(BaseModel):
    total_nao_lidas: int
    equipes: list[ResumoChatEquipe]
