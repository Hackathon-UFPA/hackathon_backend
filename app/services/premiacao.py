import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import ClassificacaoProjetoFinal, StatusHackathon, TipoEventoPremiacao
from app.controllers.equipe import get_hackathon_by_id
from app.controllers.finalista import get_selecao
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.premiacao import (
    get_atribuicao_do_finalista,
    get_atribuicao_do_premio,
    get_decisao,
    get_finalista_da_edicao,
    get_premio,
    get_premio_por_nome,
    listar_atribuicoes,
    listar_eventos,
    listar_premios,
    registrar_evento,
)
from app.exceptions.convite import hackathon_nao_encontrado
from app.models import (
    AtribuicaoPremio,
    DecisaoPremiacao,
    EventoPremiacao,
    Finalista,
    Hackathon,
    Premio,
    ResultadoProjetoFinal,
    Usuario,
)
from app.schemas.premiacao import (
    AprovacaoPremiacaoCreate,
    AtribuicaoPremioCreate,
    EstadoPremiacao,
    EventoPremiacaoResponse,
    HistoricoPremiacaoResponse,
    PremiacaoResponse,
    PremioCreate,
    PremioResponse,
    PremioUpdate,
    VencedorPremioResponse,
)
from app.services import auditoria

# Trilhas que recebem prêmio: as mesmas em que o Comitê Técnico classifica um projeto.
TRILHAS_PREMIAVEIS = tuple(
    c.value for c in ClassificacaoProjetoFinal if c != ClassificacaoProjetoFinal.NAO_APROVADO
)


def _erro(mensagem: str, codigo: int = status.HTTP_409_CONFLICT) -> None:
    raise HTTPException(status_code=codigo, detail=mensagem)


def _valor_texto(valor: Decimal | None) -> str | None:
    return None if valor is None else format(valor.quantize(Decimal("0.01")), "f")


def _agora() -> datetime:
    return datetime.now(UTC)


def _snapshot(premio: Premio) -> dict:
    return {
        "nome": premio.nome,
        "trilha_codigo": premio.trilha_codigo,
        "descricao": premio.descricao,
        "valor": _valor_texto(premio.valor),
    }


def _evento(
    hackathon_id: UUID,
    usuario: Usuario,
    tipo: TipoEventoPremiacao,
    dados: dict,
    premio_id: UUID | None = None,
) -> EventoPremiacao:
    return EventoPremiacao(
        hackathon_id=hackathon_id,
        tipo=tipo,
        premio_id=premio_id,
        usuario_id=usuario.id,
        dados=jsonable_encoder(dados),
    )


def _registrar_evento(
    db: AsyncSession,
    hackathon_id: UUID,
    usuario: Usuario,
    tipo: TipoEventoPremiacao,
    dados: dict,
    premio_id: UUID | None = None,
) -> None:
    """Grava no histórico da premiação e na trilha única (BE-S7-10). A trilha fica sem os textos
    livres (descrição e observação), que continuam no histórico."""
    registrar_evento(db, _evento(hackathon_id, usuario, tipo, dados, premio_id))
    referencia = ReferenciaAuditoria.PREMIO if premio_id else ReferenciaAuditoria.EDICAO

    def resumir(valores: dict) -> dict:
        return {c: v for c, v in valores.items() if c not in ("descricao", "observacao")}

    if tipo == TipoEventoPremiacao.PREMIO_ATUALIZADO:
        antes, depois = resumir(dados["antes"]), resumir(dados["depois"])
    elif tipo in (TipoEventoPremiacao.PREMIO_REMOVIDO, TipoEventoPremiacao.ATRIBUICAO_REMOVIDA):
        antes, depois = resumir(dados), None
    else:
        antes, depois = None, resumir(dados)
    auditoria.registrar(
        db,
        acao=AcaoAuditoria(tipo.value),
        ator=usuario,
        referencia=referencia,
        referencia_id=premio_id or hackathon_id,
        hackathon_id=hackathon_id,
        antes=antes,
        depois=depois,
    )


