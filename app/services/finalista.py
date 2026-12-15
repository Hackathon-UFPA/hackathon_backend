import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import (
    FormatoApresentacaoFinalista,
    SituacaoResultadoFinal,
    StatusHackathon,
    TipoNotificacao,
)
from app.controllers.equipe import get_hackathon_by_id
from app.controllers.finalista import (
    get_finalista_por_resultado,
    get_selecao,
    listar_finalistas,
    listar_trilhas,
)
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.membro_equipe import listar_membros
from app.controllers.notificacao import inserir_ignorando_repetidas
from app.controllers.resultado_final import (
    get_homologacao_final,
    get_resultado_final_da_equipe,
    listar_classificados,
)
from app.exceptions.convite import hackathon_nao_encontrado
from app.models import (
    Finalista,
    ResultadoProjetoFinal,
    SelecaoFinalistas,
    TrilhaSelecaoFinalistas,
    Usuario,
)
from app.schemas.finalista import (
    FinalistaEquipeResponse,
    FinalistaResponse,
    SelecaoFinalistasCreate,
    SelecaoFinalistasResponse,
    TrilhaFinalistasResponse,
)
from app.services import auditoria
from app.services.equipe import consultar as consultar_equipe
from app.validations.links import validar_link_https


def _erro(mensagem: str, codigo: int = status.HTTP_409_CONFLICT) -> None:
    raise HTTPException(status_code=codigo, detail=mensagem)


def _hash(dados: SelecaoFinalistasCreate) -> str:
    conteudo = dados.model_dump(mode="json")
    for trilha, pedido in zip(conteudo["trilhas"], dados.trilhas, strict=True):
        for agenda, item in zip(trilha["apresentacoes"], pedido.apresentacoes, strict=True):
            agenda["apresentacao_em"] = item.apresentacao_em.astimezone(UTC).isoformat()
        trilha["apresentacoes"].sort(key=lambda a: a["submissao_id"])
    conteudo["trilhas"].sort(key=lambda t: t["codigo"])
    texto = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(texto.encode()).hexdigest()


async def _resposta(db: AsyncSession, selecao: SelecaoFinalistas) -> SelecaoFinalistasResponse:
    trilhas = await listar_trilhas(db, selecao.id)
    finalistas = await listar_finalistas(db, selecao.id)
    resultados = {
        f.resultado_final_id: await db.get(ResultadoProjetoFinal, f.resultado_final_id)
        for f in finalistas
    }
    return SelecaoFinalistasResponse(
        hackathon_id=selecao.hackathon_id,
        homologacao_id=selecao.homologacao_id,
        selecao_id=selecao.id,
        estado=selecao.estado,
        decidido_por=selecao.decidido_por,
        decidido_em=selecao.decidido_em,
        total_notificacoes=selecao.total_notificacoes,
        trilhas=[
            TrilhaFinalistasResponse(
                codigo=trilha.codigo,
                titulo=trilha.titulo,
                quantidade=trilha.quantidade,
                finalistas=[
                    FinalistaResponse(
                        finalista_id=f.id,
                        resultado_final_id=f.resultado_final_id,
                        submissao_id=resultados[f.resultado_final_id].submissao_id,
                        equipe_id=resultados[f.resultado_final_id].equipe_id,
                        equipe_nome=resultados[f.resultado_final_id].equipe_nome,
                        titulo=resultados[f.resultado_final_id].titulo,
                        trilha_codigo=f.trilha_codigo,
                        posicao=f.posicao,
                        estado=f.estado,
                        apresentacao_em=f.apresentacao_em,
                        local_ou_link=f.local_ou_link,
                        formato=f.formato,
                    )
                    for f in finalistas
                    if f.trilha_codigo == trilha.codigo
                ],
            )
            for trilha in trilhas
        ],
    )


async def consultar_finalistas(db: AsyncSession, hackathon_id: UUID) -> SelecaoFinalistasResponse:
    if await get_hackathon_by_id(db, hackathon_id) is None:
        hackathon_nao_encontrado()
    selecao = await get_selecao(db, hackathon_id)
    if selecao is None:
        homologacao = await get_homologacao_final(db, hackathon_id)
        return SelecaoFinalistasResponse(
            hackathon_id=hackathon_id,
            homologacao_id=homologacao.id if homologacao else None,
        )
    return await _resposta(db, selecao)


