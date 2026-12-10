from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExecucaoLembreteResponse(BaseModel):
    """Uma rodada do agendador (ou disparo manual) que enviou ou tentou enviar avisos.
    Não traz destinatários nem texto de aviso."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hackathon_id: UUID
    origem: str = Field(description="`AGENDADOR` ou `MANUAL`")
    referencia_agora: datetime = Field(
        description="O instante que a rodada usou como 'agora' (UTC)"
    )
    iniciada_em: datetime
    concluida_em: datetime
    candidatos: int = Field(description="Pessoas com pendência que ainda não tinham o aviso")
    enviados: int = Field(description="Avisos criados nesta rodada")
    falhas: int
    erro: str | None = Field(default=None, description="Classe do primeiro erro, sem detalhes")


class RodadaLembreteResponse(BaseModel):
    """Resultado do disparo manual. Repetir o disparo dá `enviados = 0` (idempotente)."""

    candidatos: int
    enviados: int
    falhas: int
