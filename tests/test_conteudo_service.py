import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, Mock, call
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import TipoTermo
from app.controllers.termo import get_termo
from app.models import FaqItem, Hackathon, Termo, Usuario
from app.schemas.conteudo import TermoRascunhoCreate
from app.schemas.termo import TermoCreate
from app.services import conteudo, regulamento, termo

pytestmark = pytest.mark.unit


@pytest.fixture
def db():
    return MagicMock(spec=AsyncSession)


@pytest.mark.parametrize("bloquear", [False, True])
def test_consultar_termo_filtra_edicao_e_so_trava_quando_solicitado(db, bloquear):
    documento = Termo(hackathon_id=uuid4(), tipo=TipoTermo.REGULAMENTO, versao="1", titulo="Edital")
    db.exec.return_value = Mock(first=Mock(return_value=documento))

    encontrado = asyncio.run(get_termo(db, documento.hackathon_id, documento.id, bloquear=bloquear))

    assert encontrado is documento
    consulta = db.exec.await_args.args[0].compile(dialect=postgresql.dialect())
    assert set(consulta.params.values()) == {documento.id, documento.hackathon_id}
    assert ("FOR UPDATE" in str(consulta)) is bloquear


def test_termo_exige_conteudo_ou_url():
    with pytest.raises(ValidationError, match="Informe o conteudo ou a url do documento"):
        TermoCreate(hackathon_id=uuid4(), tipo=TipoTermo.REGULAMENTO, versao="1", titulo="Edital")


def test_aceite_de_edicao_inexistente_falha_antes_de_consultar_os_termos(db, monkeypatch):
    hackathon_id = uuid4()
    buscar_edicao = AsyncMock(return_value=None)
    listar_termos = AsyncMock()
    monkeypatch.setattr(termo, "get_hackathon_by_id", buscar_edicao)
    monkeypatch.setattr(termo, "listar_termos_vigentes", listar_termos)

    with pytest.raises(HTTPException) as erro:
        asyncio.run(termo.aceitar_termos(db, Usuario(), hackathon_id, [uuid4()]))

    assert erro.value.status_code == 404
    buscar_edicao.assert_awaited_once_with(db, hackathon_id)
    listar_termos.assert_not_awaited()
    db.commit.assert_not_awaited()


def test_rascunho_desfaz_a_gravacao_quando_falha_a_chave_estrangeira(db, monkeypatch):
    edicao = Hackathon()
    monkeypatch.setattr(regulamento, "edicao", AsyncMock(return_value=edicao))
    db.flush.side_effect = IntegrityError(None, None, RuntimeError("foreign key constraint"))
    dados = TermoRascunhoCreate(versao="1", titulo="Edital", conteudo="Regulamento da edição")

    with pytest.raises(HTTPException) as erro:
        asyncio.run(regulamento.criar_rascunho(db, edicao.id, dados))

    assert (erro.value.status_code, erro.value.detail) == (400, "Foreign key constraint violada!")
    db.add.assert_called_once()
    assert db.mock_calls[-2:] == [call.flush(), call.rollback()]
    db.commit.assert_not_awaited()


def test_reordenar_faq_preserva_datas_e_nao_regrava_itens_ja_ordenados(db, monkeypatch):
    edicao = Hackathon()
    atualizado_em = datetime(2026, 11, 1, tzinfo=UTC)
    itens = [
        FaqItem(
            hackathon_id=edicao.id,
            pergunta=pergunta,
            resposta=resposta,
            ordem=ordem,
            atualizado_em=atualizado_em,
        )
        for ordem, (pergunta, resposta) in enumerate(
            [("Quem pode participar?", "Estudantes e profissionais."), ("Onde?", "Na UFPA.")]
        )
    ]
    buscar_edicao = AsyncMock(return_value=edicao)
    monkeypatch.setattr(conteudo, "edicao", buscar_edicao)
    monkeypatch.setattr(conteudo, "listar_itens", AsyncMock(return_value=itens))

    resultado = asyncio.run(conteudo.reordenar_faq(db, edicao.id, [item.id for item in itens]))

    buscar_edicao.assert_awaited_once_with(db, edicao.id, travar=True)
    assert resultado == itens
    assert [item.ordem for item in resultado] == [0, 1]
    assert all(item.atualizado_em == atualizado_em for item in resultado)
    db.add.assert_not_called()
    db.commit.assert_awaited_once_with()
