from collections.abc import AsyncIterable, Awaitable, Callable
from datetime import datetime
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import PapelUsuario, SituacaoEquipe, StatusHackathon, TipoMarcoMentoria
from app.controllers import feedback_mentoria as feedbacks
from app.controllers import mentoria as controller
from app.controllers.atribuicao_mentor import equipe_aprovada, vigente
from app.controllers.conteudo import get_item, listar_itens
from app.controllers.equipe import get_equipe_by_id, get_hackathon_id_da_equipe
from app.controllers.hackathon import get_hackathon_compartilhado
from app.controllers.membro_equipe import get_membro, get_membro_no_hackathon
from app.exceptions.atribuicao_mentor import conflito_mentoria
from app.exceptions.auth import acesso_negado
from app.exceptions.conteudo import item_nao_encontrado
from app.exceptions.convite import equipe_nao_encontrada, hackathon_nao_encontrado
from app.exceptions.db import erro_de_integridade_sql
from app.models import (
    EntregaMentoria,
    Equipe,
    Hackathon,
    MarcoMentoria,
    SubmissaoFinal,
    Usuario,
    VerificacaoRepositorio,
    VersaoSubmissaoFinal,
)
from app.schemas.mentoria import (
    ArtefatosSubmissaoFinalResponse,
    EntregaMentoriaCreate,
    MarcoMentoriaCreate,
    MarcoMentoriaUpdate,
    RelatorioFinalResponse,
    RepositorioFinalResponse,
    SubmissaoFinalResponse,
)
from app.security.organizacao import mesma_organizacao
from app.services import auditoria
from app.services.atribuicao_mentor import exigir_edicao_nao_encerrada
from app.services.conteudo import agora_utc, edicao
from app.services.convite import exigir_lider
from app.services.hackathon import obter_acessivel
from app.services.notificacao_mentoria import (
    avisar_entrega_parcial,
    avisar_prazo_alterado,
    avisar_submissao_final,
)
from app.validations.inscricao import como_utc
from app.validations.submissao_final import ler_relatorio_pdf, validar_repositorio

GESTORES_MENTORIA = (PapelUsuario.COMITE_CIENTIFICO, PapelUsuario.ORGANIZADOR)


def _gestor_da_edicao(usuario: Usuario, hackathon: Hackathon) -> bool:
    return usuario.papel in GESTORES_MENTORIA and mesma_organizacao(
        usuario, hackathon.organizacao_id
    )


def _inicio_mentoria(hackathon: Hackathon) -> datetime | None:
    datas = (hackathon.data_inicio, hackathon.propostas_fim, hackathon.treinamento_concluido_em)
    return max((como_utc(data) for data in datas if data is not None), default=None)


def _validar_prazo_edicao(hackathon: Hackathon, data_limite: datetime) -> None:
    inicio = _inicio_mentoria(hackathon)
    if inicio is not None and data_limite < inicio:
        conflito_mentoria("O prazo do marco é anterior ao início possível da mentoria da edição.")
    if hackathon.data_fim is not None and data_limite > como_utc(hackathon.data_fim):
        conflito_mentoria("O prazo do marco é posterior ao fim da edição.")


async def _validar_calendario(db: AsyncSession, hackathon: Hackathon, marco: MarcoMentoria) -> None:
    _validar_prazo_edicao(hackathon, marco.data_limite)
    final = await controller.ultimo_marco(db, hackathon.id, TipoMarcoMentoria.FINAL, marco.id)
    posicao = (marco.data_limite, marco.ordem)
    if marco.tipo == TipoMarcoMentoria.FINAL:
        if final is not None:
            conflito_mentoria("A edição já possui um marco de entrega final.")
        parcial = await controller.ultimo_marco(
            db, hackathon.id, TipoMarcoMentoria.PARCIAL, marco.id
        )
        if parcial is not None and posicao <= (parcial.data_limite, parcial.ordem):
            conflito_mentoria("O marco final deve vir após todos os marcos parciais.")
    elif final is not None and posicao >= (final.data_limite, final.ordem):
        conflito_mentoria("Um marco parcial deve vir antes do marco final.")


