"""Fases do edital (BE-S7-05, RF59): consultar a situação de cada fase, mudar o status da edição
em um fluxo fechado, reabrir as inscrições e prorrogar prazos.

Toda mudança trava a linha da edição, grava o histórico (`mudancas_de_fase`, com quem, quando e
por quê) e o evento da auditoria na mesma transação. As regras são provisórias e ficam em
`app/const/fases.py`."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import CAMPOS_DA_EDICAO, AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import FaseDoEdital, StatusHackathon, TipoMudancaDeFase
from app.const.fases import (
    CAMPOS_DA_FASE,
    REABERTURAS,
    STATUS_FINAIS,
    STATUS_QUE_ACEITAM_PRORROGACAO,
    TRANSICOES,
)
from app.controllers import fase as controller
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.resultado import get_homologacao
from app.exceptions.convite import hackathon_nao_encontrado
from app.exceptions.db import erro_de_integridade_sql
from app.exceptions.fase import (
    edicao_sem_status,
    edicao_terminada,
    fase_nao_prorrogavel,
    fase_sem_prazo,
    justificativa_obrigatoria,
    prorrogacao_alem_da_mentoria,
    prorrogacao_alem_do_evento,
    prorrogacao_nao_estende,
    reabertura_sem_novo_prazo,
    resultado_homologado_bloqueia,
    transicao_invalida,
)
from app.exceptions.hackathon import periodo_invalido
from app.models import Hackathon, MudancaDeFase, Usuario
from app.schemas.fase import (
    FaseNoEdital,
    FasesResponse,
    HistoricoDeFasesResponse,
    MudancaDeFaseResponse,
    ProrrogacaoCreate,
    SituacaoDaFase,
    TransicaoCreate,
    TransicaoPermitida,
)
from app.services import auditoria
from app.services.conteudo import agora_utc
from app.services.hackathon import normalizar_datas, validar_edicao
from app.services.regras_de_fase import em_utc


def _utc(momento: datetime | None) -> datetime | None:
    """O SQLModel grava `datetime` com fuso; as colunas guardam UTC (RNF13)."""
    return None if momento is None else em_utc(momento)


async def _edicao(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    hackathon = await db.get(Hackathon, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    return hackathon


async def _travada(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    hackathon = await get_hackathon_para_atualizar(db, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    if hackathon.status is None:
        edicao_sem_status()
    return hackathon


def _situacao(inicio: datetime | None, fim: datetime | None, agora: datetime) -> SituacaoDaFase:
    if fim is None:
        return SituacaoDaFase.SEM_PRAZO
    if inicio is not None and agora < em_utc(inicio):
        return SituacaoDaFase.NAO_INICIADA
    return SituacaoDaFase.ENCERRADA if agora > em_utc(fim) else SituacaoDaFase.EM_ANDAMENTO


def _transicoes_permitidas(status: StatusHackathon, homologado: bool) -> list[TransicaoPermitida]:
    permitidas = [
        TransicaoPermitida(
            status_destino=destino,
            tipo=TipoMudancaDeFase.TRANSICAO,
            exige_justificativa=False,
            exige_novo_fim_inscricoes=False,
        )
        for destino in sorted(TRANSICOES[status])
    ]
    reabertura = REABERTURAS.get(status)
    if reabertura is not None and not homologado:
        permitidas.append(
            TransicaoPermitida(
                status_destino=reabertura,
                tipo=TipoMudancaDeFase.REABERTURA,
                exige_justificativa=True,
                exige_novo_fim_inscricoes=True,
            )
        )
    return permitidas


def _resposta(hackathon: Hackathon, homologado: bool, agora: datetime) -> FasesResponse:
    status = hackathon.status
    fases = []
    for fase, (campo_inicio, campo_fim) in CAMPOS_DA_FASE.items():
        inicio, fim = getattr(hackathon, campo_inicio), getattr(hackathon, campo_fim)
        fases.append(
            FaseNoEdital(
                fase=fase,
                inicio=inicio,
                fim=fim,
                situacao=_situacao(inicio, fim, agora),
                prorrogavel=(
                    fim is not None
                    and not homologado
                    and status in STATUS_QUE_ACEITAM_PRORROGACAO[fase]
                ),
            )
        )
    return FasesResponse(
        hackathon_id=hackathon.id,
        status=status,
        resultado_cientifico_homologado=homologado,
        fases=fases,
        transicoes=_transicoes_permitidas(status, homologado) if status else [],
    )


async def consultar(db: AsyncSession, hackathon_id: UUID) -> FasesResponse:
    """RF59: a situação de cada fase e o que dá para fazer agora."""
    hackathon = await _edicao(db, hackathon_id)
    homologado = await get_homologacao(db, hackathon_id) is not None
    return _resposta(hackathon, homologado, agora_utc())


async def historico(
    db: AsyncSession, hackathon_id: UUID, limite: int, deslocamento: int
) -> HistoricoDeFasesResponse:
    await _edicao(db, hackathon_id)
    total, linhas = await controller.listar_historico(db, hackathon_id, limite, deslocamento)
    return HistoricoDeFasesResponse(
        total=total,
        limite=limite,
        deslocamento=deslocamento,
        itens=[
            MudancaDeFaseResponse.model_validate(linha, from_attributes=True) for linha in linhas
        ],
    )


async def _gravar(db: AsyncSession, hackathon: Hackathon) -> None:
    normalizar_datas(hackathon)
    validar_edicao(hackathon)
    db.add(hackathon)
    await db.flush()


async def transicionar(
    db: AsyncSession, ator: Usuario, hackathon_id: UUID, dados: TransicaoCreate
) -> FasesResponse:
    """Muda o status da edição. Um passo por vez, ou a reabertura das inscrições."""
    try:
        hackathon = await _travada(db, hackathon_id)
        origem, destino = hackathon.status, dados.status_destino
        agora = agora_utc()
        antes = auditoria.retrato(hackathon, CAMPOS_DA_EDICAO)
        homologado = await get_homologacao(db, hackathon_id) is not None
        reabertura = REABERTURAS.get(origem) == destino
        fim_anterior = None

        if reabertura:
            if homologado:
                resultado_homologado_bloqueia("a reabertura das inscrições")
            if dados.justificativa is None:
                justificativa_obrigatoria("a reabertura das inscrições precisa de um motivo")
            novo_fim = dados.novo_fim_inscricoes
            if novo_fim is None or em_utc(novo_fim) <= agora:
                reabertura_sem_novo_prazo()
            if hackathon.data_fim is not None and em_utc(novo_fim) > em_utc(hackathon.data_fim):
                prorrogacao_alem_do_evento()
            fim_anterior = hackathon.inscricoes_fim
            hackathon.inscricoes_fim = em_utc(novo_fim)
        elif destino in TRANSICOES[origem]:
            if dados.novo_fim_inscricoes is not None:
                periodo_invalido("`novo_fim_inscricoes` só vale na reabertura das inscrições.")
        else:
            permitidas = [
                t.status_destino.value for t in _transicoes_permitidas(origem, homologado)
            ]
            transicao_invalida(origem, destino, permitidas)

        hackathon.status = destino
        await _gravar(db, hackathon)
        controller.registrar(
            db,
            MudancaDeFase(
                hackathon_id=hackathon.id,
                usuario_id=ator.id,
                tipo=TipoMudancaDeFase.REABERTURA if reabertura else TipoMudancaDeFase.TRANSICAO,
                status_anterior=origem,
                status_novo=destino,
                fase=FaseDoEdital.INSCRICOES if reabertura else None,
                fim_anterior=_utc(fim_anterior),
                fim_novo=_utc(hackathon.inscricoes_fim) if reabertura else None,
                justificativa=dados.justificativa,
            ),
        )
        auditoria.registrar_alteracao(
            db,
            acao=(
                AcaoAuditoria.INSCRICOES_REABERTAS
                if reabertura
                else AcaoAuditoria.STATUS_DA_EDICAO_ALTERADO
            ),
            ator=ator,
            referencia=ReferenciaAuditoria.EDICAO,
            referencia_id=hackathon.id,
            hackathon_id=hackathon.id,
            antes=antes,
            depois=auditoria.retrato(hackathon, CAMPOS_DA_EDICAO),
        )
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise
    await db.refresh(hackathon)
    return _resposta(hackathon, homologado, agora_utc())


async def prorrogar(
    db: AsyncSession,
    ator: Usuario,
    hackathon_id: UUID,
    fase: FaseDoEdital,
    dados: ProrrogacaoCreate,
) -> FasesResponse:
    """Estende o fim de uma fase, com justificativa. Nunca encurta."""
    try:
        hackathon = await _travada(db, hackathon_id)
        status = hackathon.status
        agora = agora_utc()
        if status in STATUS_FINAIS:
            edicao_terminada("o prazo")
        if await get_homologacao(db, hackathon_id) is not None:
            resultado_homologado_bloqueia("o prazo")
        if status not in STATUS_QUE_ACEITAM_PRORROGACAO[fase]:
            fase_nao_prorrogavel(fase, status)

        campo_fim = CAMPOS_DA_FASE[fase][1]
        atual = getattr(hackathon, campo_fim)
        if atual is None:
            fase_sem_prazo(fase)
        novo = em_utc(dados.novo_fim)
        if novo <= em_utc(atual):
            prorrogacao_nao_estende()
        if novo <= agora:
            periodo_invalido("O novo fim precisa estar no futuro.")
        if hackathon.data_fim is not None and novo > em_utc(hackathon.data_fim):
            prorrogacao_alem_do_evento()
        if fase == FaseDoEdital.PROPOSTAS and await controller.existe_marco_antes_de(
            db, hackathon_id, novo
        ):
            prorrogacao_alem_da_mentoria()

        antes = auditoria.retrato(hackathon, (campo_fim,))
        setattr(hackathon, campo_fim, novo)
        await _gravar(db, hackathon)
        controller.registrar(
            db,
            MudancaDeFase(
                hackathon_id=hackathon.id,
                usuario_id=ator.id,
                tipo=TipoMudancaDeFase.PRORROGACAO,
                status_anterior=status,
                status_novo=status,
                fase=fase,
                fim_anterior=_utc(atual),
                fim_novo=_utc(novo),
                justificativa=dados.justificativa,
            ),
        )
        auditoria.registrar_alteracao(
            db,
            acao=AcaoAuditoria.FASE_PRORROGADA,
            ator=ator,
            referencia=ReferenciaAuditoria.EDICAO,
            referencia_id=hackathon.id,
            hackathon_id=hackathon.id,
            antes=antes,
            depois=auditoria.retrato(hackathon, (campo_fim,)),
        )
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise
    await db.refresh(hackathon)
    return _resposta(hackathon, False, agora_utc())
