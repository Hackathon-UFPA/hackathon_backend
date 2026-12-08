import asyncio
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario, TipoEmail
from app.integrations.email import ProvedorMemoria
from app.models import EmailOutbox, Usuario
from app.services import email, email_envio

pytestmark = pytest.mark.unit


def test_dev_consulta_email_de_outra_organizacao_pelo_id(monkeypatch):
    db = MagicMock(spec=AsyncSession)
    dev = Usuario(papel=PapelUsuario.DEV, organizacao_id=uuid4())
    dono = Usuario(papel=PapelUsuario.ORGANIZADOR, organizacao_id=uuid4())
    db.get.return_value = dono
    mensagem = EmailOutbox(
        tipo=TipoEmail.DEFINICAO_SENHA,
        destinatario_email="mentor@example.com",
        assunto="Defina sua senha",
        usuario_id=dono.id,
        max_tentativas=3,
    )
    buscar_email = AsyncMock(return_value=mensagem)
    monkeypatch.setattr(email, "get_email", buscar_email)

    assert asyncio.run(email.consultar(db, dev, mensagem.id)) is mensagem
    buscar_email.assert_awaited_once_with(db, mensagem.id)
    db.get.assert_not_awaited()


def test_falha_inesperada_de_convite_de_mentor_reagenda_sem_expor_o_link(monkeypatch, caplog):
    db = MagicMock(spec=AsyncSession)
    link = "https://example.com/convite/token-ficticio"
    mensagem = {
        "id": uuid4(),
        "destinatario_email": "mentor@example.com",
        "destinatario_nome": "Mentor",
        "assunto": "Defina sua senha",
        "corpo_texto": link,
        "corpo_html": f"<p>{link}</p>",
        "chave_idempotencia": "convite-mentor:teste",
        "tentativas": 1,
        "max_tentativas": 3,
    }
    provedor = ProvedorMemoria(falhas=[RuntimeError(f"Falha ao enviar {link}")])
    reagendar = AsyncMock()
    monkeypatch.setattr(email_envio, "registrar_nova_tentativa", reagendar)
    resumo = email_envio.ResumoLote()

    asyncio.run(email_envio._entregar(db, mensagem, provedor, resumo))

    erro_publicado = "Falha no envio do convite de mentor."
    reagendar.assert_awaited_once_with(
        db, mensagem["id"], erro_publicado, email_envio.espera_em_segundos(1)
    )
    assert (resumo.enviados, resumo.reagendados, resumo.falhas) == (0, 1, 0)
    assert erro_publicado in caplog.text
    assert link not in caplog.text
    assert all(registro.exc_info is None for registro in caplog.records)