async def _confirmar(
    db: AsyncSession,
    *,
    submissao_final: SubmissaoFinal | None = None,
    avisar: Callable[[], Awaitable[None]] | None = None,
) -> None:
    """`avisar` roda na mesma transação, depois de gravar o fato: um conflito de unicidade das
    escritas cai no tratamento abaixo, e uma falha do aviso em si não derruba a operação."""
    try:
        if submissao_final is not None:
            await db.flush()
            db.add(submissao_final)
        if avisar is not None:
            await db.flush()
            await avisar()
        await db.commit()
    except IntegrityError as erro:
        await db.rollback()
        mensagem = str(erro.orig)
        if "versoes_submissao_final_enviado_por_chave_idempotencia_key" in mensagem:
            conflito_mentoria("Chave de idempotência reutilizada com outro conteúdo.")
        if "uq_marcos_mentoria_final" in mensagem:
            conflito_mentoria("A edição já possui um marco de entrega final.")
        if "uq_entregas_mentoria_marco_equipe" in mensagem:
            conflito_mentoria("A equipe já registrou uma entrega para este marco.")
        if "uq_submissoes_finais_proposta" in mensagem:
            conflito_mentoria("A equipe já registrou sua submissão final.")
        if "fk_entregas_mentoria_marco_edicao" in mensagem:
            conflito_mentoria("A operação conflita com entregas vinculadas ao marco.")
        erro_de_integridade_sql(erro)


async def _marco(db: AsyncSession, hackathon_id: UUID, marco_id: UUID) -> MarcoMentoria:
    marco = await get_item(db, MarcoMentoria, hackathon_id, marco_id)
    if marco is None:
        item_nao_encontrado("Marco")
    return marco


async def _edicao_para_alterar_marcos(db: AsyncSession, hackathon_id: UUID) -> Hackathon:
    # O FOR UPDATE espera os envios com FOR SHARE antes de consultar marcos ou entregas.
    hackathon = await edicao(db, hackathon_id, travar=True)
    exigir_edicao_nao_encerrada(hackathon)
    return hackathon


async def criar_marco(
    db: AsyncSession, hackathon_id: UUID, dados: MarcoMentoriaCreate
) -> MarcoMentoria:
    hackathon = await _edicao_para_alterar_marcos(db, hackathon_id)
    marco = MarcoMentoria(hackathon_id=hackathon.id, **dados.model_dump())
    await _validar_calendario(db, hackathon, marco)
    db.add(marco)
    await _confirmar(db)
    return marco


async def editar_marco(
    db: AsyncSession, hackathon_id: UUID, marco_id: UUID, dados: MarcoMentoriaUpdate
) -> MarcoMentoria:
    hackathon = await _edicao_para_alterar_marcos(db, hackathon_id)
    marco = await _marco(db, hackathon_id, marco_id)
    valores = dados.model_dump(exclude_unset=True)
    mudou_prazo = False
    if valores:
        mudou_prazo = valores.get("data_limite", marco.data_limite) != marco.data_limite
        if mudou_prazo and marco.tipo == TipoMarcoMentoria.FINAL:
            from app.controllers.avaliacao_tecnica import existe_avaliacao_tecnica

            if await existe_avaliacao_tecnica(db, hackathon.id):
                conflito_mentoria("O prazo final não pode mudar após iniciar a avaliação técnica.")
        mudou_tipo = valores.get("tipo", marco.tipo) != marco.tipo
        antecipou_prazo = valores.get("data_limite", marco.data_limite) < marco.data_limite
        if (mudou_tipo or antecipou_prazo) and await controller.marco_tem_entregas(db, marco.id):
            if mudou_tipo:
                conflito_mentoria("O tipo de um marco com entregas registradas não pode mudar.")
            conflito_mentoria("O prazo de um marco com entregas não pode ser antecipado.")
        marco.sqlmodel_update(valores)
        with db.no_autoflush:
            await _validar_calendario(db, hackathon, marco)
        marco.atualizado_em = agora_utc()
    await _confirmar(db, avisar=(lambda: avisar_prazo_alterado(db, marco)) if mudou_prazo else None)
    return marco


