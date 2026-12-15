"""Contratos da consulta da trilha de auditoria (BE-S7-10)."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.const.enums import FluxoAuditoria, PapelUsuario
from app.schemas.conteudo import DataUtc


class EventoAuditoriaResponse(BaseModel):
    id: UUID
    ocorrido_em: DataUtc
    fluxo: FluxoAuditoria
    acao: str = Field(examples=["EQUIPE_ALTERADA"])
    hackathon_id: UUID | None = Field(
        description="Nulo no que não pertence a uma edição, como a conta de um mentor"
    )
    ator_id: UUID | None = Field(
        description="Quem fez. Nulo quando foi a própria plataforma, como na homologação automática"
    )
    ator_nome: str | None = Field(description="Nome atual; nulo se a conta foi excluída")
    ator_papel: PapelUsuario | None = Field(description="Perfil no momento da ação")
    referencia_tipo: str = Field(examples=["EQUIPE"])
    referencia_id: UUID
    antes: dict | None = Field(description="Valores anteriores dos campos que mudaram")
    depois: dict | None = Field(description="Valores novos, ou os dados do que foi criado")


class TrilhaDeAuditoriaResponse(BaseModel):
    total: int = Field(description="Eventos que atendem aos filtros, antes da paginação")
    limite: int
    deslocamento: int
    itens: list[EventoAuditoriaResponse]