async def selecionar_finalistas(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, dados: SelecaoFinalistasCreate
) -> SelecaoFinalistasResponse:
    hash_requisicao = _hash(dados)
    try:
        # Mesma trava usada pela homologação: duas decisões da edição são serializadas.
        hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
        if hackathon is None:
            hackathon_nao_encontrado()
        existente = await get_selecao(db, hackathon_id)
        if existente is not None:
            if existente.hash_requisicao != hash_requisicao:
                _erro("A seleção desta edição já foi concluída com outro conteúdo.")
            resposta = await _resposta(db, existente)
            await db.commit()
            return resposta

        if hackathon.status == StatusHackathon.CANCELADO:
            _erro("Não é possível selecionar finalistas de uma edição cancelada.")
        agora = datetime.now(UTC)
        if any(
            agenda.apresentacao_em <= agora
            for trilha in dados.trilhas
            for agenda in trilha.apresentacoes
        ):
            _erro("As apresentações devem ter data e horário futuros.")
        for trilha in dados.trilhas:
            for agenda in trilha.apresentacoes:
                if agenda.formato in (
                    FormatoApresentacaoFinalista.ONLINE,
                    FormatoApresentacaoFinalista.HIBRIDO,
                ):
                    try:
                        validar_link_https(agenda.local_ou_link)
                    except ValueError as error:
                        raise HTTPException(422, detail=str(error)) from error

        homologacao = await get_homologacao_final(db, hackathon_id)
        if homologacao is None:
            _erro("Homologue o resultado final antes de selecionar finalistas.")
        classificados = await listar_classificados(db, homologacao.id)
        por_trilha: dict[str, list[ResultadoProjetoFinal]] = {}
        for resultado in classificados:
            if resultado.situacao != SituacaoResultadoFinal.CLASSIFICADO:
                _erro("O resultado oficial contém projeto não classificado.")
            por_trilha.setdefault(resultado.trilha_codigo, []).append(resultado)
        if not por_trilha or {t.codigo for t in dados.trilhas} != set(por_trilha):
            _erro("Informe uma configuração para cada trilha classificada da edição.")
        if len(dados.trilhas) != len(por_trilha):
            _erro("Há trilhas repetidas no pedido.")

        selecao = SelecaoFinalistas(
            hackathon_id=hackathon_id,
            homologacao_id=homologacao.id,
            decidido_por=usuario.id,
            hash_requisicao=hash_requisicao,
            total_notificacoes=0,
        )
        db.add(selecao)
        await db.flush()
        trilhas: list[TrilhaSelecaoFinalistas] = []
        finalistas: list[Finalista] = []
        origens: dict[UUID, ResultadoProjetoFinal] = {}
        for pedido in dados.trilhas:
            ranking = por_trilha[pedido.codigo]
            if pedido.quantidade > len(ranking) or len(pedido.apresentacoes) != pedido.quantidade:
                _erro("Quantidade ou agenda incompatível com os classificados da trilha.")
            esperados = {r.submissao_id: r for r in ranking[: pedido.quantidade]}
            informados = [a.submissao_id for a in pedido.apresentacoes]
            if len(set(informados)) != len(informados) or set(informados) != set(esperados):
                _erro("Selecione exatamente as primeiras posições do ranking oficial da trilha.")
            trilhas.append(
                TrilhaSelecaoFinalistas(
                    selecao_id=selecao.id,
                    codigo=pedido.codigo,
                    titulo=ranking[0].trilha_titulo,
                    quantidade=pedido.quantidade,
                )
            )
            for agenda in pedido.apresentacoes:
                origem = esperados[agenda.submissao_id]
                finalista = Finalista(
                    selecao_id=selecao.id,
                    homologacao_id=homologacao.id,
                    resultado_final_id=origem.id,
                    trilha_codigo=pedido.codigo,
                    posicao=origem.posicao,
                    apresentacao_em=agenda.apresentacao_em.astimezone(UTC),
                    local_ou_link=agenda.local_ou_link,
                    formato=agenda.formato,
                )
                finalistas.append(finalista)
                origens[finalista.id] = origem
        db.add_all(trilhas)
        await db.flush()
        db.add_all(finalistas)
        await db.flush()

        avisos = []
        for finalista in finalistas:
            origem = origens[finalista.id]
            dados_aviso = jsonable_encoder(
                {
                    "hackathon_id": hackathon_id,
                    "equipe_id": origem.equipe_id,
                    "submissao_id": origem.submissao_id,
                    "finalista_id": finalista.id,
                    "trilha_codigo": finalista.trilha_codigo,
                    "apresentacao_em": finalista.apresentacao_em.replace(tzinfo=UTC),
                    "local_ou_link": finalista.local_ou_link,
                    "formato": finalista.formato,
                }
            )
            for membro in await listar_membros(db, origem.equipe_id):
                avisos.append(
                    {
                        "usuario_id": membro.usuario_id,
                        "tipo": TipoNotificacao.FINALISTA,
                        "titulo": "Apresentação dos finalistas",
                        "mensagem": (
                            f"Sua equipe foi selecionada na trilha {origem.trilha_titulo}. "
                            f"Consulte a apresentação em GET /equipes/{origem.equipe_id}/finalista."
                        ),
                        "dados": dados_aviso,
                        "referencia_tipo": "FINALISTA",
                        "referencia_id": finalista.id,
                        "chave_idempotencia": f"finalista:{finalista.id}:{origem.equipe_id}",
                    }
                )
        # Sem savepoint: a decisão e todos os avisos são confirmados ou revertidos juntos.
        selecao.total_notificacoes = await inserir_ignorando_repetidas(db, avisos)
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.FINALISTAS_SELECIONADOS,
            ator=usuario,
            referencia=ReferenciaAuditoria.RESULTADO,
            referencia_id=selecao.id,
            hackathon_id=hackathon_id,
            depois={
                "finalistas": [
                    {
                        "submissao_id": origens[f.id].submissao_id,
                        "trilha_codigo": f.trilha_codigo,
                        "posicao": f.posicao,
                    }
                    for f in finalistas
                ]
            },
        )
        await db.flush()
        await db.refresh(selecao)
        resposta = await _resposta(db, selecao)
        await db.commit()
        return resposta
    except IntegrityError:
        await db.rollback()
        _erro("A seleção foi alterada em outra transação; consulte os finalistas da edição.")
    except Exception:
        await db.rollback()
        raise


