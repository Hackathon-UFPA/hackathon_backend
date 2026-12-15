"""BE-S6-11: composição da nota final e ranking por trilha (RF50, RF51, RN20, RN26, Q23).

Cada projeto aprovado na homologação (RF31) recebe duas notas de fase: a científica (média
oficial gravada na homologação) e a técnica (média do Comitê Técnico). A nota final pondera as
duas pelos pesos do hackathon, definidos antes da abertura da avaliação. As trilhas vêm da
classificação técnica consolidada (RF49, RN21).

Fórmulas, todas em `Decimal`, com `ROUND_HALF_UP` em duas casas:

- nota de fase = média simples das avaliações completas do comitê (política intra-comitê
  provisória até a Q07), arredondada em duas casas;
- nota final = (científica x peso científico + técnica x peso técnico) / 100, calculada com 50
  dígitos de precisão e arredondada UMA vez, no fim.

Sem nota técnica completa não há nota final nem posição: renormalizar os pesos ou usar uma média
parcial favoreceria quem foi avaliado por menos gente. Desempate (sem posições repetidas): maior
nota técnica, maior nota científica, quem enviou a proposta antes e, por fim, o id.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import StatusHackathon
from app.const.nota_final import CodigoPendenciaNotaFinal
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.nota_final import (
    ClassificacaoTecnica,
    NotasTecnicas,
    ProjetoAprovado,
    TrilhaTecnica,
    existe_avaliacao_iniciada,
    listar_notas_tecnicas,
    listar_projetos_aprovados,
)
from app.controllers.resultado import get_homologacao
from app.exceptions.convite import hackathon_nao_encontrado
from app.exceptions.db import erro_de_integridade_sql
from app.exceptions.nota_final import (
    pesos_nao_configurados,
    pesos_travados,
    publicacao_com_pendencias,
)
from app.models import Hackathon, Usuario
from app.schemas.nota_final import (
    ComposicaoNotaFinalResponse,
    NotaFinalEquipeResponse,
    PendenciaNotaFinalResponse,
    PesosNotaFinalResponse,
    ProjetoRankingResponse,
    RankingResponse,
    TrilhaRankingResponse,
    VisibilidadeNotaFinalResponse,
)
from app.services import auditoria
from app.services.equipe import consultar
from app.services.resultado import media_das_notas
from app.validations.inscricao import como_utc

CASAS = Decimal("0.01")
CEM = Decimal(100)
STATUS_PESOS_TRAVADOS = {StatusHackathon.FINALIZADO, StatusHackathon.CANCELADO}
_PRIMEIRO_ENVIO = datetime.min.replace(tzinfo=UTC)


def arredondar(valor: Decimal) -> Decimal:
    return valor.quantize(CASAS, rounding=ROUND_HALF_UP)


def calcular_nota_final(
    nota_cientifica: Decimal,
    nota_tecnica: Decimal,
    peso_cientifico: Decimal,
    peso_tecnico: Decimal,
) -> Decimal:
    """Média ponderada pelos pesos (em %), arredondada uma única vez."""
    with localcontext() as contexto:
        contexto.prec = 50
        bruta = (nota_cientifica * peso_cientifico + nota_tecnica * peso_tecnico) / CEM
        return arredondar(bruta)


@dataclass
class ProjetoPontuado:
    projeto: ProjetoAprovado
    notas_tecnicas: NotasTecnicas
    nota_tecnica: Decimal | None = None
    nota_final: Decimal | None = None
    posicao: int | None = None

    @property
    def tecnica_completa(self) -> bool:
        tecnicas = self.notas_tecnicas
        return tecnicas.designados > 0 and len(tecnicas.notas) == tecnicas.designados

    @property
    def classificacao(self) -> ClassificacaoTecnica | None:
        return self.notas_tecnicas.classificacao if self.tecnica_completa else None


@dataclass
class Trilha:
    codigo: str
    titulo: str
    projetos: list[ProjetoPontuado]


def _chave_de_posicao(p: ProjetoPontuado) -> tuple:
    # Só roda para quem tem nota final, e portanto nota técnica
    assert p.nota_final is not None and p.nota_tecnica is not None
    enviado_em = p.projeto.enviado_em
    return (
        -p.nota_final,
        -p.nota_tecnica,
        -p.projeto.nota_cientifica,
        enviado_em is None,
        como_utc(enviado_em) if enviado_em else _PRIMEIRO_ENVIO,
        str(p.projeto.submissao_id),
    )


def pontuar_projetos(
    projetos: list[ProjetoAprovado],
    tecnicas: dict[UUID, NotasTecnicas],
    peso_cientifico: Decimal,
    peso_tecnico: Decimal,
) -> list[ProjetoPontuado]:
    pontuados = []
    for projeto in sorted(projetos, key=lambda p: p.submissao_id):
        pontuado = ProjetoPontuado(projeto, tecnicas.get(projeto.submissao_id, NotasTecnicas()))
        if pontuado.tecnica_completa:
            nota_tecnica = media_das_notas(pontuado.notas_tecnicas.notas)
            assert nota_tecnica is not None
            pontuado.nota_tecnica = nota_tecnica
        if pontuado.classificacao is not None and pontuado.nota_tecnica is not None:
            pontuado.nota_final = calcular_nota_final(
                projeto.nota_cientifica, pontuado.nota_tecnica, peso_cientifico, peso_tecnico
            )
        pontuados.append(pontuado)
    return pontuados


def montar_trilhas(projetos: list[ProjetoPontuado]) -> list[Trilha]:
    """Numera os projetos por trilha após a consolidação técnica da edição."""
    por_trilha: dict[str, Trilha] = {}
    for pontuado in projetos:
        classificacao = pontuado.classificacao
        if not isinstance(classificacao, TrilhaTecnica):
            continue
        trilha = por_trilha.setdefault(
            classificacao.codigo, Trilha(classificacao.codigo, classificacao.titulo, [])
        )
        trilha.projetos.append(pontuado)

    trilhas = sorted(por_trilha.values(), key=lambda t: t.codigo)
    if all(p.classificacao is not None for p in projetos):
        for trilha in trilhas:
            trilha.projetos.sort(key=_chave_de_posicao)
            for posicao, pontuado in enumerate(trilha.projetos, start=1):
                pontuado.posicao = posicao
    return trilhas


@dataclass
class RankingConsolidado:
    homologado: bool
    projetos: list[ProjetoPontuado]
    pendencias: list[PendenciaNotaFinalResponse]


async def consolidar_ranking(db: AsyncSession, hackathon: Hackathon) -> RankingConsolidado:
    """Pontua os projetos aprovados e lista as pendências. Também é a base da homologação do
    resultado final (BE-S6-12), que só grava o retrato quando não há nenhuma pendência."""
    pendencias: list[PendenciaNotaFinalResponse] = []
    pesos_ok = (
        hackathon.peso_comite_cientifico is not None and hackathon.peso_comite_tecnico is not None
    )
    if not pesos_ok:
        pendencias.append(
            PendenciaNotaFinalResponse(
                codigo=CodigoPendenciaNotaFinal.PESOS_NAO_CONFIGURADOS,
                mensagem="Os pesos dos comitês ainda não foram definidos para esta edição.",
            )
        )
    homologacao = await get_homologacao(db, hackathon.id)
    if homologacao is None:
        pendencias.append(
            PendenciaNotaFinalResponse(
                codigo=CodigoPendenciaNotaFinal.RESULTADO_NAO_HOMOLOGADO,
                mensagem="Homologue o resultado científico: dele vêm os projetos e a nota.",
            )
        )
    if homologacao is None or not pesos_ok:
        return RankingConsolidado(homologacao is not None, [], pendencias)

    projetos = await listar_projetos_aprovados(db, homologacao.id)
    tecnicas = await listar_notas_tecnicas(db, hackathon.id)
    for projeto in projetos:
        tecnicas.setdefault(
            projeto.submissao_id,
            NotasTecnicas(designados=hackathon.avaliadores_por_projeto_final or 0),
        )
    pontuados = pontuar_projetos(
        projetos,
        tecnicas,
        hackathon.peso_comite_cientifico,
        hackathon.peso_comite_tecnico,
    )
    for pontuado in pontuados:
        if pontuado.classificacao is not None:
            continue
        projeto = pontuado.projeto
        titulo = projeto.titulo or str(projeto.submissao_id)
        if not pontuado.tecnica_completa:
            tecnicas = pontuado.notas_tecnicas
            codigo = CodigoPendenciaNotaFinal.AVALIACAO_TECNICA_PENDENTE
            mensagem = (
                f"O projeto '{titulo}' tem {len(tecnicas.notas)} de "
                f"{tecnicas.designados} avaliação(ões) técnica(s) concluída(s)."
            )
        else:
            codigo = CodigoPendenciaNotaFinal.CLASSIFICACAO_TECNICA_PENDENTE
            mensagem = f"A classificação técnica do projeto '{titulo}' ainda não foi consolidada."
        pendencias.append(
            PendenciaNotaFinalResponse(
                codigo=codigo, mensagem=mensagem, submissao_id=projeto.submissao_id
            )
        )
    return RankingConsolidado(True, pontuados, pendencias)


def _composicao(
    pontuado: ProjetoPontuado, peso_cientifico: Decimal, peso_tecnico: Decimal
) -> ComposicaoNotaFinalResponse:
    return ComposicaoNotaFinalResponse(
        nota_cientifica=pontuado.projeto.nota_cientifica,
        peso_cientifico=peso_cientifico,
        nota_tecnica=pontuado.nota_tecnica,
        peso_tecnico=peso_tecnico,
        avaliacoes_tecnicas=len(pontuado.notas_tecnicas.notas),
        nota_final=pontuado.nota_final,
    )


async def _hackathon_ou_404(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    hackathon = await db.get(Hackathon, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    return hackathon


async def _pesos_estao_travados(db: AsyncSession, hackathon: Hackathon) -> bool:
    return (
        hackathon.status in STATUS_PESOS_TRAVADOS
        or await get_homologacao(db, hackathon.id) is not None
        or await existe_avaliacao_iniciada(db, hackathon.id)
    )


async def _resposta_pesos(db: AsyncSession, hackathon: Hackathon) -> PesosNotaFinalResponse:
    return PesosNotaFinalResponse(
        hackathon_id=hackathon.id,
        peso_comite_cientifico=hackathon.peso_comite_cientifico,
        peso_comite_tecnico=hackathon.peso_comite_tecnico,
        travados=await _pesos_estao_travados(db, hackathon),
    )


async def consultar_pesos(db: AsyncSession, hackathon_id: UUID) -> PesosNotaFinalResponse:
    return await _resposta_pesos(db, await _hackathon_ou_404(db, hackathon_id))


async def configurar_pesos(
    db: AsyncSession,
    hackathon_id: UUID,
    peso_cientifico: Decimal,
    peso_tecnico: Decimal,
    ator: Usuario,
) -> PesosNotaFinalResponse:
    """RN20: os pesos são definidos antes da abertura da avaliação. Com a linha do hackathon
    travada (a mesma da avaliação), nenhuma avaliação nasce no meio da troca. Depois da abertura,
    reenviar os mesmos valores passa (idempotente) e qualquer mudança responde 409."""
    try:
        hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
        if hackathon is None:
            hackathon_nao_encontrado()
        iguais = (
            hackathon.peso_comite_cientifico == peso_cientifico
            and hackathon.peso_comite_tecnico == peso_tecnico
        )
        if not iguais:
            if await _pesos_estao_travados(db, hackathon):
                pesos_travados()
            antes = auditoria.retrato(hackathon, ("peso_comite_cientifico", "peso_comite_tecnico"))
            hackathon.peso_comite_cientifico = peso_cientifico
            hackathon.peso_comite_tecnico = peso_tecnico
            db.add(hackathon)
            auditoria.registrar_alteracao(
                db,
                acao=AcaoAuditoria.PESOS_ALTERADOS,
                ator=ator,
                referencia=ReferenciaAuditoria.EDICAO,
                referencia_id=hackathon.id,
                hackathon_id=hackathon.id,
                antes=antes,
                depois=auditoria.retrato(
                    hackathon, ("peso_comite_cientifico", "peso_comite_tecnico")
                ),
            )
            await db.flush()
        resposta = await _resposta_pesos(db, hackathon)
        await db.commit()  # também solta a trava quando nada mudou
        return resposta
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise


async def consultar_ranking(db: AsyncSession, hackathon_id: UUID) -> RankingResponse:
    """RF50: ranking por trilha com a composição de cada nota. Visão do Organizador: traz as
    médias de cada comitê, nunca a nota nem a identidade de cada avaliador."""
    hackathon = await _hackathon_ou_404(db, hackathon_id)
    consolidado = await consolidar_ranking(db, hackathon)
    peso_c, peso_t = hackathon.peso_comite_cientifico, hackathon.peso_comite_tecnico

    def projeto_response(pontuado: ProjetoPontuado) -> ProjetoRankingResponse:
        projeto = pontuado.projeto
        return ProjetoRankingResponse(
            submissao_id=projeto.submissao_id,
            equipe_id=projeto.equipe_id,
            equipe_nome=projeto.equipe_nome,
            titulo=projeto.titulo,
            tema_id=projeto.tema_id,
            tema_titulo=projeto.tema_titulo,
            posicao=pontuado.posicao,
            composicao=_composicao(pontuado, peso_c, peso_t),
        )

    pode_liberar = not consolidado.pendencias
    return RankingResponse(
        hackathon_id=hackathon.id,
        peso_comite_cientifico=peso_c,
        peso_comite_tecnico=peso_t,
        homologado=consolidado.homologado,
        pode_liberar_para_equipes=pode_liberar,
        visivel_para_equipes=pode_liberar and hackathon.nota_final_visivel_equipes,
        pendencias=consolidado.pendencias,
        trilhas=[
            TrilhaRankingResponse(
                codigo=trilha.codigo,
                titulo=trilha.titulo,
                projetos=[projeto_response(p) for p in trilha.projetos],
            )
            for trilha in montar_trilhas(consolidado.projetos)
        ],
        projetos_pendentes=[
            projeto_response(p) for p in consolidado.projetos if p.classificacao is None
        ],
        projetos_nao_aprovados=[
            projeto_response(p) for p in consolidado.projetos if p.classificacao == "NAO_APROVADO"
        ],
    )


async def definir_visibilidade(
    db: AsyncSession, hackathon_id: UUID, visivel: bool, ator: Usuario
) -> VisibilidadeNotaFinalResponse:
    """RN26: liberar a nota para as equipes exige pesos e nenhuma pendência, para ninguém ver
    uma nota provisória. Ocultar de novo vale a qualquer momento."""
    try:
        hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
        if hackathon is None:
            hackathon_nao_encontrado()
        if visivel:
            if hackathon.peso_comite_cientifico is None or hackathon.peso_comite_tecnico is None:
                pesos_nao_configurados()
            consolidado = await consolidar_ranking(db, hackathon)
            if consolidado.pendencias:
                publicacao_com_pendencias(len(consolidado.pendencias))
        auditoria.registrar_alteracao(
            db,
            acao=AcaoAuditoria.VISIBILIDADE_DA_NOTA_ALTERADA,
            ator=ator,
            referencia=ReferenciaAuditoria.EDICAO,
            referencia_id=hackathon.id,
            hackathon_id=hackathon.id,
            antes=auditoria.retrato(hackathon, ("nota_final_visivel_equipes",)),
            depois={"nota_final_visivel_equipes": visivel},
        )
        hackathon.nota_final_visivel_equipes = visivel
        db.add(hackathon)
        await db.commit()
        return VisibilidadeNotaFinalResponse(
            hackathon_id=hackathon.id, visivel_para_equipes=visivel
        )
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise


async def consultar_nota_final_da_equipe(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID
) -> NotaFinalEquipeResponse:
    """RN26: integrante (e DEV) vê só a composição da PRÓPRIA nota, sem posição, sem trilha dos
    outros e sem dado de avaliador. Antes da liberação, ou com a nota ainda incompleta, responde
    200 com `visivel = false` e nada além disso."""
    equipe = await consultar(db, usuario, equipe_id)
    oculta = NotaFinalEquipeResponse(
        equipe_id=equipe.id, hackathon_id=equipe.hackathon_id, visivel=False
    )
    hackathon = await _hackathon_ou_404(db, equipe.hackathon_id)
    if not hackathon.nota_final_visivel_equipes:
        return oculta
    consolidado = await consolidar_ranking(db, hackathon)
    if consolidado.pendencias:
        return oculta
    for pontuado in consolidado.projetos:
        if pontuado.projeto.equipe_id != equipe.id or pontuado.nota_final is None:
            continue
        return NotaFinalEquipeResponse(
            equipe_id=equipe.id,
            hackathon_id=equipe.hackathon_id,
            visivel=True,
            submissao_id=pontuado.projeto.submissao_id,
            titulo=pontuado.projeto.titulo,
            composicao=_composicao(
                pontuado, hackathon.peso_comite_cientifico, hackathon.peso_comite_tecnico
            ),
        )
    return oculta
