from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.db.db import get_session
from app.models import Usuario
from app.schemas.chat_mentoria import (
    LeituraChatCreate,
    LeituraChatResponse,
    MensagemChatCreate,
    MensagemChatResponse,
    NaoLidasChatResponse,
    ResumoChatResponse,
)
from app.security.dependencias import exigir_papeis, usuario_ativo
from app.services import chat_mentoria as service
from app.utils.openapi import respostas_de_erro

router = APIRouter(
    tags=["Chat da mentoria"],
    responses=respostas_de_erro(
        {
            401: "JWT ausente, inválido ou conta desativada.",
            403: "Conta pendente ou perfil sem permissão.",
        }
    ),
)

Db = Annotated[AsyncSession, Depends(get_session)]
UsuarioAtivo = Annotated[Usuario, Depends(usuario_ativo)]
MentorOuParticipante = Annotated[
    Usuario, Depends(exigir_papeis(PapelUsuario.MENTOR, PapelUsuario.PARTICIPANTE))
]
Limite = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[int | None, Query(ge=0)]
ChaveIdempotencia = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
        description=(
            "Opcional. Repetir o pedido com a mesma chave e o mesmo conteúdo devolve a mensagem "
            "já criada (200), sem contar no limite de envio. A mesma chave com outro conteúdo "
            "dá 409."
        ),
    ),
]
EscopoNegado = (
    "Equipe inexistente ou fora da conversa: só o mentor vigente, os integrantes e DEV "
    "participam (mesma resposta nos dois casos, inclusive para gestores)."
)
PREFIXO = "/equipes/{equipe_id}/mentoria/chat"


@router.post(
    f"{PREFIXO}/mensagens",
    response_model=MensagemChatResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": MensagemChatResponse, "description": "Repetição da mesma Idempotency-Key"},
        **respostas_de_erro(
            {
                404: EscopoNegado,
                409: (
                    "Equipe inelegível, edição finalizada ou cancelada, equipe sem mentor "
                    "vigente ou Idempotency-Key com outro conteúdo."
                ),
                422: "Conteúdo vazio ou com mais de 2.000 caracteres.",
                429: "Limite de envio atingido. Retry-After traz os segundos de espera.",
            }
        ),
    },
)
async def enviar_mensagem(
    equipe_id: UUID,
    dados: MensagemChatCreate,
    response: Response,
    db: Db,
    usuario: UsuarioAtivo,
    idempotency_key: ChaveIdempotencia = None,
):
    """Mentor vigente, integrantes confirmados e DEV. O autor vem sempre do JWT.

    Só texto, de 1 a 2.000 caracteres (sem espaços nas pontas). A mensagem é imutável. Os outros
    participantes recebem um aviso in-app agrupado (sem o texto) e nenhum e-mail.
    """
    mensagem, criada = await service.enviar(db, usuario, equipe_id, dados, idempotency_key)
    if not criada:
        response.status_code = status.HTTP_200_OK
    return mensagem


@router.get(
    f"{PREFIXO}/mensagens",
    response_model=list[MensagemChatResponse],
    responses={
        **respostas_de_erro(
            {404: EscopoNegado, 422: "`antes_de` e `depois_de` informados juntos."}
        ),
    },
)
async def listar_mensagens(
    equipe_id: UUID,
    db: Db,
    usuario: UsuarioAtivo,
    limite: Limite = 50,
    antes_de: Cursor = None,
    depois_de: Cursor = None,
):
    """Sempre em ordem cronológica crescente (`seq`) dentro da página.

    Sem cursor, devolve as mais recentes. `antes_de={seq}` pagina para trás (mensagens anteriores
    a essa `seq`) e `depois_de={seq}` serve ao polling (só as novas). Continua disponível com a
    edição encerrada e com o mentor substituído, para quem ainda participa.
    """
    return await service.listar(db, usuario, equipe_id, limite, antes_de, depois_de)


@router.post(
    f"{PREFIXO}/leitura",
    response_model=LeituraChatResponse,
    responses=respostas_de_erro(
        {404: EscopoNegado, 422: "`ate_seq` maior que a última mensagem da equipe."}
    ),
)
async def marcar_como_lido(
    equipe_id: UUID, db: Db, usuario: UsuarioAtivo, dados: LeituraChatCreate | None = None
):
    """Avança o ponteiro de leitura até `ate_seq` (sem ele, até a última mensagem). O ponteiro
    só avança. Funciona com a edição encerrada. Ao ficar sem não lidas, o aviso do chat na
    central de notificações também vira lido."""
    return await service.marcar_lida(db, usuario, equipe_id, dados)


@router.get(
    f"{PREFIXO}/nao-lidas",
    response_model=NaoLidasChatResponse,
    responses=respostas_de_erro({404: EscopoNegado}),
)
async def nao_lidas(equipe_id: UUID, db: Db, usuario: UsuarioAtivo):
    """Contador leve para o polling: mensagens de outras pessoas após o seu ponteiro de leitura
    e a última `seq` da equipe."""
    return await service.nao_lidas(db, usuario, equipe_id)


@router.get(
    "/me/mentoria/chat/resumo",
    response_model=ResumoChatResponse,
    responses=respostas_de_erro({}),
)
async def resumo_do_chat(db: Db, usuario: MentorOuParticipante):
    """Uma linha por equipe em que o usuário participa (mentor vigente ou integrante), com as
    mensagens não lidas e a data da última mensagem, mais o total."""
    return await service.resumo(db, usuario)