async def consultar_finalista_da_equipe(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID
) -> FinalistaEquipeResponse:
    equipe = await consultar_equipe(db, usuario, equipe_id)
    selecao = await get_selecao(db, equipe.hackathon_id)
    if selecao is None:
        return FinalistaEquipeResponse(
            equipe_id=equipe.id,
            hackathon_id=equipe.hackathon_id,
            selecao_concluida=False,
            selecionada=False,
        )
    resultado = await get_resultado_final_da_equipe(db, selecao.homologacao_id, equipe.id)
    finalista = (
        await get_finalista_por_resultado(db, selecao.id, resultado.id)
        if resultado is not None
        else None
    )
    if finalista is None:
        return FinalistaEquipeResponse(
            equipe_id=equipe.id,
            hackathon_id=equipe.hackathon_id,
            selecao_concluida=True,
            selecionada=False,
        )
    homologacao = await get_homologacao_final(db, equipe.hackathon_id)
    return FinalistaEquipeResponse(
        equipe_id=equipe.id,
        hackathon_id=equipe.hackathon_id,
        selecao_concluida=True,
        selecionada=True,
        finalista_id=finalista.id,
        submissao_id=resultado.submissao_id,
        titulo=resultado.titulo,
        trilha_codigo=resultado.trilha_codigo,
        trilha_titulo=resultado.trilha_titulo,
        posicao=resultado.posicao if homologacao.divulgar_posicoes else None,
        apresentacao_em=finalista.apresentacao_em,
        local_ou_link=finalista.local_ou_link,
        formato=finalista.formato,
    )
