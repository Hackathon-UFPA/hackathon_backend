import asyncio
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock, Mock, call
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import ClassificacaoProjetoFinal, PapelUsuario
from app.controllers.nota_final import listar_notas_tecnicas
from app.models import Hackathon
from app.services import nota_final

pytestmark = pytest.mark.unit


ATOR = SimpleNamespace(id=uuid4(), papel=PapelUsuario.ORGANIZADOR)


@pytest.fixture
def db():
    return MagicMock(spec=AsyncSession)


def test_notas_tecnicas_ignoram_designacao_sem_quantidade_configurada(db):
    sem_quantidade, configurado = uuid4(), uuid4()
    db.exec.return_value = Mock(
        all=Mock(
            return_value=[
                (sem_quantidade, None, None, None, None, None),
                (
                    configurado,
                    2,
                    uuid4(),
                    Decimal("8"),
                    ClassificacaoProjetoFinal.IDEIAS_INOVADORAS,
                    "Parecer",
                ),
            ]
        )
    )

    notas = asyncio.run(listar_notas_tecnicas(db, uuid4()))

    assert set(notas) == {configurado}
    assert notas[configurado].designados == 2
    assert notas[configurado].notas == [Decimal("8")]
    assert notas[configurado].classificacao is None


def test_falha_ao_gravar_pesos_dispara_rollback(db, monkeypatch):
    edicao = Hackathon()
    monkeypatch.setattr(nota_final, "get_hackathon_para_atualizar", AsyncMock(return_value=edicao))
    monkeypatch.setattr(nota_final, "get_homologacao", AsyncMock(return_value=None))
    monkeypatch.setattr(nota_final, "existe_avaliacao_iniciada", AsyncMock(return_value=False))
    db.flush.side_effect = IntegrityError(None, None, RuntimeError("check constraint"))

    with pytest.raises(HTTPException) as erro:
        asyncio.run(nota_final.configurar_pesos(db, edicao.id, Decimal("40"), Decimal("60"), ATOR))

    assert (erro.value.status_code, erro.value.detail) == (422, "Check constraint violada!")
    assert db.mock_calls == [call.add(edicao), call.add(ANY), call.flush(), call.rollback()]


def test_informar_visibilidade_em_edicao_inexistente_retorna_404(db, monkeypatch):
    buscar = AsyncMock(return_value=None)
    monkeypatch.setattr(nota_final, "get_hackathon_para_atualizar", buscar)
    hackathon_id = uuid4()

    with pytest.raises(HTTPException) as erro:
        asyncio.run(nota_final.definir_visibilidade(db, hackathon_id, True, ATOR))

    assert erro.value.status_code == 404
    buscar.assert_awaited_once_with(db, hackathon_id)
    assert db.mock_calls == [call.rollback()]


def test_falha_ao_confirmar_visibilidade_dispara_rollback(db, monkeypatch):
    edicao = Hackathon(nota_final_visivel_equipes=True)
    monkeypatch.setattr(nota_final, "get_hackathon_para_atualizar", AsyncMock(return_value=edicao))
    db.commit.side_effect = IntegrityError(None, None, RuntimeError("check constraint"))

    with pytest.raises(HTTPException) as erro:
        asyncio.run(nota_final.definir_visibilidade(db, edicao.id, False, ATOR))

    assert (erro.value.status_code, erro.value.detail) == (422, "Check constraint violada!")
    assert db.mock_calls == [call.add(ANY), call.add(edicao), call.commit(), call.rollback()]
