import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import CAMPOS_DO_MENTOR, AcaoAuditoria, ReferenciaAuditoria
from app.const.config import settings
from app.const.enums import PapelUsuario, SituacaoConta, TipoEmail
from app.controllers import mentor as controller
from app.controllers.termo import listar_aceites, registrar_aceites
from app.controllers.usuario import criar_usuario, get_usuario_by_email
from app.exceptions.auth import email_ja_cadastrado
from app.exceptions.mentor import convite_invalido, mentor_inelegivel, mentor_nao_encontrado
from app.models import ConviteMentor, Hackathon, Usuario
from app.schemas.mentor import (
    ConviteMentorAdminResponse,
    MentorAtivacao,
    MentorCreate,
    MentorUpdate,
)
from app.security.senha import gerar_hash
from app.services import auditoria
from app.services.email import enfileirar, link_front
from app.services.termo import termos_vigentes_do_hackathon, validar_termos_aceitos


def agora_utc() -> datetime:
    return datetime.now(UTC)


async def consultar(db: AsyncSession, mentor_id: UUID, *, bloquear: bool = False) -> Usuario:
    mentor = await controller.get_mentor(db, mentor_id, bloquear=bloquear)
    if mentor is None:
        mentor_nao_encontrado()
    return mentor


async def convidar(db: AsyncSession, mentor: Usuario, hackathon_id: UUID) -> None:
    await termos_vigentes_do_hackathon(db, hackathon_id)
    agora = agora_utc()
    await controller.invalidar_convites(db, mentor.id, agora, hackathon_id)
    token = secrets.token_urlsafe(32)
    convite = ConviteMentor(
        usuario_id=mentor.id,
        hackathon_id=hackathon_id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expira_em=agora + timedelta(minutes=settings.MENTOR_CONVITE_MINUTOS),
    )
    await controller.salvar_convite(db, convite)
    convite.email_enfileirado = await enfileirar(
        db,
        TipoEmail.DEFINICAO_SENHA,
        destinatario_email=mentor.email,
        destinatario_nome=mentor.nome,
        usuario_id=mentor.id,
        contexto={
            "nome": mentor.nome,
            "perfil": "Mentor",
            "link": link_front(f"/mentores/ativacao#token={token}&hackathon_id={hackathon_id}"),
        },
        chave=f"convite-mentor:{convite.id}",
    )
    db.add(convite)


async def cadastrar(db: AsyncSession, quem_cadastra: Usuario, dados: MentorCreate) -> Usuario:
    """O mentor entra na equipe interna da organização dona do hackathon do convite, que é a de
    quem cadastra (a rota já conferiu isso; DEV pode cadastrar para qualquer organização)."""
    await termos_vigentes_do_hackathon(db, dados.hackathon_id)
    hackathon = await db.get(Hackathon, dados.hackathon_id)
    mentor = await criar_usuario(
        db,
        Usuario(
            **dados.model_dump(exclude={"email", "hackathon_id"}),
            email=dados.email.lower(),
            papel=PapelUsuario.MENTOR,
            organizacao_id=hackathon.organizacao_id if hackathon else quem_cadastra.organizacao_id,
            ativo=False,
            criado_em=agora_utc(),
        ),
    )
    await convidar(db, mentor, dados.hackathon_id)
    auditoria.registrar(
        db,
        acao=AcaoAuditoria.MENTOR_CADASTRADO,
        ator=quem_cadastra,
        referencia=ReferenciaAuditoria.MENTOR,
        referencia_id=mentor.id,
        organizacao_id=mentor.organizacao_id,
        hackathon_id=dados.hackathon_id,
        depois=auditoria.retrato(mentor, CAMPOS_DO_MENTOR),
    )
    await db.commit()
    return mentor


