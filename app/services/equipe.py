import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import CAMPOS_DA_EQUIPE, AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import (
    CategoriaEquipe,
    FuncaoMembro,
    PapelUsuario,
    SituacaoEquipe,
    StatusHackathon,
)
from app.controllers.equipe import (
    atualizar_equipe,
    contar_por_situacao,
    criar_equipe,
    get_equipe_by_id,
    get_equipe_por_chave,
    get_hackathon_by_id,
    listar_equipes_do_usuario,
    listar_homologadas_com_tamanho,
)
from app.controllers.membro_equipe import adicionar_membro, get_membro, get_membro_no_hackathon
from app.exceptions.convite import (
    apenas_lider_da_equipe,
    equipe_nao_encontrada,
    fora_do_periodo_de_inscricao,
    hackathon_nao_encontrado,
    ja_esta_em_outra_equipe,
)
from app.exceptions.db import erro_de_integridade_sql
from app.exceptions.equipe import (
    chave_de_idempotencia_reutilizada,
    consulta_apenas_por_integrante,
    equipe_nao_editavel,
)
from app.models import Equipe, MembroEquipe, Usuario
from app.schemas.equipe import (
    EquipeCreate,
    EquipePublica,
    EquipesDoHackathonResponse,
    EquipeUpdate,
)
from app.services import auditoria
from app.services.composicao import validar_composicao
from app.services.convite import convidar
from app.services.somente_leitura import exigir_equipe_editavel
from app.validations.categoria_equipe import exigir_categoria_permitida, resolver_tipo
from app.validations.inscricao import inscricoes_abertas


def _hash_da_requisicao(dados: EquipeCreate) -> str:
    """Impressão digital do conteúdo do pedido, para reconhecer o mesmo pedido repetido. Os
    e-mails entram em minúsculas, que é como são tratados."""
    conteudo = dados.model_dump(mode="json")
    for integrante in conteudo.get("integrantes") or []:
        integrante["email"] = integrante["email"].lower()
    texto = json.dumps(conteudo, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode()).hexdigest()


def _repeticao(existente: Equipe, hash_requisicao: str) -> Equipe:
    """Mesmo líder e mesma chave: se o conteúdo é o mesmo, é o mesmo pedido repetido e vale a
    equipe já criada; com conteúdo diferente, a chave foi mal reutilizada."""
    if existente.hash_requisicao != hash_requisicao:
        chave_de_idempotencia_reutilizada()
    return existente


