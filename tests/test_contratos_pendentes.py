import asyncio
import runpy
import sys
from unittest.mock import AsyncMock, create_autospec
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario, TipoIntegrante, TipoNotificacao
from app.controllers.comprovante_vinculo import get_comprovante_by_id, get_ultimo_comprovante
from app.controllers.usuario import criar_usuario, get_usuario_by_email
from app.models import Equipe, MembroEquipe, Usuario
from app.schemas.comprovante_vinculo import ComprovanteVinculoUpdate
from app.scripts import criar_usuario as cli
from app.services import chat_mentoria
from tests.test_autodeclaracao import decl
from tests.test_convites import com_token
from tests.test_migrations import rodar
from tests.test_organizacoes import cenario

__all__ = ["cenario", "decl"]


@pytest.mark.unit
def test_ponto_de_entrada_do_cli_mostra_ajuda(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["criar_usuario", "--help"])

    with pytest.raises(SystemExit) as saida:
        runpy.run_path(cli.__file__, run_name="__main__")

    assert saida.value.code == 0
    ajuda = capsys.readouterr().out
    assert "Cria um usuário direto no banco" in ajuda
    assert all(opcao in ajuda for opcao in ("--email", "--nome", "--papel"))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("status", "motivo"), [("APROVADO", None), ("RECUSADO", "Documento ilegível")]
)
def test_schema_de_conferencia_aceita_motivo_compativel_com_status(status, motivo):
    validador = uuid4()
    dados = ComprovanteVinculoUpdate(status=status, motivo_recusa=motivo, validado_por=validador)
    assert (dados.status.value, dados.motivo_recusa, dados.validado_por) == (
        status,
        motivo,
        validador,
    )


@pytest.mark.unit
def test_schema_de_conferencia_exige_motivo_para_recusa():
    with pytest.raises(ValidationError, match="Informe o motivo da recusa"):
        ComprovanteVinculoUpdate(status="RECUSADO", validado_por=uuid4())


@pytest.mark.unit
def test_aviso_do_chat_sem_atribuicao_notifica_so_os_outros_integrantes(monkeypatch):
    db = create_autospec(AsyncSession, instance=True)
    equipe = Equipe(id=uuid4(), hackathon_id=uuid4())
    autor, destinatario = uuid4(), uuid4()
    membros = [
        MembroEquipe(equipe_id=equipe.id, hackathon_id=equipe.hackathon_id, usuario_id=usuario_id)
        for usuario_id in (autor, destinatario)
    ]
    ponteiros = AsyncMock(return_value={destinatario: 0})
    notificar = AsyncMock()
    monkeypatch.setattr(chat_mentoria, "listar_membros", AsyncMock(return_value=membros))
    monkeypatch.setattr(chat_mentoria.controller, "ponteiros", ponteiros)
    monkeypatch.setattr(chat_mentoria, "notificar", notificar)

    asyncio.run(chat_mentoria._notificar_mensagem(db, equipe, autor, atribuicao=None))

    ponteiros.assert_awaited_once_with(db, equipe.id, [destinatario])
    notificar.assert_awaited_once()
    assert notificar.await_args.args[:3] == (db, [destinatario], TipoNotificacao.CHAT)


def test_organizacao_atualiza_site_e_preserva_nome_e_tipo_quando_sao_nulos(client, cenario):
    auth = com_token(cenario.org_a_organizador["id"])
    antes = client.get("/organizacoes/minha", headers=auth).json()
    resposta = client.patch(
        "/organizacoes/minha",
        headers=auth,
        json={"nome": None, "tipo": None, "site": "https://example.org/equipe"},
    )
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert (dados["nome"], dados["tipo"]) == (antes["nome"], antes["tipo"])
    assert dados["site"] == "https://example.org/equipe"
    assert client.get(f"/organizacoes/{cenario.org_a}").json() == dados


def test_dev_lista_usuarios_de_organizacoes_distintas(client, cenario, usuario_no_banco):
    dev = usuario_no_banco(papel="DEV", senha=None)
    resposta = client.get("/admin/usuarios", params={"limite": 100}, headers=com_token(dev["id"]))
    assert resposta.status_code == 200, resposta.text
    ids = {usuario["id"] for usuario in resposta.json()}
    assert {str(cenario.org_a_comite["id"]), str(cenario.org_b_comite["id"])} <= ids


def test_criacao_de_usuario_trata_violacao_de_check_sem_gravar(novo_email):
    email = novo_email()

    async def executar(conn):
        async with AsyncSession(conn, join_transaction_mode="create_savepoint") as db:
            usuario = Usuario(email=email, papel=PapelUsuario.PARTICIPANTE, periodo=0)
            with pytest.raises(HTTPException) as erro:
                await criar_usuario(db, usuario)
            assert erro.value.status_code == 422
            assert await get_usuario_by_email(db, email) is None

    rodar(executar)


def test_comprovante_pode_ser_lido_sem_trava_e_consultado_sem_filtro_de_tipo(decl, sql):
    titular = decl.lider["id"]
    estudante = decl.comprovante_tipo(decl.lider, "ESTUDANTE")
    profissional = decl.comprovante_tipo(decl.lider, "PROFISSIONAL")
    sql(
        "UPDATE comprovantes_vinculo SET enviado_em = enviado_em - interval '1 day' WHERE id = :c",
        c=estudante,
    )

    async def executar(conexao_travada):
        await conexao_travada.execute(
            text("SELECT id FROM comprovantes_vinculo WHERE id = :c FOR UPDATE"),
            {"c": profissional},
        )
        async with AsyncSession(conexao_travada.engine) as db:
            await db.execute(text("SET LOCAL lock_timeout = '2s'"))
            sem_travar = await get_comprovante_by_id(db, profissional)
            sem_tipo = await get_ultimo_comprovante(db, titular, decl.hackathon_id)
            por_tipo = await get_ultimo_comprovante(
                db, titular, decl.hackathon_id, TipoIntegrante.ESTUDANTE
            )
            assert sem_travar.id == sem_tipo.id == profissional
            assert por_tipo.id == estudante

    rodar(executar)
