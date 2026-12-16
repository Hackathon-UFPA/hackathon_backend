import asyncio
from datetime import UTC, datetime
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.config import settings
from app.const.enums import FinalidadeToken, PapelUsuario, TipoEmail
from app.controllers.token_usuario import invalidar_tokens
from app.controllers.usuario import (
    contar_organizadores_ativos,
    criar_usuario,
    get_usuario,
    listar_usuarios,
    serializar_gestao_de_usuarios,
)
from app.exceptions.auth import (
    acesso_negado,
    gestao_de_mentor_em_rota_propria,
    operacao_sobre_si_mesmo,
    troca_de_papel_nao_permitida,
    ultimo_organizador,
    usuario_nao_encontrado,
)
from app.models import Usuario
from app.schemas.auth import UsuarioAdminCreate
from app.schemas.perfil import UsuarioAdminUpdate
from app.security.organizacao import garantir_hackathon_da_organizacao, mesma_organizacao
from app.security.permissoes import (
    PERFIS_CONVIDADOS_POR_EMAIL,
    perfis_cadastraveis,
    pode_cadastrar,
    pode_gerenciar,
    pode_trocar_papel,
)
from app.security.senha import gerar_hash
from app.services import auditoria
from app.services.email import enfileirar, link_front
from app.services.token_usuario import emitir

NOME_DO_PERFIL = {
    PapelUsuario.COMITE_TECNICO: "Comitê Técnico",
    PapelUsuario.COMITE_CIENTIFICO: "Comitê Científico",
}


def _registrar(
    db: AsyncSession,
    acao: AcaoAuditoria,
    ator: Usuario,
    alvo: Usuario,
    *,
    antes: dict | None = None,
    depois: dict,
) -> None:
    """RF07: a mudança entra na trilha da organização da conta. Participante não tem organização:
    vale a de quem agiu."""
    auditoria.registrar(
        db,
        acao=acao,
        ator=ator,
        referencia=ReferenciaAuditoria.USUARIO,
        referencia_id=alvo.id,
        organizacao_id=alvo.organizacao_id or ator.organizacao_id,
        antes=antes,
        depois=depois,
    )


async def _convidar_para_o_comite(db: AsyncSession, usuario: Usuario) -> None:
    """RF08: o cadastro no comitê manda o convite por e-mail, com um link de uso único para a
    pessoa definir a própria senha. Vencido o link, ela pede outro em `/auth/recuperar-senha`."""
    token, registro = await emitir(
        db, usuario.id, FinalidadeToken.REDEFINICAO_SENHA, settings.COMITE_CONVITE_MINUTOS
    )
    await enfileirar(
        db,
        TipoEmail.DEFINICAO_SENHA,
        destinatario_email=usuario.email,
        destinatario_nome=usuario.nome,
        usuario_id=usuario.id,
        contexto={
            "nome": usuario.nome or NOME_DO_PERFIL[usuario.papel],
            "perfil": NOME_DO_PERFIL[usuario.papel],
            "link": link_front(f"/redefinir-senha#token={token}"),
        },
        chave=f"convite-comite:{registro.id}",
    )


async def cadastrar_usuario_por_perfil(
    db: AsyncSession, quem_cadastra: Usuario, dados: UsuarioAdminCreate
) -> Usuario:
    """RF07/RF08: demais perfis ativos; mentores seguem obrigatoriamente a RN33."""
    if not pode_cadastrar(quem_cadastra.papel, dados.papel):
        acesso_negado()

    if dados.papel == PapelUsuario.MENTOR:
        from app.schemas.mentor import MentorCreate
        from app.services.mentor import cadastrar

        # O convite do mentor é para um hackathon da organização de quem cadastra
        await garantir_hackathon_da_organizacao(db, quem_cadastra, dados.hackathon_id)

        return await cadastrar(
            db,
            quem_cadastra,
            MentorCreate.model_validate(
                dados.model_dump(
                    include={
                        "nome",
                        "email",
                        "empresa_parceira",
                        "area_atuacao",
                        "max_equipes",
                        "hackathon_id",
                    }
                )
            ),
        )

    # Quem é cadastrado por um gestor entra na equipe interna da organização dele. Participante
    # não pertence a organização: ele se inscreve em hackathons de qualquer uma.
    organizacao_id = (
        None if dados.papel == PapelUsuario.PARTICIPANTE else quem_cadastra.organizacao_id
    )
    usuario = await criar_usuario(
        db,
        Usuario(
            **dados.model_dump(exclude={"senha", "email", "hackathon_id"}),
            email=dados.email.lower(),
            organizacao_id=organizacao_id,
            senha_hash=await asyncio.to_thread(gerar_hash, dados.senha) if dados.senha else None,
        ),
    )
    if usuario.papel in PERFIS_CONVIDADOS_POR_EMAIL:
        await _convidar_para_o_comite(db, usuario)
    _registrar(
        db,
        AcaoAuditoria.USUARIO_CADASTRADO,
        quem_cadastra,
        usuario,
        depois={"papel": usuario.papel, "ativo": usuario.ativo},
    )
    await db.commit()
    return usuario


# --- Gestão administrativa (RN24, BE-S5-07) ---


async def _alvo_da_gestao(
    db: AsyncSession, quem_gerencia: Usuario, usuario_id: UUID, *, bloquear: bool = False
) -> Usuario:
    """O usuário a gerenciar, se `quem_gerencia` tem alcance sobre o perfil dele (RN24)."""
    alvo = await get_usuario(db, usuario_id, bloquear=bloquear)
    if alvo is None:
        usuario_nao_encontrado()
    if not mesma_organizacao(quem_gerencia, alvo.organizacao_id):
        # Conta de outra organização: responde como inexistente, sem confirmar que existe
        usuario_nao_encontrado()
    if not pode_gerenciar(quem_gerencia.papel, alvo.papel):
        acesso_negado()
    return alvo


