from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.const.enums import CategoriaArtefato
from app.models.artefato import Artefato
from app.schemas.artefato import ArtefatoCreate, ArtefatoResponse, ArtefatoUpdate

pytestmark = pytest.mark.unit


def test_criacao_e_resposta_de_artefato_a_partir_do_modelo():
    equipe_id = uuid4()
    url = "https://example.com/equipe/repositorio"
    dados = ArtefatoCreate(
        equipe_id=str(equipe_id), nome="Projeto", categoria="REPOSITORIO_CODIGO", url=url
    )
    criado_em = datetime(2026, 11, 1, tzinfo=UTC)
    artefato = Artefato(**dados.model_dump(), criado_em=criado_em)

    resposta = ArtefatoResponse.model_validate(artefato)

    assert resposta.model_dump() == {
        "equipe_id": equipe_id,
        "nome": "Projeto",
        "categoria": CategoriaArtefato.REPOSITORIO_CODIGO,
        "url": url,
        "id": artefato.id,
        "criado_em": criado_em,
    }


@pytest.mark.parametrize(
    ("campo", "valor", "tipo"),
    [("nome", "a" * 256, "string_too_long"), ("categoria", "INVALIDA", "enum")],
)
def test_criacao_de_artefato_valida_nome_e_categoria(campo, valor, tipo):
    dados = {
        "equipe_id": uuid4(),
        "nome": "Projeto",
        "categoria": "DIAGRAMA",
        "url": "https://example.com/equipe/diagrama",
    }
    dados[campo] = valor

    with pytest.raises(ValidationError) as erro:
        ArtefatoCreate.model_validate(dados)

    assert [(e["loc"], e["type"]) for e in erro.value.errors()] == [((campo,), tipo)]


def test_edicao_de_artefato_distingue_campos_omitidos_de_valor_nulo():
    dados = ArtefatoUpdate(nome="a" * 255, url=None)

    assert dados.model_dump(exclude_unset=True) == {"nome": "a" * 255, "url": None}