async def criar(
    db: AsyncSession, usuario: Usuario, dados: EquipeCreate, chave: str | None = None
) -> tuple[Equipe, bool]:
    """Cria a equipe e devolve `(equipe, criada)`. Com `chave` (Idempotency-Key), repetir o mesmo
    pedido do mesmo líder devolve a equipe já criada (`criada = False`), sem novos convites nem
    e-mails (BE-S5-02). Sem a chave, tudo vale como antes."""
    # O rollback expira os objetos da sessão: guarda o id antes, para usá-lo depois dele
    usuario_id = usuario.id
    hash_requisicao = _hash_da_requisicao(dados) if chave else None
    if chave:
        existente = await get_equipe_por_chave(db, usuario_id, chave)
        if existente is not None:
            return _repeticao(existente, hash_requisicao), False

    hackathon = await get_hackathon_by_id(db, dados.hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    if not inscricoes_abertas(hackathon):
        fora_do_periodo_de_inscricao()
    if await get_membro_no_hackathon(db, hackathon.id, usuario_id) is not None:
        if chave:
            # Pode ser o mesmo pedido, confirmado por outra requisição depois da busca acima
            existente = await get_equipe_por_chave(db, usuario_id, chave)
            if existente is not None:
                return _repeticao(existente, hash_requisicao), False
        ja_esta_em_outra_equipe()

    # Sem `categoria`, vale ESTUDANTES: é o comportamento de antes da decisão de 05/11
    categoria = dados.categoria or CategoriaEquipe.ESTUDANTES
    if dados.integrantes is not None:
        # Composição informada de uma vez: tamanho (RN01), categoria, tipos e e-mails conferidos
        # antes de gravar qualquer coisa. Sem ela, o mínimo só vale na conclusão da inscrição.
        tipo_lider, indicados = validar_composicao(
            hackathon,
            categoria,
            tipo_lider=dados.tipo_lider,
            email_lider=usuario.email,
            integrantes=dados.integrantes,
        )
    else:
        exigir_categoria_permitida(hackathon, categoria)
        tipo_lider, indicados = resolver_tipo(categoria, dados.tipo_lider, "o líder"), []

    equipe = Equipe(
        hackathon_id=hackathon.id,
        nome=dados.nome,
        categoria=categoria,
        criado_em=datetime.now(UTC),
        criada_por=usuario_id,
        chave_idempotencia=chave,
        hash_requisicao=hash_requisicao,
    )
    try:
        await criar_equipe(db, equipe)
        adicionar_membro(
            db,
            MembroEquipe(
                equipe_id=equipe.id,
                usuario_id=usuario_id,
                hackathon_id=hackathon.id,
                funcao=FuncaoMembro.LIDER,
                tipo_integrante=tipo_lider,
            ),
        )
        # Descarrega o vínculo do líder já aqui: a violação de unicidade (RN02) tem de aparecer
        # neste bloco, como 409, e não dentro da criação de um convite
        await db.flush()
        auditoria.registrar(
            db,
            acao=AcaoAuditoria.EQUIPE_CRIADA,
            ator=usuario,
            referencia=ReferenciaAuditoria.EQUIPE,
            referencia_id=equipe.id,
            hackathon_id=hackathon.id,
            depois={
                **auditoria.retrato(equipe, CAMPOS_DA_EQUIPE),
                "usuario_id": usuario_id,
                "funcao": FuncaoMembro.LIDER,
                "tipo_integrante": tipo_lider,
                "convites_enviados": len(indicados),
            },
        )
        for indicado in indicados:
            await convidar(db, equipe, usuario, indicado.nome, indicado.email, indicado.tipo)
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        # Dois pedidos simultâneos com a mesma chave: o que perdeu devolve a equipe do vencedor
        if chave:
            existente = await get_equipe_por_chave(db, usuario_id, chave)
            if existente is not None:
                return _repeticao(existente, hash_requisicao), False
        # Também cobre a disputa com outra criação ou aceite de convite (RN02).
        if "uq_membros_equipe_hackathon_usuario" in str(error.orig):
            ja_esta_em_outra_equipe()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise
    await db.refresh(equipe)
    return equipe, True


async def listar_minhas(db: AsyncSession, usuario: Usuario) -> list[Equipe]:
    # Inclusive DEV recebe apenas as equipes em que participa nesta listagem.
    return await listar_equipes_do_usuario(db, usuario.id)


async def consultar(db: AsyncSession, usuario: Usuario, equipe_id: UUID) -> Equipe:
    equipe = await get_equipe_by_id(db, equipe_id)
    if equipe is None:
        equipe_nao_encontrada()
    if usuario.papel != PapelUsuario.DEV and await get_membro(db, equipe.id, usuario.id) is None:
        consulta_apenas_por_integrante()
    return equipe


async def editar(
    db: AsyncSession, usuario: Usuario, equipe_id: UUID, dados: EquipeUpdate
) -> Equipe:
    equipe = await get_equipe_by_id(db, equipe_id, para_atualizar=True)
    if equipe is None:
        equipe_nao_encontrada()
    if usuario.papel != PapelUsuario.DEV:
        membro = await get_membro(db, equipe.id, usuario.id)
        if membro is None or membro.funcao != FuncaoMembro.LIDER:
            apenas_lider_da_equipe()
    await exigir_equipe_editavel(db, equipe.id)
    hackathon = await get_hackathon_by_id(db, equipe.hackathon_id)
    if hackathon is None:
        hackathon_nao_encontrado()
    if not inscricoes_abertas(hackathon):
        fora_do_periodo_de_inscricao()
    if equipe.situacao != SituacaoEquipe.EM_FORMACAO:
        equipe_nao_editavel()

    try:
        if dados.model_fields_set:
            antes = auditoria.retrato(equipe, CAMPOS_DA_EQUIPE)
            equipe.atualizado_em = datetime.now(UTC)
            await atualizar_equipe(db, equipe, dados)
            auditoria.registrar_alteracao(
                db,
                acao=AcaoAuditoria.EQUIPE_ALTERADA,
                ator=usuario,
                referencia=ReferenciaAuditoria.EQUIPE,
                referencia_id=equipe.id,
                hackathon_id=equipe.hackathon_id,
                antes=antes,
                depois=auditoria.retrato(equipe, CAMPOS_DA_EQUIPE),
            )
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise
    await db.refresh(equipe)
    return equipe


async def equipes_do_hackathon(db: AsyncSession, hackathon_id: UUID) -> EquipesDoHackathonResponse:
    """Vitrine: equipes homologadas e quantas estão em cada etapa. Rascunho não é público."""
    hackathon = await get_hackathon_by_id(db, hackathon_id)
    if hackathon is None or hackathon.status == StatusHackathon.RASCUNHO:
        hackathon_nao_encontrado()
    homologadas = await listar_homologadas_com_tamanho(db, hackathon_id)
    contagem = await contar_por_situacao(db, hackathon_id)
    return EquipesDoHackathonResponse(
        homologadas=[
            EquipePublica(
                nome=equipe.nome or "Equipe sem nome",
                integrantes=total,
                homologada_em=equipe.homologada_em,
            )
            for equipe, total in homologadas
        ],
        total_homologadas=len(homologadas),
        total_aguardando_homologacao=contagem.get(SituacaoEquipe.AGUARDANDO_HOMOLOGACAO, 0),
        total_em_formacao=contagem.get(SituacaoEquipe.EM_FORMACAO, 0),
    )
