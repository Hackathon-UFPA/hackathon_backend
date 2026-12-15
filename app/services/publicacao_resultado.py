"""Publicação dos vencedores e do resultado final para o público (BE-S7-03).

A fonte é só o que já foi decidido e não muda mais: o retrato do resultado final homologado
(BE-S6-12), a seleção de finalistas (BE-S7-01) e a premiação aprovada (BE-S7-02). A publicação
grava um retrato próprio, único e imutável, e só ele é exposto ao público.
"""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import FormatoApresentacaoFinalista, StatusHackathon
from app.const.publicacao_resultado import CodigoPendenciaPublicacao
from app.controllers.equipe import get_hackathon_by_id
from app.controllers.finalista import get_selecao, listar_finalistas, listar_trilhas
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.premiacao import get_decisao, listar_atribuicoes, listar_premios
from app.controllers.publicacao_resultado import adicionar_publicacao, get_publicacao
from app.controllers.resultado_final import get_homologacao_final, listar_resultados_finais
from app.exceptions.convite import hackathon_nao_encontrado
from app.models import (
    DecisaoPremiacao,
    Hackathon,
    HomologacaoResultadoFinal,
    PublicacaoResultado,
    SelecaoFinalistas,
    Usuario,
)
from app.schemas.publicacao_resultado import (
    ConteudoPublicacaoResponse,
    FinalistaPublicoResponse,
    PendenciaPublicacaoResponse,
    PremioPublicoResponse,
    PublicacaoAdminResponse,
    ResultadosPublicosResponse,
    TrilhaPublicadaResponse,
    VencedorPublicoResponse,
)
from app.services import auditoria
from app.services.conteudo import cronograma_da_edicao, edicao_publica

MENSAGENS = {
    CodigoPendenciaPublicacao.EDICAO_EM_RASCUNHO: (
        "A edição ainda está em rascunho e não aparece nas páginas públicas."
    ),
    CodigoPendenciaPublicacao.HACKATHON_CANCELADO: "A edição foi cancelada.",
    CodigoPendenciaPublicacao.RESULTADO_FINAL_NAO_HOMOLOGADO: (
        "Homologue o resultado final antes de publicar."
    ),
    CodigoPendenciaPublicacao.FINALISTAS_NAO_SELECIONADOS: (
        "Conclua a seleção de finalistas antes de publicar."
    ),
    CodigoPendenciaPublicacao.PREMIACAO_NAO_APROVADA: (
        "Aprove a premiação da edição antes de publicar."
    ),
}


class _Fontes:
    """As decisões que alimentam a publicação, com o que ainda falta para publicar."""

    def __init__(
        self,
        homologacao: HomologacaoResultadoFinal | None,
        selecao: SelecaoFinalistas | None,
        decisao: DecisaoPremiacao | None,
        pendencias: list[CodigoPendenciaPublicacao],
    ):
        self.homologacao = homologacao
        self.selecao = selecao
        self.decisao = decisao
        self.pendencias = pendencias


async def _fontes(db: AsyncSession, hackathon: Hackathon) -> _Fontes:
    pendencias: list[CodigoPendenciaPublicacao] = []
    if hackathon.status == StatusHackathon.RASCUNHO:
        pendencias.append(CodigoPendenciaPublicacao.EDICAO_EM_RASCUNHO)
    if hackathon.status == StatusHackathon.CANCELADO:
        pendencias.append(CodigoPendenciaPublicacao.HACKATHON_CANCELADO)
    homologacao = await get_homologacao_final(db, hackathon.id)
    if homologacao is None:
        pendencias.append(CodigoPendenciaPublicacao.RESULTADO_FINAL_NAO_HOMOLOGADO)
    selecao = await get_selecao(db, hackathon.id)
    if selecao is None:
        pendencias.append(CodigoPendenciaPublicacao.FINALISTAS_NAO_SELECIONADOS)
    decisao = await get_decisao(db, hackathon.id)
    if decisao is None:
        pendencias.append(CodigoPendenciaPublicacao.PREMIACAO_NAO_APROVADA)
    return _Fontes(homologacao, selecao, decisao, pendencias)