async def excluir_marco(db: AsyncSession, hackathon_id: UUID, marco_id: UUID) -> None:
    await _edicao_para_alterar_marcos(db, hackathon_id)
    marco = await _marco(db, hackathon_id, marco_id)
    if await controller.marco_tem_entregas(db, marco.id):
        conflito_mentoria("Um marco com entregas registradas não pode ser excluído.")
    if await feedbacks.marco_tem_feedbacks(db, marco.id):
        conflito_mentoria("Um marco com feedbacks do mentor não pode ser excluído.")
    await db.delete(marco)
    await _confirmar(db)


async def consultar_marco(db: AsyncSession, hackathon_id: UUID, marco_id: UUID) -> MarcoMentoria:
    await edicao(db, hackathon_id)
    return await _marco(db, hackathon_id, marco_id)


async def _equipe_autorizada(db: AsyncSession, equipe: Equipe) -> bool:
    return equipe.situacao == SituacaoEquipe.HOMOLOGADA and await equipe_aprovada(
        db, equipe.id, equipe.hackathon_id
    )


async def _pode_ver_calendario(db: AsyncSession, usuario: Usuario, hackathon: Hackathon) -> bool:
    if usuario.papel == PapelUsuario.DEV or _gestor_da_edicao(usuario, hackathon):
        return True
    if usuario.papel == PapelUsuario.MENTOR:
        return mesma_organizacao(usuario, hackathon.organizacao_id) and (
            await controller.mentor_acompanha_edicao(db, usuario.id, hackathon.id)
        )
    if usuario.papel == PapelUsuario.PARTICIPANTE:
        membro = await get_membro_no_hackathon(db, hackathon.id, usuario.id)
        if membro is not None:
            equipe = await get_equipe_by_id(db, membro.equipe_id)
            return equipe is not None and await _equipe_autorizada(db, equipe)
    return False


async def listar_marcos(
    db: AsyncSession, usuario: Usuario, hackathon_id: UUID, limite: int, deslocamento: int
) -> list[MarcoMentoria]:
    hackathon = await obter_acessivel(db, hackathon_id, usuario)
    if not await _pode_ver_calendario(db, usuario, hackathon):
        acesso_negado()
    return await listar_itens(
        db,
        MarcoMentoria,
        hackathon.id,
        ordem=controller.ORDEM_CALENDARIO,
        limite=limite,
        deslocamento=deslocamento,
    )


