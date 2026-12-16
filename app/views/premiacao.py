from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.premiacao import (
    AprovacaoPremiacaoCreate,
    AtribuicaoPremioCreate,
    HistoricoPremiacaoResponse,
    PremiacaoResponse,
    PremioCreate,
    PremioResponse,
    PremioUpdate,
)
from app.security.organizacao import gestor_do_hackathon
from app.services.premiacao import (
    aprovar_premiacao,
    atribuir_premio,
    atualizar_premio,
    consultar_historico,
    consultar_premiacao,
    criar_premio,
    remover_atribuicao,
    remover_premio,
)
from app.utils.openapi import respostas_de_erro

router = APIRouter(prefix="/admin/hackathons/{hackathon_id}", tags=["Premiações"])
ORGANIZADOR = gestor_do_hackathon(PapelUsuario.ORGANIZADOR)

ERROS_BASE = {401: "Sem autenticação", 403: "Sem acesso à edição", 404: "Edição inexistente"}


@router.get(
    "/premiacao",
    response_model=PremiacaoResponse,
    summary="Consultar a premiação da edição",
    description=(
        "BE-S7-02. Catálogo de prêmios por trilha, vencedores e estado da decisão. Apenas o "
        "Organizador consulta; nada é divulgado às equipes nem ao público neste card."
    ),
    responses=respostas_de_erro(ERROS_BASE),
)
async def premiacao(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await consultar_premiacao(db, hackathon_id)


@router.get(
    "/premiacao/historico",
    response_model=HistoricoPremiacaoResponse,
    summary="Consultar o histórico da premiação",
    description=(
        "Auditoria em ordem cronológica: quem criou, alterou, removeu ou atribuiu cada prêmio e "
        "quando a decisão foi aprovada. Os eventos não podem ser alterados."
    ),
    responses=respostas_de_erro(ERROS_BASE),
)
async def historico(
    hackathon_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    return await consultar_historico(db, hackathon_id)


@router.post(
    "/premios",
    response_model=PremioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar um prêmio no catálogo da trilha",
    description=(
        "A trilha deve ser uma das premiáveis (`IDEIAS_INOVADORAS` ou `PRODUTOS_STARTUPS`). "
        "Não há dois prêmios com o mesmo nome na mesma trilha e edição, ignorando caixa. "
        "Repetir exatamente o mesmo pedido devolve o prêmio existente com 200 e não gera novo "
        "evento; mesmo nome com outro conteúdo responde 409."
    ),
    responses=respostas_de_erro(
        {
            **ERROS_BASE,
            409: "Nome já usado na trilha, premiação aprovada ou edição cancelada",
            422: "Trilha inválida, valor negativo ou corpo malformado",
        }
    ),
)
async def criar(
    hackathon_id: UUID,
    dados: PremioCreate,
    resposta: Response,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    premio, criado = await criar_premio(db, organizador, hackathon_id, dados)
    if not criado:
        resposta.status_code = status.HTTP_200_OK
    return premio


@router.patch(
    "/premios/{premio_id}",
    response_model=PremioResponse,
    summary="Alterar nome, descrição ou valor de um prêmio",
    description=(
        "A trilha não muda. Só os campos enviados são alterados, e repetir a mesma alteração não "
        "gera evento. Bloqueado depois da aprovação."
    ),
    responses=respostas_de_erro(
        {
            **ERROS_BASE,
            409: "Nome já usado na trilha, premiação aprovada ou edição cancelada",
            422: "Corpo malformado ou sem nenhum campo",
        }
    ),
)
async def atualizar(
    hackathon_id: UUID,
    premio_id: UUID,
    dados: PremioUpdate,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    return await atualizar_premio(db, organizador, hackathon_id, premio_id, dados)


@router.delete(
    "/premios/{premio_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Excluir um prêmio sem vencedor",
    description=(
        "Prêmio já atribuído exige remover a atribuição antes. A exclusão fica no histórico."
    ),
    responses=respostas_de_erro(
        {**ERROS_BASE, 409: "Prêmio atribuído, premiação aprovada ou edição cancelada"}
    ),
)
async def excluir(
    hackathon_id: UUID,
    premio_id: UUID,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    await remover_premio(db, organizador, hackathon_id, premio_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/premios/{premio_id}/atribuicao",
    response_model=PremioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Atribuir o prêmio a um finalista",
    description=(
        "Exige a seleção de finalistas concluída (BE-S7-01). O finalista deve ser da mesma trilha "
        "do prêmio. Cada prêmio tem um vencedor e cada finalista recebe um prêmio (provisório "
        "até a Q15). Repetir o mesmo par devolve 200 sem novo evento."
    ),
    responses=respostas_de_erro(
        {
            **ERROS_BASE,
            409: (
                "Finalista de outra trilha, prêmio ou finalista já atribuídos, seleção não "
                "concluída, premiação aprovada ou edição cancelada"
            ),
            422: "Corpo malformado",
        }
    ),
)
async def atribuir(
    hackathon_id: UUID,
    premio_id: UUID,
    dados: AtribuicaoPremioCreate,
    resposta: Response,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    premio, criada = await atribuir_premio(db, organizador, hackathon_id, premio_id, dados)
    if not criada:
        resposta.status_code = status.HTTP_200_OK
    return premio


@router.delete(
    "/premios/{premio_id}/atribuicao",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remover a atribuição de um prêmio",
    responses=respostas_de_erro(
        {
            **ERROS_BASE,
            409: "Premiação aprovada ou edição cancelada",
        }
    ),
)
async def desatribuir(
    hackathon_id: UUID,
    premio_id: UUID,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    """Desfaz o vínculo entre o prêmio e o finalista. Só é possível antes de a premiação ser
    aprovada. Acesso: Organizador da edição."""
    await remover_atribuicao(db, organizador, hackathon_id, premio_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/premiacao/aprovar",
    response_model=PremiacaoResponse,
    summary="Registrar a decisão do Organizador que aprova a premiação",
    description=(
        "Exige a seleção de finalistas concluída e ao menos um prêmio atribuído. A decisão é "
        "única e congela catálogo e atribuições. Repetir o mesmo pedido devolve a decisão "
        "existente; outra observação responde 409. A divulgação fica para o card seguinte."
    ),
    responses=respostas_de_erro(
        {
            **ERROS_BASE,
            409: "Sem atribuições, seleção não concluída, edição cancelada ou outra decisão",
            422: "Corpo malformado",
        }
    ),
)
async def aprovar(
    hackathon_id: UUID,
    dados: AprovacaoPremiacaoCreate,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    return await aprovar_premiacao(db, organizador, hackathon_id, dados)
