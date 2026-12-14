"""Contratos da exportação em CSV (BE-S7-08, RF63). O CSV em si não passa por aqui: ele é gerado
em fluxo contínuo pelo serviço. Estes schemas descrevem o catálogo e o histórico das exportações."""

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field

from app.const.enums import ConjuntoExportacao
from app.schemas.conteudo import DataUtc

# Calculado na consulta, não existe no banco: por isso não fica em `app/const/enums.py`.


class AndamentoDasAvaliacoes(StrEnum):
    EM_ANDAMENTO = "EM_ANDAMENTO"  # há avaliador designado sem avaliação enviada
    CONCLUIDA = "CONCLUIDA"  # todos os designados enviaram a avaliação


class ExportacaoDisponivel(BaseModel):
    conjunto: ConjuntoExportacao
    descricao: str
    caminho: str = Field(description="Rota do arquivo, a partir de `/admin/hackathons/{id}`")
    colunas: list[str] = Field(description="Cabeçalho do CSV, na ordem em que as colunas saem")
    filtros: list[str] = Field(description="Parâmetros de consulta aceitos pela rota")


class CatalogoDeExportacoesResponse(BaseModel):
    itens: list[ExportacaoDisponivel]


class ExportacaoRegistradaResponse(BaseModel):
    id: UUID
    conjunto: ConjuntoExportacao
    filtros: dict = Field(description="Só os filtros pedidos, sem os dados exportados")
    usuario_id: UUID
    usuario_nome: str | None
    iniciada_em: DataUtc
    concluida_em: DataUtc | None = Field(
        description="Nulo na exportação que não terminou: erro, ou cliente que desconectou"
    )
    total_linhas: int | None = Field(description="Linhas de dados, sem o cabeçalho")
    concluida: bool


class HistoricoDeExportacoesResponse(BaseModel):
    total: int = Field(description="Registros que atendem aos filtros, antes da paginação")
    limite: int
    deslocamento: int
    itens: list[ExportacaoRegistradaResponse]
