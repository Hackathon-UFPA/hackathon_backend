from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import ClassificacaoProjetoFinal, StatusAvaliacao
from app.controllers.designacao_projeto_final import listar_designacoes_elegiveis_do_hackathon
from app.models import Avaliacao, AvaliacaoTecnica, Hackathon, ResultadoProposta, Submissao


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


TITULOS_TRILHAS = {
    ClassificacaoProjetoFinal.IDEIAS_INOVADORAS: "Ideias Inovadoras",
    ClassificacaoProjetoFinal.PRODUTOS_STARTUPS: "Produtos e Startups",
}


def consolidar_classificacao(
    classificacoes: list[ClassificacaoProjetoFinal],
) -> ClassificacaoTecnica | None:
    """Regra provisória (Q07, a confirmar com o Squad 1): vence a classificação escolhida pela
    maioria absoluta dos avaliadores; empate ou divergência sem maioria fica pendente (None)."""
    if not classificacoes:
        return None
    escolhida, votos = Counter(classificacoes).most_common(1)[0]
    if votos * 2 <= len(classificacoes):
        return None
    if escolhida == ClassificacaoProjetoFinal.NAO_APROVADO:
        return "NAO_APROVADO"
    return TrilhaTecnica(codigo=escolhida.value, titulo=TITULOS_TRILHAS[escolhida])


async def listar_notas_tecnicas(db: AsyncSession, hackathon_id: UUID) -> dict[UUID, NotasTecnicas]:
    """Resultados do Comitê Técnico da edição, por `submissao_id` (BE-S6-10).

    Conta só as designações vigentes e elegíveis (sem RN13) e usa uma nota por designado, de
    avaliação ENVIADA. Rascunhos e avaliações de designações removidas ou inelegíveis ficam de
    fora. Enquanto a distribuição não preencher as vagas configuradas, `designados` é o número
    de vagas, e o projeto continua pendente. A classificação só é consolidada com todas as
    avaliações concluídas."""
    designacoes = await listar_designacoes_elegiveis_do_hackathon(db, hackathon_id)
    if not designacoes:
        return {}
    hackathon = await db.get(Hackathon, hackathon_id)
    vagas = (hackathon.avaliadores_por_projeto_final if hackathon else None) or 0
    avaliadores: dict[UUID, set[UUID]] = defaultdict(set)
    for submissao_id, avaliador_id in designacoes:
        avaliadores[submissao_id].add(avaliador_id)

    consulta = select(
        AvaliacaoTecnica.submissao_id,
        AvaliacaoTecnica.avaliador_id,
        AvaliacaoTecnica.nota_final,
        AvaliacaoTecnica.classificacao,
    ).where(
        AvaliacaoTecnica.hackathon_id == hackathon_id,
        AvaliacaoTecnica.status == StatusAvaliacao.ENVIADA,
        col(AvaliacaoTecnica.submissao_id).in_(list(avaliadores)),
    )
    enviadas: dict[UUID, list[tuple[Decimal, ClassificacaoProjetoFinal]]] = defaultdict(list)
    for submissao_id, avaliador_id, nota, classificacao in (await db.exec(consulta)).all():
        if avaliador_id in avaliadores[submissao_id] and nota is not None:
            enviadas[submissao_id].append((nota, classificacao))

    resultado: dict[UUID, NotasTecnicas] = {}
    for submissao_id, designados in avaliadores.items():
        avaliacoes = enviadas.get(submissao_id, [])
        total = max(len(designados), vagas)
        completa = total > 0 and len(avaliacoes) == total
        resultado[submissao_id] = NotasTecnicas(
            designados=total,
            notas=[nota for nota, _ in avaliacoes],
            classificacao=(
                consolidar_classificacao([c for _, c in avaliacoes]) if completa else None
            ),
        )
    return resultado


async def existe_avaliacao_iniciada(db: AsyncSession, hackathon_id: UUID) -> bool:
    """Alguma avaliação do hackathon já foi criada, científica ou técnica, inclusive como
    rascunho. Depois disso os pesos não mudam mais (definidos antes da abertura da avaliação)."""
    cientifica = (
        select(Avaliacao.id)
        .join(Submissao, col(Submissao.id) == col(Avaliacao.submissao_id))
        .where(Submissao.hackathon_id == hackathon_id)
        .limit(1)
    )
    if (await db.exec(cientifica)).first() is not None:
        return True
    tecnica = select(AvaliacaoTecnica.id).where(AvaliacaoTecnica.hackathon_id == hackathon_id)
    return (await db.exec(tecnica.limit(1))).first() is not None
