from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import and_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import ClassificacaoProjetoFinal, StatusAvaliacao
from app.controllers.avaliacao_tecnica import existe_avaliacao_tecnica
from app.controllers.designacao_projeto_final import (
    condicoes_elegibilidade_da_designacao,
    consulta_designacoes_vigentes,
)
from app.controllers.mentoria import submissao_final_habilitada_para_avaliacao
from app.models import (
    Avaliacao,
    AvaliacaoTecnica,
    DesignacaoProjetoFinal,
    Hackathon,
    ResultadoProposta,
    Submissao,
    SubmissaoFinal,
)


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
class ParecerTecnico:
    """Parecer de uma avaliação técnica válida, sem o avaliador e sem a nota individual."""

    parecer: str
    classificacao: ClassificacaoProjetoFinal


@dataclass(frozen=True)
class NotasTecnicas:
    """Insumos técnicos de um projeto final, com classificação já consolidada quando disponível."""

    designados: int = 0
    notas: list[Decimal] = field(default_factory=list)
    classificacao: ClassificacaoTecnica | None = None
    # Mesmas avaliações de `notas`, em ordem estável que não revela o avaliador (BE-S6-12)
    pareceres: list[ParecerTecnico] = field(default_factory=list)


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

    Cada designação vigente ocupa uma vaga, mesmo se inelegível. Só entra a nota ENVIADA
    daquela designação enquanto elegível. A classificação exige todas as avaliações
    esperadas, incluindo as vagas ainda sem designação."""
    designacao = DesignacaoProjetoFinal
    submissao_valida = (
        select(SubmissaoFinal.entrega_id)
        .where(
            SubmissaoFinal.submissao_id == designacao.submissao_id,
            SubmissaoFinal.versao_avaliacao_id == AvaliacaoTecnica.versao_id,
            submissao_final_habilitada_para_avaliacao(),
        )
        .correlate(designacao, AvaliacaoTecnica)
        .exists()
    )
    consulta = consulta_designacoes_vigentes(
        select(
            designacao.submissao_id,
            Hackathon.avaliadores_por_projeto_final,
            AvaliacaoTecnica.id,
            AvaliacaoTecnica.nota_final,
            AvaliacaoTecnica.classificacao,
            AvaliacaoTecnica.parecer,
        ),
        hackathon_id,
    ).outerjoin(
        AvaliacaoTecnica,
        and_(
            col(AvaliacaoTecnica.designacao_id) == col(designacao.id),
            AvaliacaoTecnica.status == StatusAvaliacao.ENVIADA,
            submissao_valida,
            *condicoes_elegibilidade_da_designacao(),
        ),
    )
    designados: Counter[UUID] = Counter()
    vagas: dict[UUID, int] = {}
    enviadas: dict[UUID, list[tuple[str, Decimal, ClassificacaoProjetoFinal, str]]] = defaultdict(
        list
    )
    linhas = (await db.exec(consulta)).all()
    for submissao_id, quantidade, avaliacao_id, nota, classificacao, parecer in linhas:
        if quantidade is None:
            continue
        designados[submissao_id] += 1
        vagas[submissao_id] = quantidade
        if nota is not None and classificacao is not None:
            enviadas[submissao_id].append((str(avaliacao_id), nota, classificacao, parecer or ""))

    resultado: dict[UUID, NotasTecnicas] = {}
    for submissao_id, quantidade_designada in designados.items():
        # Ordem pelo id da avaliação: estável e sem relação com quem avaliou
        avaliacoes = sorted(enviadas.get(submissao_id, []))
        total = max(quantidade_designada, vagas[submissao_id])
        completa = total > 0 and len(avaliacoes) == total
        resultado[submissao_id] = NotasTecnicas(
            designados=total,
            notas=[nota for _, nota, _, _ in avaliacoes],
            classificacao=(
                consolidar_classificacao([c for _, _, c, _ in avaliacoes]) if completa else None
            ),
            pareceres=[ParecerTecnico(parecer, c) for _, _, c, parecer in avaliacoes],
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
    return await existe_avaliacao_tecnica(db, hackathon_id)