async def _equipe_para_envio(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID
) -> tuple[Hackathon, Equipe]:
    # A edição vem antes da equipe, como no envio de proposta e na homologação de resultado.
    hackathon_id = await get_hackathon_id_da_equipe(db, equipe_id)
    if hackathon_id is None:
        equipe_nao_encontrada()
    hackathon = await get_hackathon_compartilhado(db, hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    equipe = await get_equipe_by_id(db, equipe_id, para_atualizar=True)
    if equipe is None:
        equipe_nao_encontrada()
    await exigir_lider(db, equipe.id, usuario)
    return hackathon, equipe


def _validar_edicao_mentoria(hackathon: Hackathon) -> None:
    if (
        hackathon.status
        in (StatusHackathon.RASCUNHO, StatusHackathon.FINALIZADO, StatusHackathon.CANCELADO)
        or hackathon.treinamento_concluido_em is None
    ):
        conflito_mentoria("A mentoria exige treinamento concluído em uma edição aberta.")


def _instante_de_envio(hackathon: Hackathon, marco: MarcoMentoria) -> datetime:
    _validar_prazo_edicao(hackathon, marco.data_limite)
    agora = agora_utc()
    inicio = _inicio_mentoria(hackathon)
    if inicio is not None and agora < inicio:
        conflito_mentoria("O período de mentoria ainda não começou.")
    if agora > marco.data_limite:
        conflito_mentoria("O prazo de entrega deste marco foi encerrado.")
    return agora


async def registrar_entrega(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID, dados: EntregaMentoriaCreate
) -> EntregaMentoria:
    hackathon, equipe = await _equipe_para_envio(db, usuario, equipe_id)
    if not await _equipe_autorizada(db, equipe):
        conflito_mentoria("A equipe precisa estar homologada e ter proposta aprovada.")
    _validar_edicao_mentoria(hackathon)
    marco = await _marco(db, equipe.hackathon_id, dados.marco_id)
    if marco.tipo != TipoMarcoMentoria.PARCIAL:
        conflito_mentoria("Este endpoint aceita apenas marcos parciais.")
    agora = _instante_de_envio(hackathon, marco)
    entrega = EntregaMentoria(
        marco_id=marco.id,
        equipe_id=equipe.id,
        hackathon_id=equipe.hackathon_id,
        enviado_por=usuario.id,
        enviado_em=agora,
        data_limite_no_envio=marco.data_limite,
        descricao=dados.descricao,
        referencias=dados.referencias,
    )
    db.add(entrega)
    await _confirmar(db, avisar=lambda: avisar_entrega_parcial(db, entrega))
    return entrega


def artefatos_submissao_final(
    submissao: VersaoSubmissaoFinal,
    relatorio_url: str,
    verificacao: VerificacaoRepositorio | None = None,
) -> ArtefatosSubmissaoFinalResponse:
    return ArtefatosSubmissaoFinalResponse(
        versao_id=submissao.id,
        numero_versao=submissao.numero,
        protocolo=submissao.protocolo,
        repositorio=RepositorioFinalResponse(
            url=submissao.repositorio_url,
            validado_em=submissao.repositorio_validado_em,
            estado_revalidacao=verificacao.estado if verificacao else None,
            revalidado_em=verificacao.verificado_em if verificacao else None,
        ),
        relatorio=RelatorioFinalResponse(
            url=relatorio_url, tamanho_bytes=submissao.relatorio_tamanho_bytes
        ),
    )


def _resposta_submissao_final(
    entrega: EntregaMentoria,
    submissao: VersaoSubmissaoFinal,
    verificacao: VerificacaoRepositorio | None = None,
) -> SubmissaoFinalResponse:
    artefatos = artefatos_submissao_final(
        submissao,
        f"/equipes/{entrega.equipe_id}/mentoria/submissao-final/versoes/{submissao.id}/relatorio",
        verificacao,
    )
    return SubmissaoFinalResponse(
        **artefatos.model_dump(),
        id=entrega.id,
        submissao_id=submissao.submissao_id,
        marco_id=entrega.marco_id,
        equipe_id=entrega.equipe_id,
        hackathon_id=entrega.hackathon_id,
        enviado_por=submissao.enviado_por,
        enviado_em=submissao.enviado_em,
        data_limite_no_envio=submissao.data_limite_no_envio,
    )


async def registrar_submissao_final(
    db: AsyncSession,
    usuario: Usuario,
    equipe_id: UUID,
    repositorio_url: str,
    relatorio: AsyncIterable[bytes],
    content_type: str,
    chave: str | None = None,
    *,
    reenvio: bool = False,
) -> SubmissaoFinalResponse:
    if await get_hackathon_id_da_equipe(db, equipe_id) is None:
        equipe_nao_encontrada()
    await exigir_lider(db, equipe_id, usuario)
    # O upload pode ser lento. Só adquirir as travas depois de receber e validar o arquivo.
    pdf = await ler_relatorio_pdf(relatorio, content_type)

    hackathon, equipe = await _equipe_para_envio(db, usuario, equipe_id)
    conteudo_hash = sha256(repositorio_url.encode() + b"\x00" + pdf + bytes([reenvio])).hexdigest()
    if chave is not None:
        anterior = (
            await db.exec(
                select(VersaoSubmissaoFinal)
                .where(
                    VersaoSubmissaoFinal.enviado_por == usuario.id,
                    VersaoSubmissaoFinal.chave_idempotencia == chave,
                )
                .options(defer(VersaoSubmissaoFinal.relatorio_pdf, raiseload=True))
            )
        ).first()
        if anterior is not None:
            linhas = await controller.versoes(db, equipe.id, versao_id=anterior.id)
            if not linhas or anterior.conteudo_hash != conteudo_hash:
                conflito_mentoria("Chave de idempotência reutilizada com outro conteúdo.")
            return _resposta_submissao_final(*linhas[0])
    proposta_id = await controller.proposta_aprovada_da_equipe(db, equipe.id, hackathon.id)
    if equipe.situacao != SituacaoEquipe.HOMOLOGADA or proposta_id is None:
        conflito_mentoria("A equipe precisa estar homologada e ter proposta aprovada.")
    _validar_edicao_mentoria(hackathon)
    marco = await controller.ultimo_marco(db, hackathon.id, TipoMarcoMentoria.FINAL)
    if marco is None:
        item_nao_encontrado("Marco final")
    _instante_de_envio(hackathon, marco)
    existente = await controller.get_submissao_final(db, equipe.id)
    if existente is not None and not reenvio:
        conflito_mentoria("A equipe já registrou sua submissão final.")
    if existente is None and reenvio:
        conflito_mentoria("Registre o primeiro envio antes de reenviar.")
    from app.controllers.avaliacao_tecnica import projetos_com_avaliacao_tecnica

    if await projetos_com_avaliacao_tecnica(db, [proposta_id]):
        conflito_mentoria("A avaliação técnica já foi iniciada.")
    await validar_repositorio(repositorio_url)
    agora = _instante_de_envio(hackathon, marco)
    entrega = EntregaMentoria(
        marco_id=marco.id,
        equipe_id=equipe.id,
        hackathon_id=hackathon.id,
        enviado_por=usuario.id,
        enviado_em=agora,
        data_limite_no_envio=marco.data_limite,
        descricao=marco.titulo,
    )
    if existente is not None:
        entrega = existente[0]
    identidade = SubmissaoFinal(
        entrega_id=entrega.id,
        marco_id=marco.id,
        equipe_id=equipe.id,
        hackathon_id=hackathon.id,
        submissao_id=proposta_id,
    )
    if existente is None:
        db.add(entrega)
        await db.flush()
        db.add(identidade)
        await db.flush()
    submissao = VersaoSubmissaoFinal(
        entrega_id=entrega.id,
        submissao_id=proposta_id,
        numero=existente[1].numero + 1 if existente else 1,
        enviado_por=usuario.id,
        enviado_em=agora,
        data_limite_no_envio=marco.data_limite,
        repositorio_url=repositorio_url,
        repositorio_validado_em=agora,
        relatorio_pdf=pdf,
        chave_idempotencia=chave,
        conteudo_hash=conteudo_hash,
    )
    db.add(submissao)
    auditoria.registrar(
        db,
        acao=AcaoAuditoria.SUBMISSAO_FINAL_ENVIADA,
        ator=usuario,
        referencia=ReferenciaAuditoria.PROPOSTA,
        referencia_id=proposta_id,
        hackathon_id=hackathon.id,
        antes={"versao": submissao.numero - 1} if existente else None,
        depois={"equipe_id": equipe.id, "versao": submissao.numero, "entrega_id": entrega.id},
    )
    await _confirmar(
        db, avisar=lambda: avisar_submissao_final(db, entrega, submissao.id if reenvio else None)
    )
    return _resposta_submissao_final(entrega, submissao)


async def _autorizar_consulta_entregas(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID, *, tecnica: bool = False
) -> None:
    equipe = await get_equipe_by_id(db, equipe_id)
    if equipe is None:
        equipe_nao_encontrada()
    hackathon = await obter_acessivel(db, equipe.hackathon_id, usuario)
    if usuario.papel == PapelUsuario.DEV or _gestor_da_edicao(usuario, hackathon):
        return
    if tecnica and usuario.papel == PapelUsuario.COMITE_TECNICO:
        from app.controllers.designacao_projeto_final import get_projeto_designado

        resultado = await controller.get_submissao_final(db, equipe_id)
        if (
            resultado is not None
            and await get_projeto_designado(db, resultado[1].submissao_id, usuario.id) is not None
        ):
            return
    if usuario.papel == PapelUsuario.MENTOR and mesma_organizacao(
        usuario, hackathon.organizacao_id
    ):
        atribuicao = await vigente(db, equipe.id)
        if atribuicao is not None and atribuicao.mentor_id == usuario.id:
            return
    if usuario.papel == PapelUsuario.PARTICIPANTE:
        if await get_membro(db, equipe.id, usuario.id) is not None:
            return
    acesso_negado()


async def listar_entregas(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID, limite: int, deslocamento: int
) -> list[EntregaMentoria]:
    await _autorizar_consulta_entregas(db, usuario, equipe_id)
    return await controller.listar_entregas(db, equipe_id, limite, deslocamento)


async def consultar_entrega(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID, entrega_id: UUID
) -> EntregaMentoria:
    await _autorizar_consulta_entregas(db, usuario, equipe_id)
    entrega = await controller.get_entrega(db, equipe_id, entrega_id)
    if entrega is None:
        item_nao_encontrado("Registro de entrega")
    return entrega


async def consultar_submissao_final(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID
) -> SubmissaoFinalResponse:
    await _autorizar_consulta_entregas(db, usuario, equipe_id, tecnica=True)
    resultado = await controller.get_submissao_final(db, equipe_id)
    if resultado is None:
        item_nao_encontrado("Submissão final")
    return _resposta_submissao_final(*resultado)


async def baixar_relatorio_final(db: AsyncSession, usuario: Usuario, equipe_id: UUID) -> bytes:
    await _autorizar_consulta_entregas(db, usuario, equipe_id, tecnica=True)
    relatorio = await controller.get_relatorio_final(db, equipe_id)
    if relatorio is None:
        item_nao_encontrado("Relatório final")
    return relatorio


async def listar_versoes(db, usuario, equipe_id, limite, deslocamento):
    await _autorizar_consulta_entregas(db, usuario, equipe_id, tecnica=True)
    linhas = await controller.versoes(db, equipe_id, limite=limite, deslocamento=deslocamento)
    return [_resposta_submissao_final(*linha) for linha in linhas]


async def consultar_versao(db, usuario, equipe_id, versao_id):
    await _autorizar_consulta_entregas(db, usuario, equipe_id, tecnica=True)
    linhas = await controller.versoes(db, equipe_id, versao_id=versao_id)
    if not linhas:
        item_nao_encontrado("Versão da submissão final")
    return _resposta_submissao_final(*linhas[0])


async def baixar_relatorio_versao(db, usuario, equipe_id, versao_id):
    await consultar_versao(db, usuario, equipe_id, versao_id)
    return (
        await db.exec(
            select(VersaoSubmissaoFinal.relatorio_pdf).where(VersaoSubmissaoFinal.id == versao_id)
        )
    ).one()


async def revalidar_repositorio(db, usuario, equipe_id, versao_id):
    versao = await consultar_versao(db, usuario, equipe_id, versao_id)
    # Serializa verificações da equipe; a espera também enxerga o cooldown já confirmado.
    await get_equipe_by_id(db, equipe_id, para_atualizar=True)
    ultima = (
        await db.exec(
            select(VerificacaoRepositorio)
            .join(VersaoSubmissaoFinal, VersaoSubmissaoFinal.id == VerificacaoRepositorio.versao_id)
            .join(EntregaMentoria, EntregaMentoria.id == VersaoSubmissaoFinal.entrega_id)
            .where(EntregaMentoria.equipe_id == equipe_id)
            .order_by(col(VerificacaoRepositorio.verificado_em).desc())
            .limit(1)
        )
    ).first()
    agora = agora_utc()
    if ultima is not None and (agora - como_utc(ultima.verificado_em)).total_seconds() < 60:
        raise HTTPException(
            429, "Aguarde 60 segundos entre verificações.", headers={"Retry-After": "60"}
        )
    estado = "ACESSIVEL"
    try:
        await validar_repositorio(versao.repositorio.url)
    except HTTPException as erro:
        if erro.status_code not in (422, 503):
            raise
        estado = "INDISPONIVEL_RESTRITO" if erro.status_code == 422 else "FALHA_TEMPORARIA"
    verificacao = await db.get(VerificacaoRepositorio, versao_id)
    if verificacao is None:
        verificacao = VerificacaoRepositorio(versao_id=versao_id)
    verificacao.verificado_em = agora_utc()
    verificacao.estado = estado
    db.add(verificacao)
    await db.commit()
    return {"versao_id": versao_id, "verificado_em": verificacao.verificado_em, "estado": estado}