def _pendencias_resposta(
    codigos: list[CodigoPendenciaPublicacao],
) -> list[PendenciaPublicacaoResponse]:
    return [PendenciaPublicacaoResponse(codigo=c, mensagem=MENSAGENS[c]) for c in codigos]


async def _montar_conteudo(
    db: AsyncSession,
    hackathon_id: UUID,
    homologacao: HomologacaoResultadoFinal,
    selecao: SelecaoFinalistas,
) -> ConteudoPublicacaoResponse:
    """Só equipe, título, tema, prêmio e agenda. A posição segue a autorização gravada na
    homologação; sem ela, os finalistas ficam em ordem alfabética para não revelá-la."""
    divulgar = homologacao.divulgar_posicoes
    resultados = {r.id: r for r in await listar_resultados_finais(db, homologacao.id)}
    finalistas = {f.id: f for f in await listar_finalistas(db, selecao.id)}

    def projeto(finalista_id: UUID) -> dict:
        finalista = finalistas[finalista_id]
        resultado = resultados[finalista.resultado_final_id]
        return {
            "submissao_id": resultado.submissao_id,
            "equipe": resultado.equipe_nome,
            "titulo": resultado.titulo,
            "tema": resultado.tema_titulo,
            "posicao": finalista.posicao if divulgar else None,
        }

    trilhas = {
        t.codigo: TrilhaPublicadaResponse(
            codigo=t.codigo, titulo=t.titulo, vencedores=[], finalistas=[]
        )
        for t in await listar_trilhas(db, selecao.id)
    }
    for finalista in finalistas.values():  # já vêm por trilha e posição
        presencial = finalista.formato == FormatoApresentacaoFinalista.PRESENCIAL
        trilhas[finalista.trilha_codigo].finalistas.append(
            FinalistaPublicoResponse(
                **projeto(finalista.id),
                apresentacao_em=finalista.apresentacao_em,
                formato=finalista.formato,
                local=finalista.local_ou_link if presencial else None,
            )
        )
    if not divulgar:
        for trilha in trilhas.values():
            trilha.finalistas.sort(key=lambda f: ((f.equipe or "").casefold(), f.submissao_id))

    atribuicoes = {a.premio_id: a for a in await listar_atribuicoes(db, hackathon_id)}
    for premio in await listar_premios(db, hackathon_id):  # por trilha e ordem de cadastro
        atribuicao = atribuicoes.get(premio.id)
        if atribuicao is None:
            continue  # prêmio sem vencedor não é divulgado
        trilhas[premio.trilha_codigo].vencedores.append(
            VencedorPublicoResponse(
                **projeto(atribuicao.finalista_id),
                premio=PremioPublicoResponse(
                    nome=premio.nome, descricao=premio.descricao, valor=premio.valor
                ),
            )
        )
    return ConteudoPublicacaoResponse(posicoes_divulgadas=divulgar, trilhas=list(trilhas.values()))


def _resposta_publicada(publicacao: PublicacaoResultado) -> PublicacaoAdminResponse:
    return PublicacaoAdminResponse(
        hackathon_id=publicacao.hackathon_id,
        publicado=True,
        publicado_em=publicacao.publicado_em,
        publicado_por=publicacao.publicado_por,
        pode_publicar=False,
        pendencias=[],
        total_vencedores=publicacao.total_vencedores,
        total_finalistas=publicacao.total_finalistas,
        conteudo=ConteudoPublicacaoResponse.model_validate(publicacao.conteudo),
    )


def _totais(conteudo: ConteudoPublicacaoResponse) -> tuple[int, int]:
    return (
        sum(len(t.vencedores) for t in conteudo.trilhas),
        sum(len(t.finalistas) for t in conteudo.trilhas),
    )