async def editar(db: AsyncSession, mentor_id: UUID, dados: MentorUpdate, ator: Usuario) -> Usuario:
    mentor = await consultar(db, mentor_id, bloquear=True)
    antes = mentor.model_dump()
    valores = dados.model_dump(exclude_unset=True, exclude={"hackathon_id"})
    if dados.max_equipes is not None:
        from app.controllers.atribuicao_mentor import contar_vigentes

        if dados.max_equipes < await contar_vigentes(db, mentor.id):
            raise HTTPException(409, "A capacidade não pode ser inferior às atribuições vigentes.")
    mudou_email = False
    if "email" in valores:
        email = valores["email"].lower()
        existente = await get_usuario_by_email(db, email)
        if existente is not None and existente.id != mentor.id:
            email_ja_cadastrado()
        if email != mentor.email.lower():
            if dados.hackathon_id is None:
                raise HTTPException(422, "Informe a edição do novo convite ao alterar o e-mail.")
            await termos_vigentes_do_hackathon(db, dados.hackathon_id)
            await controller.invalidar_convites(db, mentor.id, agora_utc())
            # Um novo endereço precisa comprovar sua posse pelo convite.
            mentor.ativo = False
            mentor.mentor_perfil_concluido_em = None
            mentor.mentor_ativado_em = None
            mentor.senha_hash = None
            mentor.email = email
            mudou_email = True
        valores["email"] = email
    for campo, valor in valores.items():
        setattr(mentor, campo, valor)
    mentor.atualizado_em = agora_utc()
    db.add(mentor)
    # Reutiliza o tratamento de colisões do índice case insensitive, inclusive em corrida.
    await criar_usuario(db, mentor)
    if mudou_email:
        await convidar(db, mentor, dados.hackathon_id)
    # Nome e e-mail são dados pessoais: a trilha diz que mudaram, sem guardar os valores.
    alterados = sorted(
        campo
        for campo in {*CAMPOS_DO_MENTOR, "nome", "email"}
        if antes[campo] != getattr(mentor, campo)
    )
    if alterados:
        visiveis = [campo for campo in alterados if campo in CAMPOS_DO_MENTOR]
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.MENTOR_ALTERADO,
            ator=ator,
            referencia=ReferenciaAuditoria.MENTOR,
            referencia_id=mentor.id,
            organizacao_id=mentor.organizacao_id,
            antes={campo: antes[campo] for campo in visiveis},
            depois={**auditoria.retrato(mentor, visiveis), "campos_alterados": alterados},
        )
    await db.commit()
    return mentor


async def reenviar_convite(db: AsyncSession, mentor_id: UUID, hackathon_id: UUID) -> Usuario:
    mentor = await consultar(db, mentor_id, bloquear=True)
    await convidar(db, mentor, hackathon_id)
    await db.commit()
    return mentor


async def validar_convite(
    db: AsyncSession, token: str, hackathon_id: UUID
) -> tuple[Usuario, ConviteMentor]:
    convite = await controller.get_convite(db, hashlib.sha256(token.encode()).hexdigest())
    if convite is None:
        convite_invalido()
    # A mesma trava serializa ativação, reenvio, edição e desativação.
    mentor = await consultar(db, convite.usuario_id, bloquear=True)
    await db.refresh(convite)
    if (
        convite.utilizado_em is not None
        or convite.expira_em <= agora_utc()
        or convite.hackathon_id is None
    ):
        convite_invalido()
    if convite.hackathon_id != hackathon_id:
        raise HTTPException(409, "A edição informada não corresponde à edição do convite.")
    return mentor, convite


async def ativar_por_convite(db: AsyncSession, dados: MentorAtivacao) -> Usuario:
    mentor, convite = await validar_convite(db, dados.token, dados.hackathon_id)
    ids = await validar_termos_aceitos(db, convite.hackathon_id, dados.termos_ids)
    if dados.senha is not None:
        mentor.senha_hash = await asyncio.to_thread(gerar_hash, dados.senha)
    elif mentor.senha_hash is None:
        raise HTTPException(422, "Defina a senha para concluir a ativação.")
    for campo in ("nome", "empresa_parceira", "area_atuacao"):
        setattr(mentor, campo, getattr(dados, campo))
    if not mentor.max_equipes or mentor.max_equipes <= 0:
        mentor_inelegivel()
    await registrar_aceites(db, mentor.id, ids)
    agora = agora_utc()
    mentor.mentor_perfil_concluido_em = agora
    mentor.mentor_ativado_em = mentor.mentor_ativado_em or agora
    mentor.atualizado_em = agora
    mentor.ativo = True
    mentor.situacao_conta = SituacaoConta.ATIVA
    convite.utilizado_em = agora
    db.add_all([mentor, convite])
    auditoria.registrar(
        db,
        acao=AcaoAuditoria.MENTOR_ATIVADO,
        ator=mentor,
        referencia=ReferenciaAuditoria.MENTOR,
        referencia_id=mentor.id,
        organizacao_id=mentor.organizacao_id,
        hackathon_id=convite.hackathon_id,
        depois={"ativo": True},
    )
    await db.commit()
    return mentor


