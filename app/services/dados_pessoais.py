from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario
from app.controllers.dados_pessoais import (
    aceites_do_titular,
    comprovantes_do_titular,
    declaracoes_do_titular,
    get_solicitacao,
    get_solicitacao_aberta,
    listar_eventos,
    listar_solicitacoes_da_edicao,
    listar_solicitacoes_do_titular,
    tem_vinculo_na_edicao,
    vinculos_da_equipe,
)
from app.controllers.hackathon import get_hackathon_by_id
from app.models import EventoSolicitacaoDados, SolicitacaoDadosPessoais, Usuario
from app.models.solicitacao_dados import (
    EventoSolicitacaoDadosTipo,
    SituacaoSolicitacaoDados,
    TipoSolicitacaoDados,
)
from app.schemas.dados_pessoais import (
    AceitePessoalResponse,
    ComprovantePessoalResponse,
    DadosPessoaisResponse,
    DeclaracaoPessoalResponse,
    EventoSolicitacaoResponse,
    PerfilPessoalResponse,
    SolicitacaoDadosAdminResponse,
    SolicitacaoDadosResponse,
    VinculoEquipeResponse,
)


async def consultar_meus_dados_pessoais(
    db: AsyncSession, usuario: Usuario
) -> DadosPessoaisResponse:
    vinculos = await vinculos_da_equipe(db, usuario.id)
    declaracoes = await declaracoes_do_titular(db, usuario.id)
    comprovantes = await comprovantes_do_titular(db, usuario.id)
    aceites = await aceites_do_titular(db, usuario.id)
    return DadosPessoaisResponse(
        perfil=PerfilPessoalResponse.model_validate(usuario),
        equipes=[
            VinculoEquipeResponse(
                equipe_id=equipe.id,
                hackathon_id=equipe.hackathon_id,
                equipe_nome=equipe.nome,
                funcao=membro.funcao,
                tipo_integrante=membro.tipo_integrante,
                entrou_em=membro.entrou_em,
            )
            for membro, equipe in vinculos
        ],
        declaracoes=[
            DeclaracaoPessoalResponse(
                id=item.id,
                hackathon_id=item.hackathon_id,
                tipo=item.tipo,
                instituicao=item.instituicao,
                curso=item.curso,
                periodo=item.periodo,
                organizacao=item.organizacao,
                cargo=item.cargo,
                declarada_em=item.declarada_em,
            )
            for item in declaracoes
        ],
        comprovantes=[
            ComprovantePessoalResponse(
                id=item.id,
                hackathon_id=item.hackathon_id,
                arquivo_url=item.arquivo_url,
                tipo_vinculo=item.tipo_vinculo,
                status=item.status,
                motivo_recusa=item.motivo_recusa,
                enviado_em=item.enviado_em,
                validado_em=item.validado_em,
            )
            for item in comprovantes
        ],
        aceites=[
            AceitePessoalResponse(
                id=aceite.id,
                termo_id=termo.id,
                hackathon_id=termo.hackathon_id,
                tipo=termo.tipo,
                versao=termo.versao,
                titulo=termo.titulo,
                aceito_em=aceite.aceito_em,
            )
            for aceite, termo in aceites
        ],
    )


async def _resposta(
    db: AsyncSession, solicitacao: SolicitacaoDadosPessoais, *, admin: bool = False
) -> SolicitacaoDadosResponse | SolicitacaoDadosAdminResponse:
    base = dict(
        id=solicitacao.id,
        protocolo=solicitacao.protocolo,
        hackathon_id=solicitacao.hackathon_id,
        tipo=solicitacao.tipo,
        situacao=solicitacao.situacao,
        criada_em=solicitacao.criada_em,
        respondida_em=solicitacao.respondida_em,
        resposta=solicitacao.resposta,
        historico=[
            EventoSolicitacaoResponse(
                tipo=e.tipo, ocorrido_em=e.ocorrido_em, mensagem=e.mensagem
            )
            for e in await listar_eventos(db, solicitacao.id)
        ],
    )
    if admin:
        return SolicitacaoDadosAdminResponse(
            **base,
            usuario_id=solicitacao.usuario_id,
            respondida_por=solicitacao.respondida_por,
        )
    return SolicitacaoDadosResponse(**base)


async def _exigir_vinculo(db: AsyncSession, usuario: Usuario, hackathon_id: UUID) -> None:
    hackathon = await get_hackathon_by_id(db, hackathon_id)
    if hackathon is None:
        raise HTTPException(404, "Edição não encontrada.")
    interno = usuario.papel in {
        PapelUsuario.ORGANIZADOR,
        PapelUsuario.COMITE_CIENTIFICO,
        PapelUsuario.COMITE_TECNICO,
        PapelUsuario.MENTOR,
    }
    if interno and usuario.organizacao_id == hackathon.organizacao_id:
        return
    if not await tem_vinculo_na_edicao(db, usuario.id, hackathon_id):
        raise HTTPException(403, "Não há vínculo do titular com esta edição.")


