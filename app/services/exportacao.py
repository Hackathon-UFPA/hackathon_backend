"""Exportação de dados em CSV (BE-S7-08, RF63; RNF15 a RNF18).

O arquivo sai em fluxo contínuo: o banco entrega as linhas por cursor, em lotes de
`TAMANHO_DO_LOTE`, e cada lote vira um trecho da resposta, então a memória não cresce com o
volume. O fluxo usa uma sessão própria, porque a da requisição já foi entregue à rota quando o
corpo começa a ser enviado.

Cada exportação é registrada antes de começar (quem, qual conjunto, quais filtros) e fechada no
fim, com o total de linhas. Se ela for interrompida, o registro fica sem fechamento."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import ConjuntoExportacao
from app.controllers import exportacao as controller
from app.controllers.equipe import get_hackathon_by_id
from app.db.db import async_session
from app.exceptions.convite import hackathon_nao_encontrado
from app.models import Usuario
from app.schemas.exportacao import (
    CatalogoDeExportacoesResponse,
    ExportacaoDisponivel,
    ExportacaoRegistradaResponse,
    HistoricoDeExportacoesResponse,
)
from app.services import auditoria
from app.utils.csv_seguro import BOM, EscritorCsv

TAMANHO_DO_LOTE = 500

CONSULTAS = {
    ConjuntoExportacao.INSCRITOS: controller.consulta_inscritos,
    ConjuntoExportacao.AVALIACOES: controller.consulta_avaliacoes,
    ConjuntoExportacao.RESULTADOS_CIENTIFICOS: controller.consulta_resultados_cientificos,
    ConjuntoExportacao.RESULTADOS_FINAIS: controller.consulta_resultados_finais,
}


@dataclass(frozen=True)
class _Descricao:
    descricao: str
    arquivo: str
    filtros: tuple[str, ...]


DESCRICOES = {
    ConjuntoExportacao.INSCRITOS: _Descricao(
        "Integrantes das equipes da edição, com a situação da equipe e do comprovante de vínculo",
        "inscritos",
        ("situacao_equipe", "categoria", "tipo_integrante"),
    ),
    ConjuntoExportacao.AVALIACOES: _Descricao(
        "Andamento das avaliações por proposta e por projeto final: designados, enviadas, nota "
        "média e contagem de recomendações ou classificações. Sem avaliador, nota individual "
        "nem parecer",
        "avaliacoes",
        ("fase", "andamento"),
    ),
    ConjuntoExportacao.RESULTADOS_CIENTIFICOS: _Descricao(
        "Resultado científico homologado, uma linha por proposta, em ordem de classificação",
        "resultados-cientificos",
        ("aprovada",),
    ),
    ConjuntoExportacao.RESULTADOS_FINAIS: _Descricao(
        "Resultado final homologado, uma linha por projeto, por trilha e posição",
        "resultados-finais",
        ("situacao", "trilha_codigo"),
    ),
}


@dataclass(frozen=True)
class ExportacaoPronta:
    id: UUID
    nome_do_arquivo: str
    conteudo: AsyncIterator[bytes]


async def _edicao(db: AsyncSession, hackathon_id: UUID) -> None:
    if await get_hackathon_by_id(db, hackathon_id) is None:
        hackathon_nao_encontrado()


async def catalogo(db: AsyncSession, hackathon_id: UUID) -> CatalogoDeExportacoesResponse:
    await _edicao(db, hackathon_id)
    return CatalogoDeExportacoesResponse(
        itens=[
            ExportacaoDisponivel(
                conjunto=conjunto,
                descricao=descricao.descricao,
                caminho=f"exportacoes/{descricao.arquivo}.csv",
                colunas=controller.nomes_das_colunas(conjunto),
                filtros=list(descricao.filtros),
            )
            for conjunto, descricao in DESCRICOES.items()
        ]
    )


async def historico(
    db: AsyncSession,
    hackathon_id: UUID,
    conjunto: ConjuntoExportacao | None,
    limite: int,
    deslocamento: int,
) -> HistoricoDeExportacoesResponse:
    await _edicao(db, hackathon_id)
    total, linhas = await controller.listar_historico(
        db, hackathon_id, conjunto, limite, deslocamento
    )
    return HistoricoDeExportacoesResponse(
        total=total,
        limite=limite,
        deslocamento=deslocamento,
        itens=[
            ExportacaoRegistradaResponse(
                id=linha.id,
                conjunto=linha.conjunto,
                filtros=linha.filtros,
                usuario_id=linha.usuario_id,
                usuario_nome=linha.usuario_nome,
                iniciada_em=linha.iniciada_em,
                concluida_em=linha.concluida_em,
                total_linhas=linha.total_linhas,
                concluida=linha.concluida_em is not None,
            )
            for linha in linhas
        ],
    )


async def _conteudo(exportacao_id: UUID, consulta) -> AsyncIterator[bytes]:
    """Cabeçalho e linhas em UTF-8, um trecho por lote. Fecha o registro depois do último
    trecho: um erro ou uma desconexão antes disso deixa a exportação como incompleta."""
    escritor = EscritorCsv()
    # O cabeçalho sai junto com o primeiro lote (ou sozinho, se não houver linha nenhuma)
    pendente = BOM + escritor.linhas([[coluna.name for coluna in consulta.selected_columns]])
    total = 0
    async with async_session() as db:
        resultado = await db.stream(consulta)
        async for lote in resultado.partitions(TAMANHO_DO_LOTE):
            total += len(lote)
            yield (pendente + escritor.linhas(lote)).encode("utf-8")
            pendente = ""
    if pendente:
        yield pendente.encode("utf-8")
    async with async_session() as db:
        await controller.concluir(db, exportacao_id, total)
        await db.commit()


async def _encadear(primeiro: bytes, resto: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    try:
        yield primeiro
        async for trecho in resto:
            yield trecho
    finally:
        await resto.aclose()  # type: ignore[attr-defined]


def _nome_do_arquivo(conjunto: ConjuntoExportacao, hackathon_id: UUID) -> str:
    agora = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{DESCRICOES[conjunto].arquivo}-{hackathon_id}-{agora}.csv"


async def exportar(
    db: AsyncSession,
    usuario: Usuario,
    hackathon_id: UUID,
    conjunto: ConjuntoExportacao,
    filtro,
) -> ExportacaoPronta:
    """Registra a exportação e devolve o fluxo do arquivo. A primeira consulta ao banco roda
    aqui, antes de a resposta começar: se ela falhar, a rota responde erro em vez de um arquivo
    cortado. Edição inexistente responde 404."""
    await _edicao(db, hackathon_id)
    consulta = CONSULTAS[conjunto](hackathon_id, filtro)
    exportacao = await controller.registrar_inicio(
        db, hackathon_id, usuario.id, conjunto, filtro.como_dict()
    )
    exportacao_id = exportacao.id
    # O andamento e o total de linhas continuam só em `exportacoes_csv`: o evento aponta para lá
    auditoria.registrar(
        db,
        acao=AcaoAuditoria.EXPORTACAO_INICIADA,
        ator=usuario,
        referencia=ReferenciaAuditoria.EXPORTACAO,
        referencia_id=exportacao_id,
        hackathon_id=hackathon_id,
        depois={"conjunto": conjunto, "filtros": filtro.como_dict()},
    )
    await db.commit()

    conteudo = _conteudo(exportacao_id, consulta)
    try:
        primeiro = await anext(conteudo)
    except StopAsyncIteration:  # pragma: no cover - o cabeçalho sempre sai
        primeiro = b""
    return ExportacaoPronta(
        id=exportacao_id,
        nome_do_arquivo=_nome_do_arquivo(conjunto, hackathon_id),
        conteudo=_encadear(primeiro, conteudo),
    )
