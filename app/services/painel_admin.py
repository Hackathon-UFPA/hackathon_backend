"""Painel administrativo da edição (BE-S7-04, RF58, RF59): indicadores agregados e listas
filtráveis, somente leitura.

Cada número vem de uma consulta agrupada no banco e a quantidade de consultas do resumo não
depende do volume de dados. O resumo não é uma fotografia única: cada consulta lê o banco no
momento dela, e a edição pode mudar entre uma e outra. `gerado_em` marca o início da leitura."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Row
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import (
    CategoriaEquipe,
    FaseRubrica,
    PapelUsuario,
    SituacaoEquipe,
    StatusProposta,
)
from app.controllers import painel_admin as controller
from app.controllers.equipe import contar_por_situacao, get_hackathon_by_id
from app.controllers.resultado import get_homologacao
from app.controllers.resultado_final import get_homologacao_final
from app.exceptions.convite import hackathon_nao_encontrado
from app.models import Hackathon
from app.schemas.painel_admin import (
    AndamentoAvaliacao,
    AvaliacaoNaLista,
    AvaliacoesDaFase,
    AvaliacoesDoPainelResponse,
    AvaliacoesNoPainel,
    ContagemDePropostas,
    ContasDoPerfil,
    EdicaoNoPainel,
    EquipeNaLista,
    EquipesDoPainelResponse,
    EquipesNoPainel,
    PainelAdminResponse,
    PendenciasNoPainel,
    PropostaDaEquipe,
    PropostaNaLista,
    PropostasDoPainelResponse,
    PropostasNoPainel,
    ResultadoCientificoNoPainel,
    ResultadoDaProposta,
    ResultadoFinalNoPainel,
    ResultadosNoPainel,
    SituacaoAvaliacaoNoPainel,
    SubmissoesFinaisNoPainel,
    TemaNoPainel,
    UsuariosNoPainel,
)
from app.services.conteudo import agora_utc

# Perfis que não pertencem a organização: ficam fora da contagem da equipe interna.
PERFIS_SEM_ORGANIZACAO = (PapelUsuario.PARTICIPANTE, PapelUsuario.DEV)


async def _edicao(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    hackathon = await get_hackathon_by_id(db, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    return hackathon


def _por_valor[T: StrEnum](tipo: type[T], contagem: dict[T, int]) -> dict[T, int]:
    """Todos os valores do enum, com zero nos ausentes: o formato não depende dos dados."""
    return {valor: contagem.get(valor, 0) for valor in tipo}


# --- Resumo da edição ---


@dataclass
class _Contagem:
    rascunhos: int = 0
    enviadas: int = 0

    def somar(self, status: StatusProposta, total: int) -> None:
        if status == StatusProposta.RASCUNHO:
            self.rascunhos += total
        else:
            self.enviadas += total

    def como_schema(self) -> ContagemDePropostas:
        return ContagemDePropostas(
            rascunhos=self.rascunhos,
            enviadas=self.enviadas,
            total=self.rascunhos + self.enviadas,
        )


async def _usuarios(db: AsyncSession, hackathon: Hackathon) -> UsuariosNoPainel:
    participantes, pendentes = await controller.contar_participantes(db, hackathon.id)
    contas = await controller.contar_contas_da_organizacao(db, hackathon.organizacao_id)
    return UsuariosNoPainel(
        participantes=participantes,
        participantes_com_conta_pendente=pendentes,
        equipe_interna={
            papel: ContasDoPerfil(
                ativas=contas.get(papel, (0, 0))[0], desativadas=contas.get(papel, (0, 0))[1]
            )
            for papel in PapelUsuario
            if papel not in PERFIS_SEM_ORGANIZACAO
        },
    )


async def _equipes(db: AsyncSession, hackathon_id: UUID) -> EquipesNoPainel:
    por_situacao = _por_valor(SituacaoEquipe, await contar_por_situacao(db, hackathon_id))
    por_categoria = _por_valor(
        CategoriaEquipe, await controller.contar_equipes_por_categoria(db, hackathon_id)
    )
    return EquipesNoPainel(
        total=sum(por_situacao.values()), por_situacao=por_situacao, por_categoria=por_categoria
    )


async def _propostas(db: AsyncSession, hackathon_id: UUID) -> PropostasNoPainel:
    por_tema = {
        tema_id: (titulo, ativo, _Contagem())
        for tema_id, titulo, ativo in await controller.listar_temas(db, hackathon_id)
    }
    sem_tema = _Contagem()
    geral = _Contagem()
    for tema_id, status, total in await controller.contar_propostas_por_tema(db, hackathon_id):
        geral.somar(status, total)
        # Sem tema, ou com um tema que não é da edição: não há linha própria para ele.
        (por_tema[tema_id][2] if tema_id in por_tema else sem_tema).somar(status, total)
    temas = [
        TemaNoPainel(
            tema_id=tema_id, titulo=titulo, ativo=ativo, **contagem.como_schema().model_dump()
        )
        for tema_id, (titulo, ativo, contagem) in por_tema.items()
    ]
    temas.sort(key=lambda tema: (-tema.total, tema.titulo))
    return PropostasNoPainel(
        **geral.como_schema().model_dump(), por_tema=temas, sem_tema=sem_tema.como_schema()
    )


def _fase(designacoes: int, rascunhos: int, enviadas: int) -> AvaliacoesDaFase:
    return AvaliacoesDaFase(
        designacoes=designacoes,
        pendentes=designacoes - rascunhos - enviadas,
        rascunhos=rascunhos,
        enviadas=enviadas,
    )


async def _avaliacoes(db: AsyncSession, hackathon_id: UUID) -> AvaliacoesNoPainel:
    return AvaliacoesNoPainel(
        cientifica=_fase(*await controller.contar_avaliacoes_cientificas(db, hackathon_id)),
        tecnica=_fase(*await controller.contar_avaliacoes_tecnicas(db, hackathon_id)),
    )


async def _resultados(db: AsyncSession, hackathon_id: UUID) -> ResultadosNoPainel:
    cientifico = await get_homologacao(db, hackathon_id)
    final = await get_homologacao_final(db, hackathon_id)
    return ResultadosNoPainel(
        cientifico=(
            ResultadoCientificoNoPainel(
                homologado_em=cientifico.homologado_em,
                total_propostas=cientifico.total_propostas,
                total_aprovadas=cientifico.total_aprovadas,
            )
            if cientifico
            else None
        ),
        final=(
            ResultadoFinalNoPainel(
                homologado_em=final.homologado_em,
                total_projetos=final.total_projetos,
                total_classificados=final.total_classificados,
                total_nao_aprovados=final.total_nao_aprovados,
            )
            if final
            else None
        ),
        finalistas=await controller.contar_finalistas(db, hackathon_id),
    )


async def painel(db: AsyncSession, hackathon_id: UUID) -> PainelAdminResponse:
    """RF58, RF59. Edição inexistente responde 404."""
    gerado_em = agora_utc()
    hackathon = await _edicao(db, hackathon_id)
    equipes = await _equipes(db, hackathon_id)
    avaliacoes = await _avaliacoes(db, hackathon_id)
    enviadas_finais, fixadas = await controller.contar_submissoes_finais(db, hackathon_id)
    return PainelAdminResponse(
        edicao=EdicaoNoPainel(id=hackathon.id, nome=hackathon.nome, status=hackathon.status),
        gerado_em=gerado_em,
        usuarios=await _usuarios(db, hackathon),
        equipes=equipes,
        propostas=await _propostas(db, hackathon_id),
        avaliacoes=avaliacoes,
        submissoes_finais=SubmissoesFinaisNoPainel(
            enviadas=enviadas_finais, fixadas_para_avaliacao=fixadas
        ),
        resultados=await _resultados(db, hackathon_id),
        pendencias=PendenciasNoPainel(
            comprovantes_pendentes=await controller.contar_comprovantes_pendentes(db, hackathon_id),
            equipes_aguardando_homologacao=equipes.por_situacao[
                SituacaoEquipe.AGUARDANDO_HOMOLOGACAO
            ],
            propostas_sem_avaliadores=await controller.contar_propostas_sem_avaliadores(
                db, hackathon_id
            ),
            avaliacoes_cientificas_nao_enviadas=(
                avaliacoes.cientifica.pendentes + avaliacoes.cientifica.rascunhos
            ),
            avaliacoes_tecnicas_nao_enviadas=(
                avaliacoes.tecnica.pendentes + avaliacoes.tecnica.rascunhos
            ),
            projetos_finais_sem_submissao=await controller.contar_projetos_finais_sem_submissao(
                db, hackathon_id
            ),
            solicitacoes_dados_abertas=await controller.contar_solicitacoes_abertas(
                db, hackathon_id
            ),
        ),
    )


# --- Listas filtráveis ---


def _proposta_da_equipe(status: StatusProposta | None) -> PropostaDaEquipe:
    return PropostaDaEquipe.SEM_PROPOSTA if status is None else PropostaDaEquipe(status.value)


def _equipe_na_lista(linha: Row) -> EquipeNaLista:
    return EquipeNaLista(
        equipe_id=linha.equipe_id,
        nome=linha.nome,
        categoria=linha.categoria,
        situacao=linha.situacao,
        integrantes=linha.integrantes,
        proposta=_proposta_da_equipe(linha.proposta_status),
        tema_id=linha.tema_id,
        tema_titulo=linha.tema_titulo,
        inscricao_concluida_em=linha.inscricao_concluida_em,
        homologada_em=linha.homologada_em,
        criado_em=linha.criado_em,
    )


async def listar_equipes(
    db: AsyncSession,
    hackathon_id: UUID,
    filtro: controller.FiltroEquipes,
    limite: int,
    deslocamento: int,
) -> EquipesDoPainelResponse:
    await _edicao(db, hackathon_id)
    total, linhas = await controller.listar_equipes(db, hackathon_id, filtro, limite, deslocamento)
    return EquipesDoPainelResponse(
        total=total,
        limite=limite,
        deslocamento=deslocamento,
        itens=[_equipe_na_lista(linha) for linha in linhas],
    )


def _andamento(status: StatusProposta, designados: int, enviadas: int) -> AndamentoAvaliacao | None:
    if designados == 0:
        return AndamentoAvaliacao.SEM_AVALIADORES if status == StatusProposta.ENVIADA else None
    if enviadas == designados:
        return AndamentoAvaliacao.CONCLUIDA
    return AndamentoAvaliacao.EM_ANDAMENTO


def _resultado(aprovada: bool | None) -> ResultadoDaProposta:
    if aprovada is None:
        return ResultadoDaProposta.SEM_RESULTADO
    return ResultadoDaProposta.APROVADA if aprovada else ResultadoDaProposta.REPROVADA


def _proposta_na_lista(linha: Row) -> PropostaNaLista:
    return PropostaNaLista(
        submissao_id=linha.submissao_id,
        equipe_id=linha.equipe_id,
        equipe_nome=linha.equipe_nome,
        titulo=linha.titulo,
        status=linha.status,
        tema_id=linha.tema_id,
        tema_titulo=linha.tema_titulo,
        enviado_em=linha.enviado_em,
        atualizado_em=linha.atualizado_em,
        avaliadores_designados=linha.avaliadores_designados,
        avaliacoes_enviadas=linha.avaliacoes_enviadas,
        avaliacao=_andamento(linha.status, linha.avaliadores_designados, linha.avaliacoes_enviadas),
        resultado=_resultado(linha.aprovada),
    )


async def listar_propostas(
    db: AsyncSession,
    hackathon_id: UUID,
    filtro: controller.FiltroPropostas,
    limite: int,
    deslocamento: int,
) -> PropostasDoPainelResponse:
    await _edicao(db, hackathon_id)
    total, linhas = await controller.listar_propostas(
        db, hackathon_id, filtro, limite, deslocamento
    )
    return PropostasDoPainelResponse(
        total=total,
        limite=limite,
        deslocamento=deslocamento,
        itens=[_proposta_na_lista(linha) for linha in linhas],
    )


def _avaliacao_na_lista(linha: Row) -> AvaliacaoNaLista:
    return AvaliacaoNaLista(
        fase=FaseRubrica(linha.fase),
        designacao_id=linha.designacao_id,
        submissao_id=linha.submissao_id,
        equipe_id=linha.equipe_id,
        equipe_nome=linha.equipe_nome,
        titulo=linha.titulo,
        avaliador_id=linha.avaliador_id,
        avaliador_nome=linha.avaliador_nome,
        situacao=SituacaoAvaliacaoNoPainel(linha.situacao),
        atribuido_em=linha.atribuido_em,
        atualizado_em=linha.atualizado_em,
    )


async def listar_avaliacoes(
    db: AsyncSession,
    hackathon_id: UUID,
    filtro: controller.FiltroAvaliacoes,
    limite: int,
    deslocamento: int,
) -> AvaliacoesDoPainelResponse:
    await _edicao(db, hackathon_id)
    total, linhas = await controller.listar_avaliacoes(
        db, hackathon_id, filtro, limite, deslocamento
    )
    return AvaliacoesDoPainelResponse(
        total=total,
        limite=limite,
        deslocamento=deslocamento,
        itens=[_avaliacao_na_lista(linha) for linha in linhas],
    )
