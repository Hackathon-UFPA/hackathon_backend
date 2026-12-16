"""Lembretes automáticos de prazo às equipes com pendência (BE-S7-06, RF60, RF61, RNF13).

`executar_rodada(db, agora)` é a única porta: o agendador (`app/jobs/lembretes.py`) e o disparo
manual chamam a mesma função, sob a mesma trava consultiva. Tudo é derivado do banco, sem estado
em memória, então reinício, rodadas repetidas e várias instâncias não duplicam avisos: a chave
`prazo:{tipo}:{ref_id}:{prazo em epoch}:{janela}` e o UNIQUE (usuário, chave) garantem.

Janelas, em horas ANTES do prazo, sem sobreposição e sempre `(início, fim]`:
janela 3 = de 72 h a 24 h; janela 2 = de 24 h a 6 h; janela 1 = últimas 6 h. Vale só a janela
vigente, e nada sai no instante do prazo nem depois dele. As janelas usam deslocamentos absolutos
em horas (sem ambiguidade de horário de verão); o fuso só serve para exibir o prazo no texto.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.const.enums import TipoNotificacao
from app.controllers import lembretes as controller
from app.controllers.equipe import get_hackathon_by_id
from app.exceptions.convite import hackathon_nao_encontrado
from app.exceptions.lembretes import rodada_em_andamento
from app.models import ExecucaoLembrete, Hackathon
from app.services.comunicado import publicar_agendados
from app.services.conteudo import agora_utc
from app.services.notificacao import notificar
from app.validations.inscricao import como_utc

logger = logging.getLogger(__name__)

# (janela, quanto falta no máximo, quanto falta no mínimo): `(mínimo, máximo]`
JANELAS = (
    (3, timedelta(hours=72), timedelta(hours=24)),
    (2, timedelta(hours=24), timedelta(hours=6)),
    (1, timedelta(hours=6), timedelta(0)),
)
ANTECEDENCIA_MAXIMA = JANELAS[0][1]

MARCO = "MARCO"
PROPOSTAS = "PROPOSTAS"
INSCRICOES = "INSCRICOES"
ORIGENS = ("AGENDADOR", "MANUAL")

_TEXTOS = {
    MARCO: ("Prazo de entrega se aproximando", "A entrega do marco '{titulo}' vence em {prazo}."),
    PROPOSTAS: (
        "Prazo de envio da proposta se aproximando",
        "O envio da proposta da sua equipe vence em {prazo}.",
    ),
    INSCRICOES: (
        "Prazo de inscrição se aproximando",
        "A inscrição da sua equipe, ainda não concluída, encerra em {prazo}.",
    ),
}
_REFERENCIAS = {MARCO: "MARCO_MENTORIA", PROPOSTAS: "HACKATHON", INSCRICOES: "HACKATHON"}


@dataclass
class ResumoRodada:
    candidatos: int = 0
    enviados: int = 0
    falhas: int = 0
    erro: str | None = None

    def somar(self, outro: "ResumoRodada") -> None:
        self.candidatos += outro.candidatos
        self.enviados += outro.enviados
        self.falhas += outro.falhas
        self.erro = self.erro or outro.erro


@dataclass(frozen=True)
class Prazo:
    tipo: str
    referencia_id: UUID
    momento: datetime
    titulo: str | None = None


def janela_vigente(prazo: datetime, agora: datetime) -> int | None:
    """A janela (3, 2 ou 1) de `agora`, ou None se faltam mais de 72 h ou o prazo já veio."""
    falta = como_utc(prazo) - como_utc(agora)
    for janela, maximo, minimo in JANELAS:
        if minimo < falta <= maximo:
            return janela
    return None


def formatar_prazo(prazo: datetime, fuso: str | None = None) -> str:
    """Prazo no fuso configurado, com a diferença para UTC, ex.: `10/12/2026 às 18:00 (UTC-03:00,
    America/Belem)`. O banco guarda UTC (RNF13); aqui só se converte para exibir."""
    nome = fuso or settings.LEMBRETES_FUSO
    local = como_utc(prazo).astimezone(ZoneInfo(nome))
    total = int(local.utcoffset().total_seconds() // 60)
    sinal = "+" if total >= 0 else "-"
    horas, minutos = divmod(abs(total), 60)
    return f"{local:%d/%m/%Y às %H:%M} (UTC{sinal}{horas:02d}:{minutos:02d}, {nome})"


def chave_do_lembrete(prazo: Prazo, janela: int) -> str:
    return (
        f"prazo:{prazo.tipo}:{prazo.referencia_id}:{int(como_utc(prazo.momento).timestamp())}"
        f":{janela}"
    )


async def _prazos_da_edicao(db: AsyncSession, edicao: Hackathon, agora: datetime) -> list[Prazo]:
    prazos = [
        Prazo(INSCRICOES, edicao.id, edicao.inscricoes_fim),
        Prazo(PROPOSTAS, edicao.id, edicao.propostas_fim),
    ]
    prazos = [p for p in prazos if p.momento is not None]
    for marco in await controller.marcos_ate(db, edicao.id, agora, agora + ANTECEDENCIA_MAXIMA):
        prazos.append(Prazo(MARCO, marco.id, marco.data_limite, marco.titulo))
    return prazos


async def _destinatarios(db: AsyncSession, edicao: Hackathon, prazo: Prazo, chave: str):
    if prazo.tipo == MARCO:
        return await controller.pendentes_do_marco(db, edicao.id, prazo.referencia_id, chave)
    if prazo.tipo == PROPOSTAS:
        return await controller.pendentes_de_proposta(db, edicao.id, chave)
    return await controller.pendentes_de_inscricao(db, edicao.id, chave)


async def _lembrar(
    db: AsyncSession, edicao: Hackathon, prazo: Prazo, janela: int, resumo: ResumoRodada
) -> None:
    chave = chave_do_lembrete(prazo, janela)
    try:
        async with db.begin_nested():
            pendentes = await _destinatarios(db, edicao, prazo, chave)
    except Exception as erro:
        logger.exception("Falha ao buscar quem lembrar (%s, %s)", prazo.tipo, prazo.referencia_id)
        resumo.falhas += 1
        resumo.erro = resumo.erro or type(erro).__name__
        return
    por_equipe: dict[UUID, list[UUID]] = defaultdict(list)
    for equipe_id, usuario_id in pendentes:
        por_equipe[equipe_id].append(usuario_id)
    titulo, modelo = _TEXTOS[prazo.tipo]
    mensagem = modelo.format(titulo=prazo.titulo, prazo=formatar_prazo(prazo.momento))
    for equipe_id, usuarios in por_equipe.items():
        resumo.candidatos += len(usuarios)
        criados = await notificar(
            db,
            usuarios,
            TipoNotificacao.PRAZO,
            titulo,
            mensagem,
            chave=chave,
            referencia_tipo=_REFERENCIAS[prazo.tipo],
            referencia_id=prazo.referencia_id,
            # Só identificadores e a janela: nada de texto livre de equipe, mensagem ou feedback
            dados={
                "tipo_prazo": prazo.tipo,
                "hackathon_id": edicao.id,
                "referencia_id": prazo.referencia_id,
                "equipe_id": equipe_id,
                "janela": janela,
                "prazo_em": como_utc(prazo.momento).isoformat(),
            },
        )
        if criados is None:
            resumo.falhas += 1
            resumo.erro = resumo.erro or "FalhaAoGravarAviso"
        else:
            resumo.enviados += criados


async def executar_rodada(
    db: AsyncSession,
    agora: datetime,
    *,
    hackathon_id: UUID | None = None,
    origem: str = "AGENDADOR",
) -> dict[UUID, ResumoRodada] | None:
    """Uma rodada de lembretes no instante `agora` (injetável, para testar sem relógio real).

    Faz commit ao final (avisos e registro da execução na mesma transação). Devolve o resumo por
    edição, ou None, sem esperar nem fazer nada, se outra rodada já está em andamento. Cada
    lembrete é isolado: uma falha vira contagem e erro no registro, e a rodada segue. A próxima
    rodada reavalia tudo e tenta de novo o que falhou, enquanto o prazo não vence."""
    if origem not in ORIGENS:
        raise ValueError(f"Origem inválida: {origem}")
    agora = como_utc(agora)
    # BE-S7-07: a mesma rodada publica os comunicados agendados cuja hora chegou. Cada um tem a
    # própria transação e trava, e uma falha aqui nunca impede os lembretes.
    try:
        await publicar_agendados(db, agora, hackathon_id=hackathon_id)
    except Exception:
        await db.rollback()
        logger.exception("Falha ao publicar comunicados agendados")
    if not await controller.adquirir_trava_da_rodada(db):
        await db.rollback()
        return None
    resumos: dict[UUID, ResumoRodada] = {}
    try:
        for edicao in await controller.edicoes_com_lembrete(db, hackathon_id):
            resumo = ResumoRodada()
            for prazo in await _prazos_da_edicao(db, edicao, agora):
                janela = janela_vigente(prazo.momento, agora)
                if janela is not None:
                    await _lembrar(db, edicao, prazo, janela, resumo)
            resumos[edicao.id] = resumo
            if resumo.candidatos or resumo.falhas:
                controller.registrar_execucao(
                    db,
                    ExecucaoLembrete(
                        hackathon_id=edicao.id,
                        origem=origem,
                        referencia_agora=agora,
                        candidatos=resumo.candidatos,
                        enviados=resumo.enviados,
                        falhas=resumo.falhas,
                        erro=resumo.erro,
                    ),
                )
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    total = ResumoRodada()
    for resumo in resumos.values():
        total.somar(resumo)
    if total.candidatos or total.falhas:
        logger.info(
            "Lembretes: %d candidato(s), %d enviado(s), %d falha(s)",
            total.candidatos,
            total.enviados,
            total.falhas,
        )
    else:
        logger.debug("Lembretes: rodada sem avisos a enviar (%s)", agora.astimezone(UTC))
    return resumos


async def _edicao_do_gestor(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    """404 se a edição não existe. A organização já foi conferida pela dependência da rota."""
    edicao = await get_hackathon_by_id(db, hackathon_id)
    if edicao is None:
        hackathon_nao_encontrado()
    return edicao


async def consultar_execucoes(
    db: AsyncSession, hackathon_id: UUID, limite: int, deslocamento: int
) -> tuple[list[ExecucaoLembrete], int]:
    await _edicao_do_gestor(db, hackathon_id)
    return (
        await controller.listar_execucoes(db, hackathon_id, limite, deslocamento),
        await controller.contar_execucoes(db, hackathon_id),
    )


async def disparar_manualmente(
    db: AsyncSession, hackathon_id: UUID, agora: datetime | None = None
) -> ResumoRodada:
    """Rodada imediata só desta edição, idempotente (repetir não duplica avisos). 409 se outra
    rodada estiver em andamento, sem esperar."""
    await _edicao_do_gestor(db, hackathon_id)
    resumos = await executar_rodada(
        db, agora or agora_utc(), hackathon_id=hackathon_id, origem="MANUAL"
    )
    if resumos is None:
        rodada_em_andamento()
    return resumos.get(hackathon_id, ResumoRodada())
