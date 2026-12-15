"""BE-S6-12: homologação do resultado técnico definitivo e divulgação (RF52, RF53, RN14, RN20,
RN22, RN26).

O Organizador homologa o ranking da BE-S6-11 quando todas as avaliações técnicas elegíveis
estiverem concluídas e consolidadas. A homologação grava um retrato imutável (pesos, notas,
trilha, posição e pareceres anônimos) e, na mesma transação, avisa cada integrante na central
de notificações. Se o aviso falhar, nada é gravado. Antes dela nada do resultado final é
divulgado; depois:

- a equipe vê, no painel privado, a própria situação, trilha, nota e os pareceres técnicos;
- a lista pública traz só os projetos classificados por trilha, sem notas nem pareceres;
- designações, conflitos e avaliações técnicas da edição ficam bloqueados.
"""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import SituacaoResultadoFinal, StatusHackathon
from app.const.resultado_final import CodigoPendenciaResultadoFinal
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.resultado import get_homologacao, get_nome_usuario
from app.controllers.resultado_final import (
    adicionar_homologacao_final,
    get_homologacao_final,
    get_resultado_final_da_equipe,
    listar_classificados,
    listar_resultados_finais,
)
from app.exceptions.convite import hackathon_nao_encontrado
from app.exceptions.db import erro_de_integridade_sql
from app.exceptions.resultado_final import (
    resultado_final_com_pendencias,
    resultado_final_da_equipe_nao_encontrado,
    resultado_final_ja_homologado,
)
from app.models import Hackathon, HomologacaoResultadoFinal, ResultadoProjetoFinal, Usuario
from app.schemas.nota_final import ComposicaoNotaFinalResponse
from app.schemas.resultado_final import (
    ParecerTecnicoResponse,
    PendenciaResultadoFinalResponse,
    ProjetoClassificadoPublicoResponse,
    ResultadoFinalEquipeResponse,
    ResultadoFinalPublicoResponse,
    ResultadoFinalResponse,
    ResultadoProjetoFinalResponse,
    TrilhaPublicaResponse,
)
from app.services import auditoria
from app.services.equipe import consultar
from app.services.nota_final import (
    ProjetoPontuado,
    TrilhaTecnica,
    consolidar_ranking,
    montar_trilhas,
)
from app.services.notificacao import criar_notificacoes_do_resultado_final