async def _vencedor(db: AsyncSession, atribuicao: AtribuicaoPremio) -> VencedorPremioResponse:
    finalista = await db.get(Finalista, atribuicao.finalista_id)
    resultado = await db.get(ResultadoProjetoFinal, finalista.resultado_final_id)
    return VencedorPremioResponse(
        atribuicao_id=atribuicao.id,
        finalista_id=atribuicao.finalista_id,
        equipe_id=resultado.equipe_id,
        equipe_nome=resultado.equipe_nome,
        submissao_id=resultado.submissao_id,
        titulo=resultado.titulo,
        posicao=finalista.posicao,
        atribuido_por=atribuicao.atribuido_por,
        atribuido_em=atribuicao.atribuido_em,
    )


async def _premio_resposta(
    db: AsyncSession, premio: Premio, atribuicao: AtribuicaoPremio | None
) -> PremioResponse:
    return PremioResponse(
        premio_id=premio.id,
        hackathon_id=premio.hackathon_id,
        trilha_codigo=premio.trilha_codigo,
        nome=premio.nome,
        descricao=premio.descricao,
        valor=premio.valor,
        criado_por=premio.criado_por,
        criado_em=premio.criado_em,
        atualizado_em=premio.atualizado_em,
        vencedor=await _vencedor(db, atribuicao) if atribuicao is not None else None,
    )