async def solicitar_dados(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, tipo: TipoSolicitacaoDados
) -> SolicitacaoDadosResponse:
    usuario_id = usuario.id
    await _exigir_vinculo(db, usuario, hackathon_id)
    existente = await get_solicitacao_aberta(db, usuario_id, hackathon_id, tipo)
    if existente is not None:
        return await _resposta(db, existente)
    id_ = uuid4()
    solicitacao = SolicitacaoDadosPessoais(
        id=id_,
        protocolo=f"LGPD-{id_.hex.upper()}",
        usuario_id=usuario_id,
        hackathon_id=hackathon_id,
        tipo=tipo,
    )
    try:
        db.add(solicitacao)
        await db.flush()
        db.add(
            EventoSolicitacaoDados(
                solicitacao_id=id_,
                tipo=EventoSolicitacaoDadosTipo.CRIADA,
                ator_id=usuario_id,
                mensagem="Solicitação registrada pelo titular.",
            )
        )
        await db.flush()
        await db.refresh(solicitacao)
        resposta = await _resposta(db, solicitacao)
        await db.commit()
        return resposta
    except IntegrityError:
        await db.rollback()
        # O índice parcial resolve dois pedidos simultâneos do mesmo tipo na mesma edição.
        existente = await get_solicitacao_aberta(db, usuario_id, hackathon_id, tipo)
        if existente is not None:
            return await _resposta(db, existente)
        raise
    except Exception:
        await db.rollback()
        raise


async def listar_minhas_solicitacoes(
    db: AsyncSession, usuario: Usuario, limite: int, deslocamento: int
) -> list[SolicitacaoDadosResponse]:
    return [
        await _resposta(db, item)
        for item in await listar_solicitacoes_do_titular(db, usuario.id, limite, deslocamento)
    ]


async def consultar_minha_solicitacao(
    db: AsyncSession, usuario: Usuario, solicitacao_id: UUID
) -> SolicitacaoDadosResponse:
    solicitacao = await get_solicitacao(db, solicitacao_id, usuario_id=usuario.id)
    if solicitacao is None:
        raise HTTPException(404, "Solicitação não encontrada.")
    return await _resposta(db, solicitacao)


async def listar_solicitacoes_admin(
    db: AsyncSession,
    hackathon_id: UUID,
    situacao: SituacaoSolicitacaoDados | None,
    limite: int,
    deslocamento: int,
) -> list[SolicitacaoDadosAdminResponse]:
    if await get_hackathon_by_id(db, hackathon_id) is None:
        raise HTTPException(404, "Edição não encontrada.")
    return [
        await _resposta(db, item, admin=True)
        for item in await listar_solicitacoes_da_edicao(
            db, hackathon_id, situacao, limite, deslocamento
        )
    ]


async def consultar_solicitacao_admin(
    db: AsyncSession, hackathon_id: UUID, solicitacao_id: UUID
) -> SolicitacaoDadosAdminResponse:
    solicitacao = await get_solicitacao(db, solicitacao_id, hackathon_id=hackathon_id)
    if solicitacao is None:
        raise HTTPException(404, "Solicitação não encontrada nesta edição.")
    return await _resposta(db, solicitacao, admin=True)


async def responder_solicitacao(
    db: AsyncSession,
    organizador: Usuario,
    hackathon_id: UUID,
    solicitacao_id: UUID,
    resposta_texto: str,
) -> SolicitacaoDadosAdminResponse:
    try:
        solicitacao = await get_solicitacao(
            db, solicitacao_id, hackathon_id=hackathon_id, bloquear=True
        )
        if solicitacao is None:
            raise HTTPException(404, "Solicitação não encontrada nesta edição.")
        if solicitacao.situacao != SituacaoSolicitacaoDados.ABERTA:
            raise HTTPException(409, "A solicitação já foi respondida.")
        agora = datetime.now(UTC).replace(tzinfo=None)
        solicitacao.situacao = SituacaoSolicitacaoDados.RESPONDIDA
        solicitacao.respondida_em = agora
        solicitacao.respondida_por = organizador.id
        solicitacao.resposta = resposta_texto
        db.add(solicitacao)
        db.add(
            EventoSolicitacaoDados(
                solicitacao_id=solicitacao.id,
                tipo=EventoSolicitacaoDadosTipo.RESPONDIDA,
                ator_id=organizador.id,
                ocorrido_em=agora,
                mensagem=resposta_texto,
            )
        )
        await db.flush()
        resposta = await _resposta(db, solicitacao, admin=True)
        await db.commit()
        return resposta
    except Exception:
        await db.rollback()
        raise
