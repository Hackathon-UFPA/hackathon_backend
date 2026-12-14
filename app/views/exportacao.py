from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import (
    CategoriaEquipe,
    ConjuntoExportacao,
    FaseRubrica,
    SituacaoEquipe,
    SituacaoResultadoFinal,
    TipoIntegrante,
)
from app.controllers.exportacao import (
    FiltroAvaliacoes,
    FiltroInscritos,
    FiltroResultadosCientificos,
    FiltroResultadosFinais,
)
from app.db.db import get_session
from app.models import Usuario
from app.schemas.exportacao import (
    AndamentoDasAvaliacoes,
    CatalogoDeExportacoesResponse,
    HistoricoDeExportacoesResponse,
)
from app.security.organizacao import gestor_do_hackathon
from app.security.permissoes import PERFIS_QUE_EXPORTAM_DADOS
from app.services import exportacao as service
from app.utils.openapi import respostas_de_erro

router = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/exportacoes",
    tags=["Exportação CSV"],
    responses=respostas_de_erro(
        {
            401: "Sem token, ou token inválido, vencido ou de conta desativada",
            403: "Perfil sem permissão, conta pendente ou edição de outra organização",
            404: "Edição inexistente",
        }
    ),
)

Db = Annotated[AsyncSession, Depends(get_session)]
Organizador = Annotated[Usuario, Depends(gestor_do_hackathon(*PERFIS_QUE_EXPORTAM_DADOS))]
Limite = Annotated[int, Query(ge=1, le=100, description="Itens por página")]
Deslocamento = Annotated[int, Query(ge=0, description="Itens a pular, para a próxima página")]

ARQUIVO_CSV = {
    200: {
        "description": (
            "Arquivo CSV (RFC 4180, UTF-8 com BOM, linhas terminadas em CRLF), enviado em fluxo "
            "contínuo. O id do registro da exportação vem no cabeçalho `X-Exportacao-Id`."
        ),
        "content": {"text/csv": {"schema": {"type": "string"}}},
    },
    422: {"description": "Filtro inválido"},
}


def _arquivo(exportacao: service.ExportacaoPronta) -> StreamingResponse:
    return StreamingResponse(
        exportacao.conteudo,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{exportacao.nome_do_arquivo}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Exportacao-Id": str(exportacao.id),
        },
    )


@router.get(
    "",
    response_model=CatalogoDeExportacoesResponse,
    summary="Conjuntos que podem ser exportados",
    description=(
        "RF63. Lista cada conjunto, a rota do arquivo, as colunas do cabeçalho e os filtros "
        "aceitos, para a interface montar a escolha do relatório. Organizador da organização "
        "dona da edição (e DEV)."
    ),
)
async def catalogo(hackathon_id: UUID, db: Db, _: Organizador):
    return await service.catalogo(db, hackathon_id)


@router.get(
    "/historico",
    response_model=HistoricoDeExportacoesResponse,
    summary="Histórico das exportações",
    description=(
        "RF63, RNF18. Quem exportou, qual conjunto, com quais filtros, quando e quantas linhas, "
        "da mais recente para a mais antiga. `concluida = false` é a exportação que não terminou "
        "(erro, ou o download foi interrompido). Não guarda os dados exportados."
    ),
    responses=respostas_de_erro({422: "Filtro ou paginação inválidos"}),
)
async def historico(
    hackathon_id: UUID,
    db: Db,
    _: Organizador,
    conjunto: ConjuntoExportacao | None = None,
    limite: Limite = 50,
    deslocamento: Deslocamento = 0,
):
    return await service.historico(db, hackathon_id, conjunto, limite, deslocamento)


@router.get(
    "/inscritos.csv",
    response_class=StreamingResponse,
    responses=ARQUIVO_CSV,
    summary="Exportar inscritos",
    description=(
        "RF63. Uma linha por integrante de equipe da edição: nome, e-mail, dados acadêmicos ou "
        "profissionais, função, situação da equipe e situação do comprovante. É o único conjunto "
        "com dados pessoais de contato. Não traz link de comprovante, motivo de recusa, senha nem "
        "dados de sessão. Filtros combináveis por `situacao_equipe`, `categoria` e "
        "`tipo_integrante`."
    ),
)
async def exportar_inscritos(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    situacao_equipe: SituacaoEquipe | None = None,
    categoria: CategoriaEquipe | None = None,
    tipo_integrante: TipoIntegrante | None = None,
):
    filtro = FiltroInscritos(situacao_equipe, categoria, tipo_integrante)
    exportacao = await service.exportar(
        db, organizador, hackathon_id, ConjuntoExportacao.INSCRITOS, filtro
    )
    return _arquivo(exportacao)


@router.get(
    "/avaliacoes.csv",
    response_class=StreamingResponse,
    responses=ARQUIVO_CSV,
    summary="Exportar avaliações",
    description=(
        "RF63. Uma linha por proposta (fase `PROPOSTA`) ou por projeto final (fase "
        "`PROJETO_FINAL`) com avaliador designado: designados, avaliações enviadas e em "
        "rascunho, nota média das enviadas e contagem de recomendações ou classificações. Não "
        "identifica avaliador e não traz nota individual, parecer nem comentário. Filtros "
        "combináveis por `fase` e `andamento`."
    ),
)
async def exportar_avaliacoes(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    fase: FaseRubrica | None = None,
    andamento: AndamentoDasAvaliacoes | None = None,
):
    filtro = FiltroAvaliacoes(fase, andamento)
    exportacao = await service.exportar(
        db, organizador, hackathon_id, ConjuntoExportacao.AVALIACOES, filtro
    )
    return _arquivo(exportacao)


@router.get(
    "/resultados-cientificos.csv",
    response_class=StreamingResponse,
    responses=ARQUIVO_CSV,
    summary="Exportar o resultado científico",
    description=(
        "RF63, RF31. Retrato do resultado científico homologado, uma linha por proposta, em "
        "ordem de classificação. Antes da homologação o arquivo sai só com o cabeçalho. Filtro "
        "`aprovada`."
    ),
)
async def exportar_resultados_cientificos(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    aprovada: bool | None = None,
):
    filtro = FiltroResultadosCientificos(aprovada)
    exportacao = await service.exportar(
        db, organizador, hackathon_id, ConjuntoExportacao.RESULTADOS_CIENTIFICOS, filtro
    )
    return _arquivo(exportacao)


@router.get(
    "/resultados-finais.csv",
    response_class=StreamingResponse,
    responses=ARQUIVO_CSV,
    summary="Exportar o resultado final",
    description=(
        "RF63, RF52. Retrato do resultado final homologado, uma linha por projeto, por trilha e "
        "posição. A posição sai sempre para o Organizador, mesmo quando a divulgação dela não foi "
        "autorizada. Não traz os pareceres do Comitê Técnico. Antes da homologação o arquivo sai "
        "só com o cabeçalho. Filtros `situacao` e `trilha_codigo`."
    ),
)
async def exportar_resultados_finais(
    hackathon_id: UUID,
    db: Db,
    organizador: Organizador,
    situacao: SituacaoResultadoFinal | None = None,
    trilha_codigo: Annotated[str | None, Query(max_length=100)] = None,
):
    filtro = FiltroResultadosFinais(situacao, trilha_codigo)
    exportacao = await service.exportar(
        db, organizador, hackathon_id, ConjuntoExportacao.RESULTADOS_FINAIS, filtro
    )
    return _arquivo(exportacao)