async def _travar_edicao_editavel(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    """Trava a edição (mesma trava das decisões anteriores) e exige que ainda aceite mudanças."""
    hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    if await get_decisao(db, hackathon_id) is not None:
        _erro("A premiação desta edição já foi aprovada e não pode mais ser alterada.")
    if hackathon.status == StatusHackathon.CANCELADO:
        _erro("Não é possível alterar a premiação de uma edição cancelada.")
    return hackathon


def _exigir_trilha(trilha_codigo: str) -> None:
    if trilha_codigo not in TRILHAS_PREMIAVEIS:
        raise HTTPException(
            status_code=422,
            detail=f"Trilha inválida. Use uma de: {', '.join(TRILHAS_PREMIAVEIS)}.",
        )


async def _executar(db: AsyncSession, operacao):
    """Confirma a operação inteira ou desfaz tudo; conflito de unicidade vira 409."""
    try:
        resultado = await operacao()
        await db.commit()
        return resultado
    except IntegrityError:
        await db.rollback()
        _erro("A premiação foi alterada em outra transação; consulte a premiação da edição.")
    except Exception:
        await db.rollback()
        raise


async def consultar_premiacao(db: AsyncSession, hackathon_id: UUID) -> PremiacaoResponse:
    if await get_hackathon_by_id(db, hackathon_id) is None:
        hackathon_nao_encontrado()
    premios = await listar_premios(db, hackathon_id)
    atribuicoes = {a.premio_id: a for a in await listar_atribuicoes(db, hackathon_id)}
    decisao = await get_decisao(db, hackathon_id)
    return PremiacaoResponse(
        hackathon_id=hackathon_id,
        estado=EstadoPremiacao.APROVADA if decisao else EstadoPremiacao.EM_ELABORACAO,
        selecao_finalistas_concluida=await get_selecao(db, hackathon_id) is not None,
        decidido_por=decisao.decidido_por if decisao else None,
        decidido_em=decisao.decidido_em if decisao else None,
        observacao=decisao.observacao if decisao else None,
        total_premios=len(premios),
        total_atribuicoes=len(atribuicoes),
        premios=[await _premio_resposta(db, p, atribuicoes.get(p.id)) for p in premios],
    )


async def consultar_historico(db: AsyncSession, hackathon_id: UUID) -> HistoricoPremiacaoResponse:
    if await get_hackathon_by_id(db, hackathon_id) is None:
        hackathon_nao_encontrado()
    return HistoricoPremiacaoResponse(
        hackathon_id=hackathon_id,
        eventos=[
            EventoPremiacaoResponse(
                evento_id=e.id,
                tipo=e.tipo,
                premio_id=e.premio_id,
                usuario_id=e.usuario_id,
                ocorrido_em=e.ocorrido_em,
                dados=e.dados,
            )
            for e in await listar_eventos(db, hackathon_id)
        ],
    )


async def criar_premio(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, dados: PremioCreate
) -> tuple[PremioResponse, bool]:
    """Devolve o prêmio e se ele foi criado agora. Repetir o mesmo pedido devolve o existente."""
    _exigir_trilha(dados.trilha_codigo)

    async def operacao():
        await _travar_edicao_editavel(db, hackathon_id)
        existente = await get_premio_por_nome(db, hackathon_id, dados.trilha_codigo, dados.nome)
        if existente is not None:
            if existente.descricao == dados.descricao and existente.valor == dados.valor:
                return await _premio_resposta(
                    db, existente, await get_atribuicao_do_premio(db, existente.id)
                ), False
            _erro("Já existe um prêmio com esse nome nesta trilha, com outro conteúdo.")
        premio = Premio(
            hackathon_id=hackathon_id,
            trilha_codigo=dados.trilha_codigo,
            nome=dados.nome,
            descricao=dados.descricao,
            valor=dados.valor,
            criado_por=usuario.id,
        )
        db.add(premio)
        await db.flush()
        _registrar_evento(
            db,
            hackathon_id,
            usuario,
            TipoEventoPremiacao.PREMIO_CRIADO,
            _snapshot(premio),
            premio.id,
        )
        await db.flush()
        await db.refresh(premio)
        return await _premio_resposta(db, premio, None), True

    return await _executar(db, operacao)


async def atualizar_premio(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, premio_id: UUID, dados: PremioUpdate
) -> PremioResponse:
    async def operacao():
        await _travar_edicao_editavel(db, hackathon_id)
        premio = await get_premio(db, hackathon_id, premio_id)
        if premio is None:
            _erro("Prêmio não encontrado nesta edição.", status.HTTP_404_NOT_FOUND)
        antes = _snapshot(premio)
        enviados = dados.model_fields_set
        if "nome" in enviados and dados.nome.lower() != premio.nome.strip().lower():
            outro = await get_premio_por_nome(db, hackathon_id, premio.trilha_codigo, dados.nome)
            if outro is not None and outro.id != premio.id:
                _erro("Já existe um prêmio com esse nome nesta trilha.")
        if "nome" in enviados:
            premio.nome = dados.nome
        if "descricao" in enviados:
            premio.descricao = dados.descricao
        if "valor" in enviados:
            premio.valor = dados.valor
        depois = _snapshot(premio)
        if depois != antes:  # repetir a mesma alteração não gera evento nem muda a data
            premio.atualizado_em = _agora()
            db.add(premio)
            _registrar_evento(
                db,
                hackathon_id,
                usuario,
                TipoEventoPremiacao.PREMIO_ATUALIZADO,
                {"antes": antes, "depois": depois},
                premio.id,
            )
            await db.flush()
            await db.refresh(premio)
        return await _premio_resposta(db, premio, await get_atribuicao_do_premio(db, premio.id))

    return await _executar(db, operacao)


async def remover_premio(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, premio_id: UUID
) -> None:
    async def operacao():
        await _travar_edicao_editavel(db, hackathon_id)
        premio = await get_premio(db, hackathon_id, premio_id)
        if premio is None:
            _erro("Prêmio não encontrado nesta edição.", status.HTTP_404_NOT_FOUND)
        if await get_atribuicao_do_premio(db, premio.id) is not None:
            _erro("Remova a atribuição do prêmio antes de excluí-lo.")
        snapshot = _snapshot(premio)
        await db.delete(premio)
        await db.flush()
        _registrar_evento(
            db, hackathon_id, usuario, TipoEventoPremiacao.PREMIO_REMOVIDO, snapshot, premio_id
        )
        await db.flush()

    await _executar(db, operacao)


async def atribuir_premio(
    db: AsyncSession,
    usuario: Usuario,
    hackathon_id: UUID,
    premio_id: UUID,
    dados: AtribuicaoPremioCreate,
) -> tuple[PremioResponse, bool]:
    """Devolve o prêmio e se a atribuição foi criada agora. Repetir o mesmo par é idempotente."""

    async def operacao():
        await _travar_edicao_editavel(db, hackathon_id)
        premio = await get_premio(db, hackathon_id, premio_id)
        if premio is None:
            _erro("Prêmio não encontrado nesta edição.", status.HTTP_404_NOT_FOUND)
        if await get_selecao(db, hackathon_id) is None:
            _erro("Conclua a seleção de finalistas antes de atribuir prêmios.")
        finalista = await get_finalista_da_edicao(db, hackathon_id, dados.finalista_id)
        if finalista is None:
            _erro("Finalista não encontrado nesta edição.", status.HTTP_404_NOT_FOUND)
        if finalista.trilha_codigo != premio.trilha_codigo:
            _erro("O finalista é de outra trilha: só é possível premiar dentro da própria trilha.")

        do_premio = await get_atribuicao_do_premio(db, premio.id)
        if do_premio is not None:
            if do_premio.finalista_id == finalista.id:
                return await _premio_resposta(db, premio, do_premio), False
            _erro("Este prêmio já foi atribuído a outro finalista.")
        if await get_atribuicao_do_finalista(db, finalista.id) is not None:
            _erro("Este finalista já recebeu outro prêmio.")

        atribuicao = AtribuicaoPremio(
            hackathon_id=hackathon_id,
            premio_id=premio.id,
            finalista_id=finalista.id,
            trilha_codigo=premio.trilha_codigo,
            atribuido_por=usuario.id,
        )
        db.add(atribuicao)
        await db.flush()
        resultado = await db.get(ResultadoProjetoFinal, finalista.resultado_final_id)
        _registrar_evento(
            db,
            hackathon_id,
            usuario,
            TipoEventoPremiacao.PREMIO_ATRIBUIDO,
            {
                **_snapshot(premio),
                "finalista_id": finalista.id,
                "equipe_id": resultado.equipe_id,
                "submissao_id": resultado.submissao_id,
            },
            premio.id,
        )
        await db.flush()
        await db.refresh(atribuicao)
        return await _premio_resposta(db, premio, atribuicao), True

    return await _executar(db, operacao)


async def remover_atribuicao(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, premio_id: UUID
) -> None:
    async def operacao():
        await _travar_edicao_editavel(db, hackathon_id)
        premio = await get_premio(db, hackathon_id, premio_id)
        if premio is None:
            _erro("Prêmio não encontrado nesta edição.", status.HTTP_404_NOT_FOUND)
        atribuicao = await get_atribuicao_do_premio(db, premio.id)
        if atribuicao is None:
            _erro("Este prêmio não está atribuído.", status.HTTP_404_NOT_FOUND)
        finalista_id = atribuicao.finalista_id
        await db.delete(atribuicao)
        await db.flush()
        _registrar_evento(
            db,
            hackathon_id,
            usuario,
            TipoEventoPremiacao.ATRIBUICAO_REMOVIDA,
            {**_snapshot(premio), "finalista_id": finalista_id},
            premio.id,
        )
        await db.flush()

    await _executar(db, operacao)


def _hash(dados: AprovacaoPremiacaoCreate) -> str:
    return hashlib.sha256((dados.observacao or "").encode()).hexdigest()


async def aprovar_premiacao(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, dados: AprovacaoPremiacaoCreate
) -> PremiacaoResponse:
    """Registra a decisão do Organizador. Única e imutável: repetir o mesmo pedido devolve a
    decisão existente, mesmo depois do cancelamento da edição; outro conteúdo responde 409."""
    hash_requisicao = _hash(dados)

    async def operacao():
        hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
        if hackathon is None:
            hackathon_nao_encontrado()
        existente = await get_decisao(db, hackathon_id)
        if existente is not None:
            if existente.hash_requisicao != hash_requisicao:
                _erro("A premiação desta edição já foi aprovada com outra observação.")
            return await consultar_premiacao(db, hackathon_id)
        if hackathon.status == StatusHackathon.CANCELADO:
            _erro("Não é possível aprovar a premiação de uma edição cancelada.")
        if await get_selecao(db, hackathon_id) is None:
            _erro("Conclua a seleção de finalistas antes de aprovar a premiação.")
        premios = await listar_premios(db, hackathon_id)
        atribuicoes = await listar_atribuicoes(db, hackathon_id)
        if not atribuicoes:
            _erro("Atribua ao menos um prêmio a um finalista antes de aprovar a premiação.")
        decisao = DecisaoPremiacao(
            hackathon_id=hackathon_id,
            decidido_por=usuario.id,
            observacao=dados.observacao,
            hash_requisicao=hash_requisicao,
            total_premios=len(premios),
            total_atribuicoes=len(atribuicoes),
        )
        db.add(decisao)
        await db.flush()
        _registrar_evento(
            db,
            hackathon_id,
            usuario,
            TipoEventoPremiacao.PREMIACAO_APROVADA,
            {
                "total_premios": len(premios),
                "total_atribuicoes": len(atribuicoes),
                "observacao": dados.observacao,
            },
        )
        await db.flush()
        return await consultar_premiacao(db, hackathon_id)

    return await _executar(db, operacao)