async def consultar_publicacao(db: AsyncSession, hackathon_id: UUID) -> PublicacaoAdminResponse:
    hackathon = await get_hackathon_by_id(db, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    publicacao = await get_publicacao(db, hackathon_id)
    if publicacao is not None:
        return _resposta_publicada(publicacao)
    fontes = await _fontes(db, hackathon)
    conteudo = None
    if not fontes.pendencias:
        conteudo = await _montar_conteudo(db, hackathon_id, fontes.homologacao, fontes.selecao)
    vencedores, finalistas = _totais(conteudo) if conteudo else (0, 0)
    return PublicacaoAdminResponse(
        hackathon_id=hackathon_id,
        publicado=False,
        pode_publicar=not fontes.pendencias,
        pendencias=_pendencias_resposta(fontes.pendencias),
        total_vencedores=vencedores,
        total_finalistas=finalistas,
        conteudo=conteudo,
    )


async def publicar_resultados(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID
) -> PublicacaoAdminResponse:
    """Grava o retrato público. Única: repetir o pedido devolve a publicação existente, mesmo
    depois do cancelamento da edição. Com pendências responde 409 e não grava nada."""
    try:
        hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
        if hackathon is None:
            hackathon_nao_encontrado()
        existente = await get_publicacao(db, hackathon_id)
        if existente is not None:
            resposta = _resposta_publicada(existente)
            await db.rollback()  # nada a gravar: só libera a trava
            return resposta
        fontes = await _fontes(db, hackathon)
        if fontes.pendencias:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=" ".join(MENSAGENS[c] for c in fontes.pendencias),
            )
        conteudo = await _montar_conteudo(db, hackathon_id, fontes.homologacao, fontes.selecao)
        vencedores, finalistas = _totais(conteudo)
        publicacao = PublicacaoResultado(
            hackathon_id=hackathon_id,
            homologacao_id=fontes.homologacao.id,
            selecao_id=fontes.selecao.id,
            decisao_premiacao_id=fontes.decisao.id,
            publicado_por=usuario.id,
            posicoes_divulgadas=conteudo.posicoes_divulgadas,
            total_vencedores=vencedores,
            total_finalistas=finalistas,
            conteudo=conteudo.model_dump(mode="json"),
        )
        await adicionar_publicacao(db, publicacao)
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.RESULTADOS_PUBLICADOS,
            ator=usuario,
            referencia=ReferenciaAuditoria.RESULTADO,
            referencia_id=publicacao.id,
            hackathon_id=hackathon_id,
            depois=auditoria.retrato(
                publicacao, ("total_vencedores", "total_finalistas", "posicoes_divulgadas")
            ),
        )
        resposta = _resposta_publicada(publicacao)
        await db.commit()
        return resposta
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A publicação foi gravada em outra transação; consulte a publicação da edição.",
        ) from None
    except Exception:
        await db.rollback()
        raise


async def resultados_publicos(db: AsyncSession, hackathon_id: UUID) -> ResultadosPublicosResponse:
    """Sem login. Antes da publicação, `publicado = false` e nenhuma trilha; depois, só o
    retrato gravado. O cronograma é o público da edição, lido na hora."""
    hackathon = await edicao_publica(db, hackathon_id)
    cronograma = await cronograma_da_edicao(db, hackathon, so_publicadas=True)
    publicacao = await get_publicacao(db, hackathon_id)
    if publicacao is None:
        return ResultadosPublicosResponse(
            hackathon_id=hackathon.id,
            hackathon_nome=hackathon.nome,
            publicado=False,
            trilhas=[],
            cronograma=cronograma,
        )
    conteudo = ConteudoPublicacaoResponse.model_validate(publicacao.conteudo)
    return ResultadosPublicosResponse(
        hackathon_id=hackathon.id,
        hackathon_nome=hackathon.nome,
        publicado=True,
        publicado_em=publicacao.publicado_em,
        posicoes_divulgadas=conteudo.posicoes_divulgadas,
        trilhas=conteudo.trilhas,
        cronograma=cronograma,
    )