async def _hackathon_ou_404(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    hackathon = await db.get(Hackathon, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    return hackathon


def _situacao(pontuado: ProjetoPontuado) -> SituacaoResultadoFinal | None:
    classificacao = pontuado.classificacao
    if isinstance(classificacao, TrilhaTecnica):
        return SituacaoResultadoFinal.CLASSIFICADO
    if classificacao == "NAO_APROVADO":
        return SituacaoResultadoFinal.NAO_APROVADO
    return None


async def _consolidar(
    db: AsyncSession, hackathon: Hackathon
) -> tuple[list[ProjetoPontuado], list[PendenciaResultadoFinalResponse]]:
    """Ranking da BE-S6-11 com posições e as pendências que impedem homologar."""
    consolidado = await consolidar_ranking(db, hackathon)
    pendencias = [
        PendenciaResultadoFinalResponse(
            codigo=CodigoPendenciaResultadoFinal(p.codigo.value),
            mensagem=p.mensagem,
            submissao_id=p.submissao_id,
        )
        for p in consolidado.pendencias
    ]
    if consolidado.homologado and not consolidado.projetos and not pendencias:
        pendencias.append(
            PendenciaResultadoFinalResponse(
                codigo=CodigoPendenciaResultadoFinal.SEM_PROJETOS,
                mensagem="Nenhuma proposta foi aprovada no resultado científico.",
            )
        )
    if hackathon.status == StatusHackathon.CANCELADO:
        pendencias.append(
            PendenciaResultadoFinalResponse(
                codigo=CodigoPendenciaResultadoFinal.HACKATHON_CANCELADO,
                mensagem="O hackathon foi cancelado: não há resultado final a homologar.",
            )
        )
    # Numera as trilhas (só posiciona quando a edição inteira está consolidada)
    montar_trilhas(consolidado.projetos)
    return consolidado.projetos, pendencias


def _ordem(pontuado: ProjetoPontuado) -> tuple:
    trilha = pontuado.classificacao
    codigo = trilha.codigo if isinstance(trilha, TrilhaTecnica) else None
    return (
        _situacao(pontuado) is None,
        codigo is None,
        codigo or "",
        pontuado.posicao or 0,
        str(pontuado.projeto.submissao_id),
    )


def _composicao_do_retrato(
    resultado: ResultadoProjetoFinal, homologacao: HomologacaoResultadoFinal
) -> ComposicaoNotaFinalResponse:
    return ComposicaoNotaFinalResponse(
        nota_cientifica=resultado.nota_cientifica,
        peso_cientifico=homologacao.peso_comite_cientifico,
        nota_tecnica=resultado.nota_tecnica,
        peso_tecnico=homologacao.peso_comite_tecnico,
        avaliacoes_tecnicas=resultado.avaliacoes_tecnicas,
        nota_final=resultado.nota_final,
    )


async def _resposta_homologada(
    db: AsyncSession, hackathon: Hackathon, homologacao: HomologacaoResultadoFinal
) -> ResultadoFinalResponse:
    resultados = await listar_resultados_finais(db, homologacao.id)
    return ResultadoFinalResponse(
        hackathon_id=hackathon.id,
        homologado=True,
        homologado_em=homologacao.homologado_em,
        homologado_por=homologacao.homologado_por,
        homologado_por_nome=await get_nome_usuario(db, homologacao.homologado_por),
        divulgar_posicoes=homologacao.divulgar_posicoes,
        pode_homologar=False,
        pendencias=[],
        peso_comite_cientifico=homologacao.peso_comite_cientifico,
        peso_comite_tecnico=homologacao.peso_comite_tecnico,
        total_projetos=homologacao.total_projetos,
        total_classificados=homologacao.total_classificados,
        total_nao_aprovados=homologacao.total_nao_aprovados,
        total_notificacoes=homologacao.total_notificacoes,
        projetos=[
            ResultadoProjetoFinalResponse(
                submissao_id=r.submissao_id,
                equipe_id=r.equipe_id,
                equipe_nome=r.equipe_nome,
                titulo=r.titulo,
                tema_titulo=r.tema_titulo,
                situacao=r.situacao,
                trilha_codigo=r.trilha_codigo,
                trilha_titulo=r.trilha_titulo,
                posicao=r.posicao,
                composicao=_composicao_do_retrato(r, homologacao),
            )
            for r in resultados
        ],
    )


async def consultar_resultado_final(db: AsyncSession, hackathon_id: UUID) -> ResultadoFinalResponse:
    """Antes da homologação, a prévia calculada na hora com as pendências; depois, o retrato."""
    hackathon = await _hackathon_ou_404(db, hackathon_id)
    homologacao = await get_homologacao_final(db, hackathon.id)
    if homologacao is not None:
        return await _resposta_homologada(db, hackathon, homologacao)

    projetos, pendencias = await _consolidar(db, hackathon)
    peso_c, peso_t = hackathon.peso_comite_cientifico, hackathon.peso_comite_tecnico
    situacoes = [_situacao(p) for p in projetos]
    return ResultadoFinalResponse(
        hackathon_id=hackathon.id,
        homologado=False,
        pode_homologar=not pendencias,
        pendencias=pendencias,
        peso_comite_cientifico=peso_c,
        peso_comite_tecnico=peso_t,
        total_projetos=len(projetos),
        total_classificados=situacoes.count(SituacaoResultadoFinal.CLASSIFICADO),
        total_nao_aprovados=situacoes.count(SituacaoResultadoFinal.NAO_APROVADO),
        projetos=[
            ResultadoProjetoFinalResponse(
                submissao_id=p.projeto.submissao_id,
                equipe_id=p.projeto.equipe_id,
                equipe_nome=p.projeto.equipe_nome,
                titulo=p.projeto.titulo,
                tema_titulo=p.projeto.tema_titulo,
                situacao=_situacao(p),
                trilha_codigo=p.classificacao.codigo
                if isinstance(p.classificacao, TrilhaTecnica)
                else None,
                trilha_titulo=p.classificacao.titulo
                if isinstance(p.classificacao, TrilhaTecnica)
                else None,
                posicao=p.posicao,
                composicao=ComposicaoNotaFinalResponse(
                    nota_cientifica=p.projeto.nota_cientifica,
                    peso_cientifico=peso_c,
                    nota_tecnica=p.nota_tecnica,
                    peso_tecnico=peso_t,
                    avaliacoes_tecnicas=len(p.notas_tecnicas.notas),
                    nota_final=p.nota_final,
                ),
            )
            for p in sorted(projetos, key=_ordem)
        ],
    )


def _retrato(
    homologacao: HomologacaoResultadoFinal, hackathon: Hackathon, pontuado: ProjetoPontuado
) -> ResultadoProjetoFinal:
    projeto = pontuado.projeto
    trilha = pontuado.classificacao
    classificado = isinstance(trilha, TrilhaTecnica)
    # Sem pendências, todo projeto tem nota técnica, nota final e classificação consolidada
    assert pontuado.nota_tecnica is not None and pontuado.nota_final is not None
    return ResultadoProjetoFinal(
        homologacao_id=homologacao.id,
        hackathon_id=hackathon.id,
        submissao_id=projeto.submissao_id,
        equipe_id=projeto.equipe_id,
        equipe_nome=projeto.equipe_nome,
        titulo=projeto.titulo,
        tema_titulo=projeto.tema_titulo,
        situacao=_situacao(pontuado),
        trilha_codigo=trilha.codigo if classificado else None,
        trilha_titulo=trilha.titulo if classificado else None,
        posicao=pontuado.posicao if classificado else None,
        nota_cientifica=projeto.nota_cientifica,
        nota_tecnica=pontuado.nota_tecnica,
        nota_final=pontuado.nota_final,
        avaliacoes_tecnicas=len(pontuado.notas_tecnicas.notas),
        pareceres=[
            {"parecer": p.parecer, "classificacao": p.classificacao.value}
            for p in pontuado.notas_tecnicas.pareceres
        ],
    )


async def homologar_resultado_final(
    db: AsyncSession, organizador: Usuario, hackathon_id: UUID, divulgar_posicoes: bool
) -> ResultadoFinalResponse:
    """Oficializa o resultado final. Exige o ranking sem nenhuma pendência; depois disso o
    resultado, as designações e as avaliações técnicas da edição ficam bloqueados."""
    try:
        # Mesma trava da distribuição, da substituição e da avaliação técnica: nenhuma
        # designação ou avaliação muda no meio da homologação.
        hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
        if hackathon is None:
            hackathon_nao_encontrado()
        if await get_homologacao_final(db, hackathon.id) is not None:
            resultado_final_ja_homologado()
        projetos, pendencias = await _consolidar(db, hackathon)
        if pendencias:
            resultado_final_com_pendencias(len(pendencias))
        homologacao_cientifica = await get_homologacao(db, hackathon.id)
        assert homologacao_cientifica is not None  # sem ela haveria pendência

        situacoes = [_situacao(p) for p in projetos]
        homologacao = HomologacaoResultadoFinal(
            hackathon_id=hackathon.id,
            homologacao_cientifica_id=homologacao_cientifica.id,
            homologado_por=organizador.id,
            peso_comite_cientifico=hackathon.peso_comite_cientifico,
            peso_comite_tecnico=hackathon.peso_comite_tecnico,
            divulgar_posicoes=divulgar_posicoes,
            total_projetos=len(projetos),
            total_classificados=situacoes.count(SituacaoResultadoFinal.CLASSIFICADO),
            total_nao_aprovados=situacoes.count(SituacaoResultadoFinal.NAO_APROVADO),
            total_notificacoes=0,
        )
        resultados = [_retrato(homologacao, hackathon, p) for p in sorted(projetos, key=_ordem)]
        # Na mesma transação e sem savepoint: se o aviso falhar, a homologação não vale. O total
        # entra antes do INSERT, porque a homologação gravada não aceita UPDATE.
        homologacao.total_notificacoes = await criar_notificacoes_do_resultado_final(
            db, resultados, divulgar_posicoes=divulgar_posicoes
        )
        await adicionar_homologacao_final(db, homologacao, resultados)
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.RESULTADO_FINAL_HOMOLOGADO,
            ator=organizador,
            referencia=ReferenciaAuditoria.RESULTADO,
            referencia_id=homologacao.id,
            hackathon_id=hackathon.id,
            depois=auditoria.retrato(
                homologacao,
                (
                    "total_projetos",
                    "total_classificados",
                    "total_nao_aprovados",
                    "divulgar_posicoes",
                    "peso_comite_cientifico",
                    "peso_comite_tecnico",
                ),
            ),
        )
        await db.refresh(homologacao)
        resposta = await _resposta_homologada(db, hackathon, homologacao)
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise
    return resposta


async def exigir_resultado_final_aberto(db: AsyncSession, hackathon_id: UUID) -> None:
    """Chamado com o hackathon travado: depois da homologação definitiva nada da avaliação
    técnica muda (designações, conflitos, substituições e avaliações)."""
    if await get_homologacao_final(db, hackathon_id) is not None:
        resultado_final_ja_homologado()


async def consultar_resultado_final_publico(
    db: AsyncSession, hackathon_id: UUID
) -> ResultadoFinalPublicoResponse:
    """Público: antes da homologação, `divulgado = false` e nenhuma trilha. Depois, só os
    projetos classificados por trilha, sem notas nem pareceres (RN26). A posição aparece só
    se o Organizador autorizou; sem ela, a ordem é alfabética pela equipe."""
    hackathon = await _hackathon_ou_404(db, hackathon_id)
    homologacao = await get_homologacao_final(db, hackathon.id)
    if homologacao is None:
        return ResultadoFinalPublicoResponse(
            hackathon_id=hackathon.id, hackathon_nome=hackathon.nome, divulgado=False, trilhas=[]
        )
    trilhas: dict[str, TrilhaPublicaResponse] = {}
    for resultado in await listar_classificados(db, homologacao.id):
        assert resultado.trilha_codigo is not None and resultado.trilha_titulo is not None
        trilha = trilhas.setdefault(
            resultado.trilha_codigo,
            TrilhaPublicaResponse(
                codigo=resultado.trilha_codigo, titulo=resultado.trilha_titulo, projetos=[]
            ),
        )
        trilha.projetos.append(
            ProjetoClassificadoPublicoResponse(
                submissao_id=resultado.submissao_id,
                equipe=resultado.equipe_nome,
                titulo=resultado.titulo,
                tema=resultado.tema_titulo,
                posicao=resultado.posicao if homologacao.divulgar_posicoes else None,
            )
        )
    if not homologacao.divulgar_posicoes:
        for trilha in trilhas.values():
            trilha.projetos.sort(key=lambda p: (p.equipe is None, p.equipe or "", p.submissao_id))
    return ResultadoFinalPublicoResponse(
        hackathon_id=hackathon.id,
        hackathon_nome=hackathon.nome,
        divulgado=True,
        divulgado_em=homologacao.homologado_em,
        posicoes_divulgadas=homologacao.divulgar_posicoes,
        trilhas=list(trilhas.values()),
    )


async def consultar_resultado_final_da_equipe(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID
) -> ResultadoFinalEquipeResponse:
    """Painel privado (RN26): só integrantes (e DEV). Antes da homologação, `divulgado = false`
    e nenhum dado de avaliação. Depois, a situação, a trilha, a composição da própria nota e
    os pareceres técnicos sem identificar os avaliadores."""
    equipe = await consultar(db, usuario, equipe_id)
    homologacao = await get_homologacao_final(db, equipe.hackathon_id)
    if homologacao is None:
        return ResultadoFinalEquipeResponse(
            equipe_id=equipe.id, hackathon_id=equipe.hackathon_id, divulgado=False
        )
    resultado = await get_resultado_final_da_equipe(db, homologacao.id, equipe.id)
    if resultado is None:
        resultado_final_da_equipe_nao_encontrado()
    return ResultadoFinalEquipeResponse(
        equipe_id=equipe.id,
        hackathon_id=equipe.hackathon_id,
        divulgado=True,
        divulgado_em=homologacao.homologado_em,
        submissao_id=resultado.submissao_id,
        titulo=resultado.titulo,
        situacao=resultado.situacao,
        trilha_codigo=resultado.trilha_codigo,
        trilha_titulo=resultado.trilha_titulo,
        posicao=resultado.posicao if homologacao.divulgar_posicoes else None,
        composicao=_composicao_do_retrato(resultado, homologacao),
        pareceres=[ParecerTecnicoResponse.model_validate(p) for p in resultado.pareceres],
    )