async def validar_elegibilidade(
    db: AsyncSession, mentor_id: UUID, hackathon_id: UUID, *, exigir_ativo: bool = True
) -> Usuario:
    """BE-S5-11: mantém a trava até o commit da atribuição e verifica perfil/termos.

    O chamador deve contar atribuições sob esta trava, conferir max_equipes e garantir
    uma única atribuição ativa por equipe na mesma transação.
    """
    mentor = await consultar(db, mentor_id, bloquear=True)
    if (
        (exigir_ativo and not mentor.ativo)
        or not mentor.mentor_perfil_concluido_em
        or not mentor.mentor_ativado_em
        or not mentor.senha_hash
        or not all((mentor.nome, mentor.empresa_parceira, mentor.area_atuacao, mentor.max_equipes))
        or mentor.max_equipes <= 0
    ):
        mentor_inelegivel()
    termos = await termos_vigentes_do_hackathon(db, hackathon_id)
    ids = await validar_termos_aceitos(db, hackathon_id, [termo.id for termo in termos])
    aceites = await listar_aceites(db, mentor.id, ids)
    if {aceite.termo_id for aceite in aceites} != set(ids):
        mentor_inelegivel()
    return mentor


async def reativar(db: AsyncSession, mentor_id: UUID, hackathon_id: UUID, ator: Usuario) -> Usuario:
    mentor = await validar_elegibilidade(db, mentor_id, hackathon_id, exigir_ativo=False)
    if not mentor.ativo:
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.MENTOR_REATIVADO,
            ator=ator,
            referencia=ReferenciaAuditoria.MENTOR,
            referencia_id=mentor.id,
            organizacao_id=mentor.organizacao_id,
            hackathon_id=hackathon_id,
            antes={"ativo": False},
            depois={"ativo": True},
        )
    mentor.ativo = True
    mentor.atualizado_em = agora_utc()
    db.add(mentor)
    await db.commit()
    return mentor


async def desativar(db: AsyncSession, mentor_id: UUID, ator: Usuario) -> Usuario:
    mentor = await consultar(db, mentor_id, bloquear=True)
    if mentor.ativo:
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.MENTOR_DESATIVADO,
            ator=ator,
            referencia=ReferenciaAuditoria.MENTOR,
            referencia_id=mentor.id,
            organizacao_id=mentor.organizacao_id,
            antes={"ativo": True},
            depois={"ativo": False},
        )
    mentor.ativo = False
    mentor.atualizado_em = agora_utc()
    await controller.invalidar_convites(db, mentor.id, agora_utc())
    db.add(mentor)
    await db.commit()
    return mentor


async def listar_convites(
    db: AsyncSession, mentor_id: UUID, limite: int, deslocamento: int
) -> list[ConviteMentorAdminResponse]:
    await consultar(db, mentor_id)
    pares = await controller.listar_convites(db, mentor_id, limite, deslocamento)
    return [
        ConviteMentorAdminResponse(
            id=convite.id,
            hackathon_id=convite.hackathon_id,
            criado_em=convite.criado_em,
            expira_em=convite.expira_em,
            encerrado_em=convite.utilizado_em,
            email_enfileirado=convite.email_enfileirado,
            status_email=email.status if email else None,
            cancelado_em=email.cancelado_em if email else None,
            pendencia_administrativa=(
                convite.utilizado_em is None
                and (
                    not convite.email_enfileirado
                    or email is None
                    or email.status == "FALHA"
                    or convite.expira_em <= agora_utc()
                )
            ),
        )
        for convite, email in pares
    ]
