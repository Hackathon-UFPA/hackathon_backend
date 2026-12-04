from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.db import get_session
from app.views.health import router


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


@pytest.mark.unit
def test_health_informa_indisponibilidade_sem_expor_erro(caplog):
    api = FastAPI()
    api.include_router(router)
    db = AsyncMock()
    db.exec.side_effect = OSError("conexão indisponível")
    api.dependency_overrides[get_session] = lambda: db

    with TestClient(api) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "indisponivel"}
    assert "Banco de dados indisponível" in caplog.text
