"""Consultas da exportação em CSV (BE-S7-08, RF63) e registro de cada exportação.

Cada conjunto é uma consulta já ordenada, com um rótulo por coluna: os rótulos viram o cabeçalho
do CSV e a ordem deles é a ordem das colunas, então não há uma segunda lista para manter. As
colunas são escolhidas uma a uma: só entra o que a exportação precisa (RNF16, RNF17), nunca o
modelo inteiro."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import (
    Integer,
    Row,
    String,
    and_,
    case,
    cast,
    func,
    literal_column,
    null,
    union_all,
)
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import (
    CategoriaEquipe,
    ClassificacaoProjetoFinal,
    ConjuntoExportacao,
    FaseRubrica,
    RecomendacaoAvaliacao,
    SituacaoEquipe,
    SituacaoResultadoFinal,
    StatusAvaliacao,
    TipoIntegrante,
)
from app.models import (
    Avaliacao,
    AvaliacaoTecnica,
    ComprovanteVinculo,
    DesignacaoAvaliacao,
    DesignacaoProjetoFinal,
    Equipe,
    ExportacaoCsv,
    MembroEquipe,
    ResultadoProjetoFinal,
    ResultadoProposta,
    Submissao,
    Usuario,
)
from app.schemas.exportacao import AndamentoDasAvaliacoes

SEM_COMPROVANTE = "SEM_COMPROVANTE"


def _filtros(**valores: object) -> dict:
    """Só os filtros que vieram, em formato JSON, para o registro da exportação."""
    return {
        nome: getattr(valor, "value", valor) if not isinstance(valor, UUID) else str(valor)
        for nome, valor in valores.items()
        if valor is not None
    }


# --- Inscritos ---


@dataclass(frozen=True)
class FiltroInscritos:
    situacao_equipe: SituacaoEquipe | None = None
    categoria: CategoriaEquipe | None = None
    tipo_integrante: TipoIntegrante | None = None

    def como_dict(self) -> dict:
        return _filtros(**self.__dict__)


def consulta_inscritos(hackathon_id: UUID, filtro: FiltroInscritos):
    """Uma linha por integrante de equipe da edição. Traz nome, e-mail e dados acadêmicos ou
    profissionais, que o Organizador precisa para acompanhar a inscrição. Não traz o link do
    comprovante, o motivo de recusa, senha, sessão nem qualquer token."""
    situacao_do_comprovante = (
        select(cast(ComprovanteVinculo.status, String))
        .where(
            col(ComprovanteVinculo.usuario_id) == col(MembroEquipe.usuario_id),
            col(ComprovanteVinculo.hackathon_id) == col(MembroEquipe.hackathon_id),
        )
        .order_by(col(ComprovanteVinculo.enviado_em).desc(), col(ComprovanteVinculo.id))
        .limit(1)
        .correlate(MembroEquipe)
        .scalar_subquery()
    )
    consulta = (
        select(
            col(Equipe.id).label("equipe_id"),
            col(Equipe.nome).label("equipe_nome"),
            col(Equipe.categoria).label("equipe_categoria"),
            col(Equipe.situacao).label("equipe_situacao"),
            col(Usuario.nome).label("integrante_nome"),
            col(Usuario.email).label("integrante_email"),
            col(Usuario.instituicao).label("instituicao"),
            col(Usuario.curso).label("curso"),
            col(Usuario.periodo).label("periodo"),
            col(MembroEquipe.funcao).label("funcao"),
            col(MembroEquipe.tipo_integrante).label("tipo_integrante"),
            col(Usuario.situacao_conta).label("situacao_conta"),
            func.coalesce(situacao_do_comprovante, SEM_COMPROVANTE).label("comprovante_situacao"),
            col(MembroEquipe.entrou_em).label("entrou_em"),
        )
        .select_from(MembroEquipe)
        .join(Equipe, col(Equipe.id) == col(MembroEquipe.equipe_id))
        .join(Usuario, col(Usuario.id) == col(MembroEquipe.usuario_id))
        .where(MembroEquipe.hackathon_id == hackathon_id)
    )
    if filtro.situacao_equipe is not None:
        consulta = consulta.where(Equipe.situacao == filtro.situacao_equipe)
    if filtro.categoria is not None:
        consulta = consulta.where(Equipe.categoria == filtro.categoria)
    if filtro.tipo_integrante is not None:
        consulta = consulta.where(MembroEquipe.tipo_integrante == filtro.tipo_integrante)
    return consulta.order_by(
        col(Equipe.nome).nulls_last(),
        col(Equipe.id),
        col(Usuario.nome).nulls_last(),
        col(MembroEquipe.usuario_id),
    )


# --- Avaliações ---


@dataclass(frozen=True)
class FiltroAvaliacoes:
    fase: FaseRubrica | None = None
    andamento: AndamentoDasAvaliacoes | None = None

    def como_dict(self) -> dict:
        return _filtros(**self.__dict__)


def _sem_valor():
    return cast(null(), Integer)


def _avaliacoes_cientificas(hackathon_id: UUID):
    enviada = Avaliacao.status == StatusAvaliacao.ENVIADA
    return (
        select(
            literal_column(f"'{FaseRubrica.PROPOSTA.value}'").label("fase"),
            col(Submissao.id).label("submissao_id"),
            col(Equipe.id).label("equipe_id"),
            col(Equipe.nome).label("equipe_nome"),
            col(Submissao.titulo).label("titulo"),
            func.count(col(DesignacaoAvaliacao.id)).label("avaliadores_designados"),
            func.count(col(Avaliacao.id)).filter(enviada).label("avaliacoes_enviadas"),
            func.count(col(Avaliacao.id))
            .filter(Avaliacao.status == StatusAvaliacao.RASCUNHO)
            .label("avaliacoes_em_rascunho"),
            func.round(func.avg(col(Avaliacao.nota)).filter(enviada), 2).label("nota_media"),
            func.count(col(Avaliacao.id))
            .filter(enviada, Avaliacao.recomendacao == RecomendacaoAvaliacao.APROVACAO)
            .label("recomendacoes_aprovacao"),
            func.count(col(Avaliacao.id))
            .filter(enviada, Avaliacao.recomendacao == RecomendacaoAvaliacao.REPROVACAO)
            .label("recomendacoes_reprovacao"),
            _sem_valor().label("classificacoes_ideias_inovadoras"),
            _sem_valor().label("classificacoes_produtos_startups"),
            _sem_valor().label("classificacoes_nao_aprovado"),
        )
        .select_from(DesignacaoAvaliacao)
        .join(Submissao, col(Submissao.id) == col(DesignacaoAvaliacao.submissao_id))
        .join(Equipe, col(Equipe.id) == col(Submissao.equipe_id))
        .outerjoin(
            Avaliacao,
            and_(
                col(Avaliacao.submissao_id) == col(DesignacaoAvaliacao.submissao_id),
                col(Avaliacao.avaliador_id) == col(DesignacaoAvaliacao.avaliador_id),
            ),
        )
        .where(DesignacaoAvaliacao.hackathon_id == hackathon_id)
        .group_by(col(Submissao.id), col(Equipe.id), col(Equipe.nome), col(Submissao.titulo))
    )


def _avaliacoes_tecnicas(hackathon_id: UUID):
    enviada = AvaliacaoTecnica.status == StatusAvaliacao.ENVIADA

    def classificada(classificacao: ClassificacaoProjetoFinal):
        return (
            func.count(col(AvaliacaoTecnica.id))
            .filter(enviada, AvaliacaoTecnica.classificacao == classificacao)
            .label(f"classificacoes_{classificacao.value.lower()}")
        )

    return (
        select(
            literal_column(f"'{FaseRubrica.PROJETO_FINAL.value}'").label("fase"),
            col(Submissao.id).label("submissao_id"),
            col(Equipe.id).label("equipe_id"),
            col(Equipe.nome).label("equipe_nome"),
            col(Submissao.titulo).label("titulo"),
            func.count(col(DesignacaoProjetoFinal.id)).label("avaliadores_designados"),
            func.count(col(AvaliacaoTecnica.id)).filter(enviada).label("avaliacoes_enviadas"),
            func.count(col(AvaliacaoTecnica.id))
            .filter(AvaliacaoTecnica.status == StatusAvaliacao.RASCUNHO)
            .label("avaliacoes_em_rascunho"),
            func.round(func.avg(col(AvaliacaoTecnica.nota_final)).filter(enviada), 2).label(
                "nota_media"
            ),
            _sem_valor().label("recomendacoes_aprovacao"),
            _sem_valor().label("recomendacoes_reprovacao"),
            classificada(ClassificacaoProjetoFinal.IDEIAS_INOVADORAS),
            classificada(ClassificacaoProjetoFinal.PRODUTOS_STARTUPS),
            classificada(ClassificacaoProjetoFinal.NAO_APROVADO),
        )
        .select_from(DesignacaoProjetoFinal)
        .join(Submissao, col(Submissao.id) == col(DesignacaoProjetoFinal.submissao_id))
        .join(Equipe, col(Equipe.id) == col(Submissao.equipe_id))
        .outerjoin(
            AvaliacaoTecnica, col(AvaliacaoTecnica.designacao_id) == col(DesignacaoProjetoFinal.id)
        )
        .where(
            DesignacaoProjetoFinal.hackathon_id == hackathon_id,
            col(DesignacaoProjetoFinal.removida_em).is_(None),
        )
        .group_by(col(Submissao.id), col(Equipe.id), col(Equipe.nome), col(Submissao.titulo))
    )


def consulta_avaliacoes(hackathon_id: UUID, filtro: FiltroAvaliacoes):
    """Uma linha por proposta (fase PROPOSTA) ou por projeto final (fase PROJETO_FINAL) com
    avaliador designado, já somada: quantos designados, quantas avaliações enviadas, a nota média
    e a contagem de recomendações ou classificações. Não identifica avaliador e não traz nota
    individual, parecer nem comentário, como a lista de resultados do próprio Organizador."""
    ramos = []
    if filtro.fase in (None, FaseRubrica.PROPOSTA):
        ramos.append(_avaliacoes_cientificas(hackathon_id))
    if filtro.fase in (None, FaseRubrica.PROJETO_FINAL):
        ramos.append(_avaliacoes_tecnicas(hackathon_id))
    linhas = (ramos[0] if len(ramos) == 1 else union_all(*ramos)).subquery("avaliacoes_somadas")

    consulta = select(*linhas.c)
    if filtro.andamento == AndamentoDasAvaliacoes.EM_ANDAMENTO:
        consulta = consulta.where(linhas.c.avaliacoes_enviadas < linhas.c.avaliadores_designados)
    elif filtro.andamento == AndamentoDasAvaliacoes.CONCLUIDA:
        consulta = consulta.where(linhas.c.avaliacoes_enviadas == linhas.c.avaliadores_designados)
    return consulta.order_by(
        case((linhas.c.fase == FaseRubrica.PROPOSTA.value, 0), else_=1),
        linhas.c.equipe_nome.asc().nulls_last(),
        linhas.c.submissao_id,
    )


# --- Resultados ---


@dataclass(frozen=True)
class FiltroResultadosCientificos:
    aprovada: bool | None = None

    def como_dict(self) -> dict:
        return _filtros(**self.__dict__)


def consulta_resultados_cientificos(hackathon_id: UUID, filtro: FiltroResultadosCientificos):
    """Retrato do resultado científico homologado (RF31). Sem homologação, só o cabeçalho."""
    consulta = select(
        col(ResultadoProposta.classificacao).label("classificacao"),
        col(ResultadoProposta.equipe_id).label("equipe_id"),
        col(ResultadoProposta.equipe_nome).label("equipe_nome"),
        col(ResultadoProposta.submissao_id).label("submissao_id"),
        col(ResultadoProposta.titulo).label("titulo"),
        col(ResultadoProposta.tema_titulo).label("tema_titulo"),
        col(ResultadoProposta.nota_media).label("nota_media"),
        col(ResultadoProposta.avaliacoes).label("avaliacoes"),
        col(ResultadoProposta.recomendacoes_aprovacao).label("recomendacoes_aprovacao"),
        col(ResultadoProposta.recomendacoes_reprovacao).label("recomendacoes_reprovacao"),
        col(ResultadoProposta.aprovada).label("aprovada"),
    ).where(ResultadoProposta.hackathon_id == hackathon_id)
    if filtro.aprovada is not None:
        consulta = consulta.where(col(ResultadoProposta.aprovada).is_(filtro.aprovada))
    return consulta.order_by(col(ResultadoProposta.classificacao), col(ResultadoProposta.id))


@dataclass(frozen=True)
class FiltroResultadosFinais:
    situacao: SituacaoResultadoFinal | None = None
    trilha_codigo: str | None = None

    def como_dict(self) -> dict:
        return _filtros(**self.__dict__)


def consulta_resultados_finais(hackathon_id: UUID, filtro: FiltroResultadosFinais):
    """Retrato do resultado final homologado (RF52), com a posição de cada projeto: o
    Organizador vê tudo, a divulgação da posição só vale para a equipe e para o público. Os
    pareceres anônimos do Comitê Técnico ficam fora."""
    consulta = select(
        col(ResultadoProjetoFinal.situacao).label("situacao"),
        col(ResultadoProjetoFinal.trilha_codigo).label("trilha_codigo"),
        col(ResultadoProjetoFinal.trilha_titulo).label("trilha_titulo"),
        col(ResultadoProjetoFinal.posicao).label("posicao"),
        col(ResultadoProjetoFinal.equipe_id).label("equipe_id"),
        col(ResultadoProjetoFinal.equipe_nome).label("equipe_nome"),
        col(ResultadoProjetoFinal.submissao_id).label("submissao_id"),
        col(ResultadoProjetoFinal.titulo).label("titulo"),
        col(ResultadoProjetoFinal.tema_titulo).label("tema_titulo"),
        col(ResultadoProjetoFinal.nota_cientifica).label("nota_cientifica"),
        col(ResultadoProjetoFinal.nota_tecnica).label("nota_tecnica"),
        col(ResultadoProjetoFinal.nota_final).label("nota_final"),
        col(ResultadoProjetoFinal.avaliacoes_tecnicas).label("avaliacoes_tecnicas"),
    ).where(ResultadoProjetoFinal.hackathon_id == hackathon_id)
    if filtro.situacao is not None:
        consulta = consulta.where(ResultadoProjetoFinal.situacao == filtro.situacao)
    if filtro.trilha_codigo is not None:
        consulta = consulta.where(ResultadoProjetoFinal.trilha_codigo == filtro.trilha_codigo)
    return consulta.order_by(
        col(ResultadoProjetoFinal.trilha_codigo).nulls_last(),
        col(ResultadoProjetoFinal.posicao).nulls_last(),
        col(ResultadoProjetoFinal.equipe_nome).nulls_last(),
        col(ResultadoProjetoFinal.id),
    )


# --- Registro das exportações ---


def nomes_das_colunas(conjunto: ConjuntoExportacao) -> list[str]:
    """Cabeçalho do conjunto, lido da própria consulta."""
    nenhuma = UUID(int=0)
    consulta = {
        ConjuntoExportacao.INSCRITOS: lambda: consulta_inscritos(nenhuma, FiltroInscritos()),
        ConjuntoExportacao.AVALIACOES: lambda: consulta_avaliacoes(nenhuma, FiltroAvaliacoes()),
        ConjuntoExportacao.RESULTADOS_CIENTIFICOS: lambda: consulta_resultados_cientificos(
            nenhuma, FiltroResultadosCientificos()
        ),
        ConjuntoExportacao.RESULTADOS_FINAIS: lambda: consulta_resultados_finais(
            nenhuma, FiltroResultadosFinais()
        ),
    }[conjunto]()
    return [coluna.name for coluna in consulta.selected_columns]


async def registrar_inicio(
    db: AsyncSession,
    hackathon_id: UUID,
    usuario_id: UUID,
    conjunto: ConjuntoExportacao,
    filtros: dict,
) -> ExportacaoCsv:
    """Grava a exportação sem confirmar; o service confirma antes de começar o arquivo."""
    exportacao = ExportacaoCsv(
        hackathon_id=hackathon_id, usuario_id=usuario_id, conjunto=conjunto, filtros=filtros
    )
    db.add(exportacao)
    await db.flush()
    return exportacao


async def concluir(db: AsyncSession, exportacao_id: UUID, total_linhas: int) -> None:
    """Fecha a exportação uma única vez; o banco recusa qualquer outra alteração. A hora vem do
    servidor, em UTC (RNF13)."""
    exportacao = await db.get(ExportacaoCsv, exportacao_id)
    exportacao.concluida_em = func.timezone("utc", func.now())  # type: ignore[assignment]
    exportacao.total_linhas = total_linhas
    await db.flush()


async def listar_historico(
    db: AsyncSession,
    hackathon_id: UUID,
    conjunto: ConjuntoExportacao | None,
    limite: int,
    deslocamento: int,
) -> tuple[int, list[Row]]:
    base = select(ExportacaoCsv.id).where(ExportacaoCsv.hackathon_id == hackathon_id)
    if conjunto is not None:
        base = base.where(ExportacaoCsv.conjunto == conjunto)
    total = (await db.exec(select(func.count()).select_from(base.order_by(None).subquery()))).one()

    consulta = (
        select(
            col(ExportacaoCsv.id).label("id"),
            col(ExportacaoCsv.conjunto).label("conjunto"),
            col(ExportacaoCsv.filtros).label("filtros"),
            col(ExportacaoCsv.usuario_id).label("usuario_id"),
            col(Usuario.nome).label("usuario_nome"),
            col(ExportacaoCsv.iniciada_em).label("iniciada_em"),
            col(ExportacaoCsv.concluida_em).label("concluida_em"),
            col(ExportacaoCsv.total_linhas).label("total_linhas"),
        )
        .join(Usuario, col(Usuario.id) == col(ExportacaoCsv.usuario_id))
        .where(ExportacaoCsv.hackathon_id == hackathon_id)
        .order_by(col(ExportacaoCsv.iniciada_em).desc(), col(ExportacaoCsv.id))
        .limit(limite)
        .offset(deslocamento)
    )
    if conjunto is not None:
        consulta = consulta.where(ExportacaoCsv.conjunto == conjunto)
    return total, list((await db.exec(consulta)).all())
