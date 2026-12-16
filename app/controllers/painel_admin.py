"""Consultas do painel administrativo (BE-S7-04, RF58, RF59). Cada consulta agrega no banco, filtra
pela edição e devolve só contagens ou os campos que o painel mostra: nada de e-mail, nota ou
parecer. A autorização fica na rota (Organizador da organização dona da edição)."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import (
    Row,
    String,
    and_,
    case,
    cast,
    distinct,
    exists,
    func,
    literal_column,
    union_all,
)
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import (
    CategoriaEquipe,
    FaseRubrica,
    PapelUsuario,
    SituacaoConta,
    SituacaoEquipe,
    SituacaoSolicitacaoDados,
    StatusAvaliacao,
    StatusComprovante,
    StatusProposta,
)
from app.models import (
    Avaliacao,
    AvaliacaoTecnica,
    ComprovanteVinculo,
    DesignacaoAvaliacao,
    DesignacaoProjetoFinal,
    Equipe,
    Finalista,
    MembroEquipe,
    ResultadoProposta,
    SelecaoFinalistas,
    SolicitacaoDadosPessoais,
    Submissao,
    SubmissaoFinal,
    Tema,
    Usuario,
)
from app.schemas.painel_admin import (
    AndamentoAvaliacao,
    PropostaDaEquipe,
    ResultadoDaProposta,
    SituacaoAvaliacaoNoPainel,
)


async def _contar(db: AsyncSession, consulta) -> int:
    return (await db.exec(consulta)).one()


def _como_like(texto: str) -> str:
    """Trecho para `ILIKE ... ESCAPE '\\'`: `%` e `_` digitados valem como texto comum."""
    escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escapado}%"


# --- Resumo da edição ---


async def contar_equipes_por_categoria(
    db: AsyncSession, hackathon_id: UUID
) -> dict[CategoriaEquipe, int]:
    consulta = (
        select(Equipe.categoria, func.count())
        .where(Equipe.hackathon_id == hackathon_id)
        .group_by(Equipe.categoria)
    )
    return {categoria: total for categoria, total in (await db.exec(consulta)).all()}


async def contar_participantes(db: AsyncSession, hackathon_id: UUID) -> tuple[int, int]:
    """Pessoas com equipe na edição e, entre elas, as de conta pendente (RN25)."""
    consulta = (
        select(
            func.count(distinct(MembroEquipe.usuario_id)),
            func.count(distinct(MembroEquipe.usuario_id)).filter(
                Usuario.situacao_conta == SituacaoConta.PENDENTE
            ),
        )
        .select_from(MembroEquipe)
        .join(Usuario, col(Usuario.id) == col(MembroEquipe.usuario_id))
        .where(MembroEquipe.hackathon_id == hackathon_id)
    )
    total, pendentes = (await db.exec(consulta)).one()
    return total, pendentes


async def contar_contas_da_organizacao(
    db: AsyncSession, organizacao_id: UUID | None
) -> dict[PapelUsuario, tuple[int, int]]:
    """Contas ativas e desativadas por perfil. Participante e DEV não pertencem a organização
    nenhuma, então ficam de fora. Edição sem organização (dados antigos) conta as contas sem
    organização, como no isolamento entre organizações."""
    consulta = (
        select(
            Usuario.papel,
            func.count().filter(col(Usuario.ativo).is_(True)),
            func.count().filter(col(Usuario.ativo).is_(False)),
        )
        .where(
            col(Usuario.organizacao_id).is_not_distinct_from(organizacao_id),
            col(Usuario.papel).not_in([PapelUsuario.PARTICIPANTE, PapelUsuario.DEV]),
        )
        .group_by(Usuario.papel)
    )
    linhas = (await db.exec(consulta)).all()
    return {papel: (ativas, desativadas) for papel, ativas, desativadas in linhas}


async def contar_propostas_por_tema(
    db: AsyncSession, hackathon_id: UUID
) -> list[tuple[UUID | None, StatusProposta, int]]:
    consulta = (
        select(Submissao.tema_id, Submissao.status, func.count())
        .where(Submissao.hackathon_id == hackathon_id)
        .group_by(Submissao.tema_id, Submissao.status)
    )
    return [(tema_id, status, total) for tema_id, status, total in (await db.exec(consulta))]


async def listar_temas(db: AsyncSession, hackathon_id: UUID) -> list[tuple[UUID, str, bool]]:
    consulta = select(Tema.id, Tema.titulo, Tema.ativo).where(Tema.hackathon_id == hackathon_id)
    return [(id_, titulo, ativo) for id_, titulo, ativo in (await db.exec(consulta))]


async def contar_avaliacoes_cientificas(
    db: AsyncSession, hackathon_id: UUID
) -> tuple[int, int, int]:
    """Designações, avaliações em rascunho e avaliações enviadas, nessa ordem."""
    consulta = (
        select(
            func.count(),
            func.count(Avaliacao.id).filter(Avaliacao.status == StatusAvaliacao.RASCUNHO),
            func.count(Avaliacao.id).filter(Avaliacao.status == StatusAvaliacao.ENVIADA),
        )
        .select_from(DesignacaoAvaliacao)
        .outerjoin(
            Avaliacao,
            and_(
                col(Avaliacao.submissao_id) == col(DesignacaoAvaliacao.submissao_id),
                col(Avaliacao.avaliador_id) == col(DesignacaoAvaliacao.avaliador_id),
            ),
        )
        .where(DesignacaoAvaliacao.hackathon_id == hackathon_id)
    )
    designacoes, rascunhos, enviadas = (await db.exec(consulta)).one()
    return designacoes, rascunhos, enviadas


async def contar_avaliacoes_tecnicas(db: AsyncSession, hackathon_id: UUID) -> tuple[int, int, int]:
    """Designações vigentes, avaliações em rascunho e enviadas. Designação substituída fica de
    fora: ela guarda o histórico, não uma pendência."""
    consulta = (
        select(
            func.count(),
            func.count(AvaliacaoTecnica.id).filter(
                AvaliacaoTecnica.status == StatusAvaliacao.RASCUNHO
            ),
            func.count(AvaliacaoTecnica.id).filter(
                AvaliacaoTecnica.status == StatusAvaliacao.ENVIADA
            ),
        )
        .select_from(DesignacaoProjetoFinal)
        .outerjoin(
            AvaliacaoTecnica, col(AvaliacaoTecnica.designacao_id) == col(DesignacaoProjetoFinal.id)
        )
        .where(
            DesignacaoProjetoFinal.hackathon_id == hackathon_id,
            col(DesignacaoProjetoFinal.removida_em).is_(None),
        )
    )
    designacoes, rascunhos, enviadas = (await db.exec(consulta)).one()
    return designacoes, rascunhos, enviadas


async def contar_submissoes_finais(db: AsyncSession, hackathon_id: UUID) -> tuple[int, int]:
    consulta = (
        select(
            func.count(),
            func.count().filter(col(SubmissaoFinal.versao_avaliacao_id).is_not(None)),
        )
        .select_from(SubmissaoFinal)
        .where(SubmissaoFinal.hackathon_id == hackathon_id)
    )
    enviadas, fixadas = (await db.exec(consulta)).one()
    return enviadas, fixadas


async def contar_propostas_sem_avaliadores(db: AsyncSession, hackathon_id: UUID) -> int:
    consulta = (
        select(func.count())
        .select_from(Submissao)
        .where(
            Submissao.hackathon_id == hackathon_id,
            Submissao.status == StatusProposta.ENVIADA,
            ~exists().where(col(DesignacaoAvaliacao.submissao_id) == col(Submissao.id)),
        )
    )
    return await _contar(db, consulta)


async def contar_projetos_finais_sem_submissao(db: AsyncSession, hackathon_id: UUID) -> int:
    """Propostas aprovadas no resultado homologado cuja equipe ainda não enviou a final."""
    consulta = (
        select(func.count())
        .select_from(ResultadoProposta)
        .where(
            ResultadoProposta.hackathon_id == hackathon_id,
            col(ResultadoProposta.aprovada).is_(True),
            ~exists().where(
                col(SubmissaoFinal.submissao_id) == col(ResultadoProposta.submissao_id)
            ),
        )
    )
    return await _contar(db, consulta)


async def contar_comprovantes_pendentes(db: AsyncSession, hackathon_id: UUID) -> int:
    consulta = (
        select(func.count())
        .select_from(ComprovanteVinculo)
        .where(
            ComprovanteVinculo.hackathon_id == hackathon_id,
            ComprovanteVinculo.status == StatusComprovante.PENDENTE,
        )
    )
    return await _contar(db, consulta)


async def contar_solicitacoes_abertas(db: AsyncSession, hackathon_id: UUID) -> int:
    consulta = (
        select(func.count())
        .select_from(SolicitacaoDadosPessoais)
        .where(
            SolicitacaoDadosPessoais.hackathon_id == hackathon_id,
            SolicitacaoDadosPessoais.situacao == SituacaoSolicitacaoDados.ABERTA,
        )
    )
    return await _contar(db, consulta)


async def contar_finalistas(db: AsyncSession, hackathon_id: UUID) -> int:
    consulta = (
        select(func.count())
        .select_from(Finalista)
        .join(SelecaoFinalistas, col(SelecaoFinalistas.id) == col(Finalista.selecao_id))
        .where(SelecaoFinalistas.hackathon_id == hackathon_id)
    )
    return await _contar(db, consulta)


# --- Equipes ---


@dataclass(frozen=True)
class FiltroEquipes:
    situacao: SituacaoEquipe | None = None
    categoria: CategoriaEquipe | None = None
    proposta: PropostaDaEquipe | None = None
    tema_id: UUID | None = None
    busca: str | None = None


def _equipes_da_edicao(consulta, hackathon_id: UUID, filtro: FiltroEquipes):
    """Equipes da edição com a proposta delas (uma por equipe), já filtradas."""
    consulta = (
        consulta.select_from(Equipe)
        .outerjoin(Submissao, col(Submissao.equipe_id) == col(Equipe.id))
        .where(Equipe.hackathon_id == hackathon_id)
    )
    if filtro.situacao is not None:
        consulta = consulta.where(Equipe.situacao == filtro.situacao)
    if filtro.categoria is not None:
        consulta = consulta.where(Equipe.categoria == filtro.categoria)
    if filtro.proposta == PropostaDaEquipe.SEM_PROPOSTA:
        consulta = consulta.where(col(Submissao.id).is_(None))
    elif filtro.proposta is not None:
        consulta = consulta.where(Submissao.status == StatusProposta(filtro.proposta.value))
    if filtro.tema_id is not None:
        consulta = consulta.where(Submissao.tema_id == filtro.tema_id)
    if filtro.busca:
        consulta = consulta.where(col(Equipe.nome).ilike(_como_like(filtro.busca), escape="\\"))
    return consulta


async def listar_equipes(
    db: AsyncSession, hackathon_id: UUID, filtro: FiltroEquipes, limite: int, deslocamento: int
) -> tuple[int, list[Row]]:
    total = await _contar(db, _equipes_da_edicao(select(func.count()), hackathon_id, filtro))
    integrantes = (
        select(func.count())
        .select_from(MembroEquipe)
        .where(col(MembroEquipe.equipe_id) == col(Equipe.id))
        .correlate(Equipe)
        .scalar_subquery()
    )
    consulta = (
        _equipes_da_edicao(
            select(
                Equipe.id.label("equipe_id"),
                Equipe.nome,
                Equipe.categoria,
                Equipe.situacao,
                integrantes.label("integrantes"),
                Submissao.status.label("proposta_status"),
                Submissao.tema_id,
                Tema.titulo.label("tema_titulo"),
                Equipe.inscricao_concluida_em,
                Equipe.homologada_em,
                Equipe.criado_em,
            ),
            hackathon_id,
            filtro,
        )
        .outerjoin(Tema, col(Tema.id) == col(Submissao.tema_id))
        .order_by(col(Equipe.nome).nulls_last(), col(Equipe.id))
        .limit(limite)
        .offset(deslocamento)
    )
    return total, list((await db.exec(consulta)).all())


# --- Propostas ---


@dataclass(frozen=True)
class FiltroPropostas:
    status: StatusProposta | None = None
    tema_id: UUID | None = None
    resultado: ResultadoDaProposta | None = None
    avaliacao: AndamentoAvaliacao | None = None
    busca: str | None = None


def _avaliadores_designados():
    return (
        select(func.count())
        .select_from(DesignacaoAvaliacao)
        .where(col(DesignacaoAvaliacao.submissao_id) == col(Submissao.id))
        .correlate(Submissao)
        .scalar_subquery()
    )


def _avaliacoes_enviadas():
    """Só conta avaliação de quem está designado, a mesma regra do resumo."""
    return (
        select(func.count())
        .select_from(Avaliacao)
        .join(
            DesignacaoAvaliacao,
            and_(
                col(DesignacaoAvaliacao.submissao_id) == col(Avaliacao.submissao_id),
                col(DesignacaoAvaliacao.avaliador_id) == col(Avaliacao.avaliador_id),
            ),
        )
        .where(
            col(Avaliacao.submissao_id) == col(Submissao.id),
            Avaliacao.status == StatusAvaliacao.ENVIADA,
        )
        .correlate(Submissao)
        .scalar_subquery()
    )


def _propostas_da_edicao(consulta, hackathon_id: UUID, filtro: FiltroPropostas):
    designados = _avaliadores_designados()
    enviadas = _avaliacoes_enviadas()
    consulta = (
        consulta.select_from(Submissao)
        .join(Equipe, col(Equipe.id) == col(Submissao.equipe_id))
        .outerjoin(ResultadoProposta, col(ResultadoProposta.submissao_id) == col(Submissao.id))
        .where(Submissao.hackathon_id == hackathon_id)
    )
    if filtro.status is not None:
        consulta = consulta.where(Submissao.status == filtro.status)
    if filtro.tema_id is not None:
        consulta = consulta.where(Submissao.tema_id == filtro.tema_id)
    if filtro.resultado == ResultadoDaProposta.APROVADA:
        consulta = consulta.where(col(ResultadoProposta.aprovada).is_(True))
    elif filtro.resultado == ResultadoDaProposta.REPROVADA:
        consulta = consulta.where(col(ResultadoProposta.aprovada).is_(False))
    elif filtro.resultado == ResultadoDaProposta.SEM_RESULTADO:
        consulta = consulta.where(col(ResultadoProposta.id).is_(None))
    if filtro.avaliacao == AndamentoAvaliacao.SEM_AVALIADORES:
        consulta = consulta.where(designados == 0, Submissao.status == StatusProposta.ENVIADA)
    elif filtro.avaliacao == AndamentoAvaliacao.EM_ANDAMENTO:
        consulta = consulta.where(designados > 0, enviadas < designados)
    elif filtro.avaliacao == AndamentoAvaliacao.CONCLUIDA:
        consulta = consulta.where(designados > 0, enviadas == designados)
    if filtro.busca:
        padrao = _como_like(filtro.busca)
        consulta = consulta.where(
            col(Submissao.titulo).ilike(padrao, escape="\\")
            | col(Equipe.nome).ilike(padrao, escape="\\")
        )
    return consulta


async def listar_propostas(
    db: AsyncSession, hackathon_id: UUID, filtro: FiltroPropostas, limite: int, deslocamento: int
) -> tuple[int, list[Row]]:
    total = await _contar(db, _propostas_da_edicao(select(func.count()), hackathon_id, filtro))
    consulta = (
        _propostas_da_edicao(
            select(
                Submissao.id.label("submissao_id"),
                Submissao.equipe_id,
                Equipe.nome.label("equipe_nome"),
                Submissao.titulo,
                Submissao.status,
                Submissao.tema_id,
                Tema.titulo.label("tema_titulo"),
                Submissao.enviado_em,
                Submissao.atualizado_em,
                _avaliadores_designados().label("avaliadores_designados"),
                _avaliacoes_enviadas().label("avaliacoes_enviadas"),
                ResultadoProposta.aprovada,
            ),
            hackathon_id,
            filtro,
        )
        .outerjoin(Tema, col(Tema.id) == col(Submissao.tema_id))
        .order_by(col(Equipe.nome).nulls_last(), col(Submissao.id))
        .limit(limite)
        .offset(deslocamento)
    )
    return total, list((await db.exec(consulta)).all())


# --- Avaliações ---


@dataclass(frozen=True)
class FiltroAvaliacoes:
    fase: FaseRubrica | None = None
    situacao: SituacaoAvaliacaoNoPainel | None = None
    avaliador_id: UUID | None = None


def _situacao(status_da_avaliacao):
    """Sem avaliação iniciada, a designação está PENDENTE."""
    pendente = SituacaoAvaliacaoNoPainel.PENDENTE.value
    return func.coalesce(cast(status_da_avaliacao, String), pendente)


def _designacoes_cientificas(hackathon_id: UUID):
    return (
        select(
            literal_column(f"'{FaseRubrica.PROPOSTA.value}'").label("fase"),
            col(DesignacaoAvaliacao.id).label("designacao_id"),
            col(Submissao.id).label("submissao_id"),
            col(Equipe.id).label("equipe_id"),
            col(Equipe.nome).label("equipe_nome"),
            col(Submissao.titulo).label("titulo"),
            col(Usuario.id).label("avaliador_id"),
            col(Usuario.nome).label("avaliador_nome"),
            _situacao(Avaliacao.status).label("situacao"),
            col(DesignacaoAvaliacao.atribuido_em).label("atribuido_em"),
            col(Avaliacao.atualizado_em).label("atualizado_em"),
        )
        .select_from(DesignacaoAvaliacao)
        .join(Submissao, col(Submissao.id) == col(DesignacaoAvaliacao.submissao_id))
        .join(Equipe, col(Equipe.id) == col(Submissao.equipe_id))
        .join(Usuario, col(Usuario.id) == col(DesignacaoAvaliacao.avaliador_id))
        .outerjoin(
            Avaliacao,
            and_(
                col(Avaliacao.submissao_id) == col(DesignacaoAvaliacao.submissao_id),
                col(Avaliacao.avaliador_id) == col(DesignacaoAvaliacao.avaliador_id),
            ),
        )
        .where(DesignacaoAvaliacao.hackathon_id == hackathon_id)
    )


def _designacoes_tecnicas(hackathon_id: UUID):
    return (
        select(
            literal_column(f"'{FaseRubrica.PROJETO_FINAL.value}'").label("fase"),
            col(DesignacaoProjetoFinal.id).label("designacao_id"),
            col(Submissao.id).label("submissao_id"),
            col(Equipe.id).label("equipe_id"),
            col(Equipe.nome).label("equipe_nome"),
            col(Submissao.titulo).label("titulo"),
            col(Usuario.id).label("avaliador_id"),
            col(Usuario.nome).label("avaliador_nome"),
            _situacao(AvaliacaoTecnica.status).label("situacao"),
            col(DesignacaoProjetoFinal.atribuido_em).label("atribuido_em"),
            col(AvaliacaoTecnica.atualizado_em).label("atualizado_em"),
        )
        .select_from(DesignacaoProjetoFinal)
        .join(Submissao, col(Submissao.id) == col(DesignacaoProjetoFinal.submissao_id))
        .join(Equipe, col(Equipe.id) == col(Submissao.equipe_id))
        .join(Usuario, col(Usuario.id) == col(DesignacaoProjetoFinal.avaliador_id))
        .outerjoin(
            AvaliacaoTecnica,
            col(AvaliacaoTecnica.designacao_id) == col(DesignacaoProjetoFinal.id),
        )
        .where(
            DesignacaoProjetoFinal.hackathon_id == hackathon_id,
            col(DesignacaoProjetoFinal.removida_em).is_(None),
        )
    )


async def listar_avaliacoes(
    db: AsyncSession,
    hackathon_id: UUID,
    filtro: FiltroAvaliacoes,
    limite: int,
    deslocamento: int,
) -> tuple[int, list[Row]]:
    """Designações das duas fases em uma só lista, paginada no banco. Sem `fase`, a consulta
    junta as duas (UNION ALL); com ela, só a fase pedida é lida."""
    ramos = []
    if filtro.fase in (None, FaseRubrica.PROPOSTA):
        ramos.append(_designacoes_cientificas(hackathon_id))
    if filtro.fase in (None, FaseRubrica.PROJETO_FINAL):
        ramos.append(_designacoes_tecnicas(hackathon_id))
    linhas = (ramos[0] if len(ramos) == 1 else union_all(*ramos)).subquery("designacoes")

    condicoes = []
    if filtro.situacao is not None:
        condicoes.append(linhas.c.situacao == filtro.situacao.value)
    if filtro.avaliador_id is not None:
        condicoes.append(linhas.c.avaliador_id == filtro.avaliador_id)

    total = await _contar(db, select(func.count()).select_from(linhas).where(*condicoes))
    consulta = (
        select(*linhas.c)
        .where(*condicoes)
        .order_by(
            case((linhas.c.fase == FaseRubrica.PROPOSTA.value, 0), else_=1),
            linhas.c.equipe_nome.asc().nulls_last(),
            linhas.c.avaliador_nome.asc().nulls_last(),
            linhas.c.designacao_id,
        )
        .limit(limite)
        .offset(deslocamento)
    )
    return total, list((await db.exec(consulta)).all())
