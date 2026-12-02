from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Avaliacao, ResultadoProposta, Submissao


@dataclass(frozen=True)
class ProjetoAprovado:
    """Proposta aprovada na homologação (RF31), com tema e dados para o desempate."""

    submissao_id: UUID
    equipe_id: UUID
    equipe_nome: str | None
    titulo: str | None
    tema_id: UUID | None
    tema_titulo: str | None
    # Nota do Comitê Científico: a média oficial gravada na homologação, que não muda mais
    nota_cientifica: Decimal
    enviado_em: datetime | None


@dataclass(frozen=True)
class TrilhaTecnica:
    """Trilha da classificação técnica, identificada por um código estável da edição."""

    codigo: str
    titulo: str


type ClassificacaoTecnica = TrilhaTecnica | Literal["NAO_APROVADO"]


@dataclass(frozen=True)
class NotasTecnicas:
    """Insumos técnicos de um projeto final, com classificação já consolidada quando disponível."""

    designados: int = 0
    notas: list[Decimal] = field(default_factory=list)
    classificacao: ClassificacaoTecnica | None = None


async def listar_projetos_aprovados(
    db: AsyncSession, homologacao_id: UUID
) -> list[ProjetoAprovado]:
    consulta = (
        select(ResultadoProposta, Submissao.tema_id, Submissao.enviado_em)
        .join(Submissao, col(Submissao.id) == col(ResultadoProposta.submissao_id))
        .where(
            ResultadoProposta.homologacao_id == homologacao_id,
            col(ResultadoProposta.aprovada).is_(True),
        )
        .order_by(col(ResultadoProposta.id))
    )
    return [
        ProjetoAprovado(
            submissao_id=resultado.submissao_id,
            equipe_id=resultado.equipe_id,
            equipe_nome=resultado.equipe_nome,
            titulo=resultado.titulo,
            tema_id=tema_id,
            tema_titulo=resultado.tema_titulo,
            nota_cientifica=resultado.nota_media,
            enviado_em=enviado_em,
        )
        for resultado, tema_id, enviado_em in (await db.exec(consulta)).all()
    ]


async def listar_notas_tecnicas(db: AsyncSession, hackathon_id: UUID) -> dict[UUID, NotasTecnicas]:
    """Fonte dos resultados do Comitê Técnico da edição, por `submissao_id`.

    A BE-S6-10 deve validar a distribuição das designações vigentes e elegíveis, incluir apenas
    uma nota definitiva e válida de cada designado e fornecer a classificação consolidada quando
    todas as vagas estiverem preenchidas e avaliadas. A consulta hoje retorna vazia."""
    return {}


async def existe_avaliacao_iniciada(db: AsyncSession, hackathon_id: UUID) -> bool:
    """Alguma avaliação do hackathon já foi criada, inclusive como rascunho. Depois disso os
    pesos não mudam mais (definidos antes da abertura da avaliação). A BE-S6-10 deve somar a
    consulta das avaliações técnicas aqui."""
    consulta = (
        select(Avaliacao.id)
        .join(Submissao, col(Submissao.id) == col(Avaliacao.submissao_id))
        .where(Submissao.hackathon_id == hackathon_id)
        .limit(1)
    )
    return (await db.exec(consulta)).first() is not None