async def listar(
    db: AsyncSession,
    quem_gerencia: Usuario,
    *,
    papel: PapelUsuario | None,
    ativo: bool | None,
    busca: str | None,
    limite: int,
    deslocamento: int,
) -> list[Usuario]:
    """Só aparecem os perfis que `quem_gerencia` pode gerenciar. Se pedir um perfil fora do
    alcance, a resposta é uma lista vazia, e não um erro que confirme a existência."""
    return await listar_usuarios(
        db,
        perfis_cadastraveis(quem_gerencia.papel),
        papel=papel,
        ativo=ativo,
        busca=busca.strip() if busca else None,
        limite=limite,
        deslocamento=deslocamento,
        organizacao_id=quem_gerencia.organizacao_id,
        todas_as_organizacoes=quem_gerencia.papel == PapelUsuario.DEV,
    )


async def consultar(db: AsyncSession, quem_gerencia: Usuario, usuario_id: UUID) -> Usuario:
    return await _alvo_da_gestao(db, quem_gerencia, usuario_id)


async def atualizar(
    db: AsyncSession, quem_gerencia: Usuario, usuario_id: UUID, dados: UsuarioAdminUpdate
) -> Usuario:
    await serializar_gestao_de_usuarios(db)
    alvo = await _alvo_da_gestao(db, quem_gerencia, usuario_id, bloquear=True)
    if alvo.papel == PapelUsuario.MENTOR:
        gestao_de_mentor_em_rota_propria()

    valores = dados.model_dump(exclude_unset=True)
    novo_papel = valores.pop("papel", None)
    papel_anterior = alvo.papel
    # São dados pessoais: a trilha diz quais mudaram, sem guardar os valores
    alterados = sorted(campo for campo, valor in valores.items() if getattr(alvo, campo) != valor)
    if novo_papel is not None and novo_papel != alvo.papel:
        if alvo.id == quem_gerencia.id:
            operacao_sobre_si_mesmo()
        if not pode_gerenciar(quem_gerencia.papel, novo_papel):
            # Escalada de privilégio: ninguém entrega a uma conta um perfil acima do seu alcance
            acesso_negado()
        if not pode_trocar_papel(quem_gerencia.papel, alvo.papel, novo_papel):
            troca_de_papel_nao_permitida()
        if (
            alvo.papel == PapelUsuario.ORGANIZADOR
            and alvo.ativo
            and await contar_organizadores_ativos(db, alvo.organizacao_id) <= 1
        ):
            ultimo_organizador()
        alvo.papel = novo_papel

    for campo, valor in valores.items():
        setattr(alvo, campo, valor)
    alvo.atualizado_em = datetime.now(UTC)
    db.add(alvo)
    mudou_papel = alvo.papel != papel_anterior
    if mudou_papel or alterados:
        _registrar(
            db,
            AcaoAuditoria.USUARIO_ALTERADO,
            quem_gerencia,
            alvo,
            antes={"papel": papel_anterior} if mudou_papel else None,
            depois={
                **({"papel": alvo.papel} if mudou_papel else {}),
                "campos_alterados": [*(["papel"] if mudou_papel else []), *alterados],
            },
        )
    await db.commit()
    return alvo


async def desativar(db: AsyncSession, quem_gerencia: Usuario, usuario_id: UUID) -> Usuario:
    """Bloqueia o acesso na hora (o token passa a dar 401), encerra as sessões e gasta os links
    pendentes de redefinição e de confirmação. O histórico da conta fica preservado."""
    await serializar_gestao_de_usuarios(db)
    alvo = await _alvo_da_gestao(db, quem_gerencia, usuario_id, bloquear=True)
    if alvo.id == quem_gerencia.id:
        operacao_sobre_si_mesmo()
    if alvo.papel == PapelUsuario.MENTOR:
        gestao_de_mentor_em_rota_propria()
    if not alvo.ativo:
        return alvo
    if (
        alvo.papel == PapelUsuario.ORGANIZADOR
        and await contar_organizadores_ativos(db, alvo.organizacao_id) <= 1
    ):
        ultimo_organizador()
    agora = datetime.now(UTC)
    alvo.ativo = False
    alvo.versao_sessao += 1
    alvo.atualizado_em = agora
    db.add(alvo)
    for finalidade in FinalidadeToken:
        await invalidar_tokens(db, alvo.id, finalidade, agora)
    _registrar(
        db,
        AcaoAuditoria.USUARIO_DESATIVADO,
        quem_gerencia,
        alvo,
        antes={"ativo": True},
        depois={"ativo": False},
    )
    await db.commit()
    return alvo


async def reativar(db: AsyncSession, quem_gerencia: Usuario, usuario_id: UUID) -> Usuario:
    await serializar_gestao_de_usuarios(db)
    alvo = await _alvo_da_gestao(db, quem_gerencia, usuario_id, bloquear=True)
    if alvo.papel == PapelUsuario.MENTOR:
        gestao_de_mentor_em_rota_propria()
    if alvo.ativo:
        return alvo
    alvo.ativo = True
    alvo.atualizado_em = datetime.now(UTC)
    db.add(alvo)
    _registrar(
        db,
        AcaoAuditoria.USUARIO_REATIVADO,
        quem_gerencia,
        alvo,
        antes={"ativo": False},
        depois={"ativo": True},
    )
    await db.commit()
    return alvo
