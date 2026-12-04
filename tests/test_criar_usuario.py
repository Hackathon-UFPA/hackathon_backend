"""Script de apoio que cria o primeiro Organizador (app/scripts/criar_usuario.py)."""

import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.const.enums import PapelUsuario
from app.scripts import criar_usuario as script
from app.scripts.criar_usuario import cadastrar
from app.security.senha import senha_confere

SENHA = "segredo123"


def rodar_cadastro(email: str, senha: str = SENHA, papel=PapelUsuario.ORGANIZADOR):
    """Usa um engine próprio: o da API fica preso ao loop de eventos do TestClient."""

    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                return await cadastrar(db, email, "Fulano de Tal", papel, senha)
        finally:
            await engine.dispose()

    return asyncio.run(main())


def test_cria_usuario_ativo_que_consegue_entrar(client, novo_email):
    email = novo_email()

    usuario = rodar_cadastro(email)

    assert usuario.papel == PapelUsuario.ORGANIZADOR
    assert usuario.situacao_conta == "ATIVA"
    assert senha_confere(SENHA, usuario.senha_hash)
    resposta = client.post("/auth/login", json={"email": email, "senha": SENHA})
    assert resposta.status_code == 200


def test_guarda_o_email_em_minusculas(novo_email):
    email = novo_email()

    assert rodar_cadastro(email.upper()).email == email.lower()


def test_recusa_senha_fraca(novo_email):
    with pytest.raises(ValueError, match="pelo menos"):
        rodar_cadastro(novo_email(), senha="fraca")


def test_script_nao_contorna_ativacao_de_mentor(novo_email):
    with pytest.raises(ValueError, match="RN33"):
        rodar_cadastro(novo_email(), papel=PapelUsuario.MENTOR)


def test_recusa_email_ja_cadastrado(novo_email):
    email = novo_email()
    rodar_cadastro(email)

    with pytest.raises(HTTPException) as erro:
        rodar_cadastro(email)

    assert erro.value.status_code == 409


@pytest.mark.unit
def test_cli_recusa_senhas_divergentes_antes_de_abrir_sessao(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["criar_usuario", "--email", "org@ufpa.br", "--nome", "Nina"])
    senhas = iter(["segredo123", "outra-senha"])
    monkeypatch.setattr(script.getpass, "getpass", lambda prompt: next(senhas))
    sessao = MagicMock()
    monkeypatch.setattr(script, "async_session", sessao)

    with pytest.raises(SystemExit, match="As senhas não conferem"):
        asyncio.run(script.main())

    sessao.assert_not_called()


@pytest.mark.unit
@pytest.mark.parametrize(
    "falha",
    [None, ValueError("Senha fraca"), HTTPException(409, "O e-mail já existe")],
    ids=["criado", "senha-fraca", "email-duplicado"],
)
def test_cli_usa_papel_padrao_e_fecha_engine(monkeypatch, capsys, falha):
    email = "org@ufpa.br"
    monkeypatch.setattr(sys, "argv", ["criar_usuario", "--email", email, "--nome", "Nina"])
    monkeypatch.setattr(script.getpass, "getpass", lambda prompt: SENHA)
    sessao = MagicMock()
    monkeypatch.setattr(script, "async_session", lambda: sessao)
    fechar = AsyncMock()
    monkeypatch.setattr(script, "async_engine", SimpleNamespace(dispose=fechar))
    conta = SimpleNamespace(email=email, papel=PapelUsuario.ORGANIZADOR)
    criar = AsyncMock(return_value=conta, side_effect=falha)
    monkeypatch.setattr(script, "cadastrar", criar)

    if falha is None:
        asyncio.run(script.main())
        assert capsys.readouterr().out.strip() == f"Usuário criado: {email} (ORGANIZADOR)"
    else:
        with pytest.raises(SystemExit) as erro:
            asyncio.run(script.main())
        mensagem = falha.detail if isinstance(falha, HTTPException) else str(falha)
        assert erro.value.code == mensagem
        assert capsys.readouterr().out == ""

    criar.assert_awaited_once_with(
        sessao.__aenter__.return_value, email, "Nina", PapelUsuario.ORGANIZADOR, SENHA
    )
    sessao.__aexit__.assert_awaited_once()
    fechar.assert_awaited_once()
