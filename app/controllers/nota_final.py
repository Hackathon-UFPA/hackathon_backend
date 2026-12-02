from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Avaliacao, ResultadoProposta, Submissao


@dataclass(frozen=True)
class ProjetoAprovado:
    """Proposta aprovada na homologação (RF31), com os dados que o ranking agrupa e desempata."""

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
class NotasTecnicas:
    """Avaliações do Comitê Técnico de um projeto final. Só as completas entram em `notas`."""

    designados: int = 0
    notas: list[Decimal] = field(default_factory=list)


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
    """Fonte da nota do Comitê Técnico, por `submissao_id`.

    A avaliação técnica (BE-S6-10) ainda não existe, então não há nota a ler: todo projeto sem
    entrada aqui fica com `AVALIACAO_TECNICA_PENDENTE`. Quando a BE-S6-10 chegar, é só aqui que
    o ranking passa a ler as avaliações técnicas COMPLETAS dos avaliadores designados (mesmo
    critério de completude da RF30), sem mexer no cálculo."""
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
