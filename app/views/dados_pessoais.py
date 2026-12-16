from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario, SituacaoSolicitacaoDados
from app.db.db import get_session
from app.models import Usuario
from app.schemas.dados_pessoais import (
    DadosPessoaisResponse,
    RespostaSolicitacaoCreate,
    SolicitacaoDadosAdminResponse,
    SolicitacaoDadosCreate,
    SolicitacaoDadosResponse,
)
from app.security.cache import nao_armazenar_resposta
from app.security.dependencias import usuario_atual
from app.security.organizacao import gestor_do_hackathon
from app.services import dados_pessoais as servico
from app.utils.openapi import respostas_de_erro

router_titular = APIRouter(
    prefix="/me", tags=["Dados pessoais"], dependencies=[Depends(nao_armazenar_resposta)]
)
router_admin = APIRouter(
    prefix="/admin/hackathons/{hackathon_id}/solicitacoes-dados",
    tags=["Dados pessoais"],
    dependencies=[Depends(nao_armazenar_resposta)],
)
ORGANIZADOR = gestor_do_hackathon(PapelUsuario.ORGANIZADOR)


@router_titular.get(
    "/dados-pessoais",
    response_model=DadosPessoaisResponse,
    summary="Consultar meus dados pessoais, vínculos e aceites",
    responses=respostas_de_erro({401: "Sem autenticação"}),
)
async def meus_dados_pessoais(
    db: AsyncSession = Depends(get_session), usuario: Usuario = Depends(usuario_atual)
):
    """Devolve os dados que a plataforma guarda da própria conta, com vínculos e aceites de termos.
    Não recebe identificador: sempre é a conta autenticada."""
    return await servico.consultar_meus_dados_pessoais(db, usuario)


@router_titular.post(
    "/solicitacoes-dados",
    response_model=SolicitacaoDadosResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Solicitar acesso ou exclusão de dados pessoais",
    description=(
        "Registra uma solicitação vinculada a uma edição com a qual o titular tem vínculo. "
        "Um pedido aberto do mesmo tipo na mesma edição devolve o mesmo protocolo. "
        "O pedido de exclusão não executa exclusão automática."
    ),
    responses=respostas_de_erro(
        {401: "Sem autenticação", 403: "Sem vínculo com a edição", 404: "Edição inexistente"}
    ),
)
async def solicitar_dados(
    dados: SolicitacaoDadosCreate,
    db: AsyncSession = Depends(get_session),
    usuario: Usuario = Depends(usuario_atual),
):
    return await servico.solicitar_dados(db, usuario, dados.hackathon_id, dados.tipo)


@router_titular.get(
    "/solicitacoes-dados",
    response_model=list[SolicitacaoDadosResponse],
    summary="Minhas solicitações de dados pessoais",
    responses=respostas_de_erro({401: "Sem autenticação"}),
)
async def minhas_solicitacoes(
    limite: int = Query(default=50, ge=1, le=100),
    deslocamento: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_session),
    usuario: Usuario = Depends(usuario_atual),
):
    """Lista as solicitações de acesso ou exclusão abertas pela própria conta, com paginação."""
    return await servico.listar_minhas_solicitacoes(db, usuario, limite, deslocamento)


@router_titular.get(
    "/solicitacoes-dados/{solicitacao_id}",
    response_model=SolicitacaoDadosResponse,
    summary="Consultar uma solicitação minha",
    responses=respostas_de_erro({401: "Sem autenticação", 404: "Solicitação inexistente"}),
)
async def minha_solicitacao(
    solicitacao_id: UUID,
    db: AsyncSession = Depends(get_session),
    usuario: Usuario = Depends(usuario_atual),
):
    """Devolve uma solicitação aberta pela própria conta. 404 se ela não existe ou é de outra
    pessoa."""
    return await servico.consultar_minha_solicitacao(db, usuario, solicitacao_id)


@router_admin.get(
    "",
    response_model=list[SolicitacaoDadosAdminResponse],
    summary="Solicitações de dados pessoais da edição",
    responses=respostas_de_erro(
        {401: "Sem autenticação", 403: "Sem acesso à edição", 404: "Edição inexistente"}
    ),
)
async def solicitacoes_da_edicao(
    hackathon_id: UUID,
    situacao: SituacaoSolicitacaoDados | None = Query(default=None),
    limite: int = Query(default=50, ge=1, le=100),
    deslocamento: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    """Lista as solicitações de titulares da edição, com filtro por situação e paginação. Acesso:
    Organizador da edição."""
    return await servico.listar_solicitacoes_admin(db, hackathon_id, situacao, limite, deslocamento)


@router_admin.get(
    "/{solicitacao_id}",
    response_model=SolicitacaoDadosAdminResponse,
    summary="Consultar solicitação da edição",
    responses=respostas_de_erro(
        {401: "Sem autenticação", 403: "Sem acesso à edição", 404: "Solicitação inexistente"}
    ),
)
async def solicitacao_da_edicao(
    hackathon_id: UUID,
    solicitacao_id: UUID,
    db: AsyncSession = Depends(get_session),
    _: Usuario = Depends(ORGANIZADOR),
):
    """Devolve uma solicitação de titular da edição. Acesso: Organizador da edição."""
    return await servico.consultar_solicitacao_admin(db, hackathon_id, solicitacao_id)


@router_admin.post(
    "/{solicitacao_id}/responder",
    response_model=SolicitacaoDadosAdminResponse,
    summary="Registrar resposta administrativa à solicitação",
    description="Grava a resposta e o evento histórico; não executa exclusão nem anonimização.",
    responses=respostas_de_erro(
        {
            401: "Sem autenticação",
            403: "Sem acesso à edição",
            404: "Solicitação inexistente",
            409: "Solicitação já respondida",
        }
    ),
)
async def responder(
    hackathon_id: UUID,
    solicitacao_id: UUID,
    dados: RespostaSolicitacaoCreate,
    db: AsyncSession = Depends(get_session),
    organizador: Usuario = Depends(ORGANIZADOR),
):
    return await servico.responder_solicitacao(
        db, organizador, hackathon_id, solicitacao_id, dados.resposta
    )
