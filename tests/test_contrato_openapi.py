"""BE-S7-12 (RNF05, RNF06): contrato OpenAPI que o frontend consome.

Trava as regras que a documentação da API precisa cumprir: toda rota tem resumo, descrição e uma
tag declarada; as rotas protegidas documentam o 401; os exemplos de corpo continuam válidos para
o schema que ilustram; e os identificadores das operações não se repetem."""

import pytest

from app import tags as tags_declaradas
from app.main import app
from app.openapi_exemplos import EXEMPLOS

METODOS = ("get", "post", "put", "patch", "delete")
# Autenticação opcional: a rota é pública, e o token só amplia o que a pessoa vê
COM_TOKEN_OPCIONAL = {
    ("get", "/hackathons/{hackathon_id}"),
    ("get", "/hackathons/{hackathon_id}/termos/vigentes"),
}


def operacoes():
    for caminho, itens in app.openapi()["paths"].items():
        for metodo, operacao in itens.items():
            if metodo in METODOS:
                yield metodo, caminho, operacao


OPERACOES = list(operacoes())


def test_o_contrato_tem_as_rotas_esperadas():
    assert len(OPERACOES) >= 240


@pytest.mark.parametrize("campo", ["summary", "description"])
def test_toda_rota_tem_resumo_e_descricao(campo):
    sem = [f"{m.upper()} {c}" for m, c, o in OPERACOES if not (o.get(campo) or "").strip()]
    assert sem == []


def test_toda_tag_usada_esta_declarada_com_descricao():
    declaradas = {t["name"]: t.get("description", "") for t in tags_declaradas}
    usadas = {tag for _, _, o in OPERACOES for tag in o.get("tags", [])}
    assert usadas - declaradas.keys() == set()
    assert [nome for nome in usadas if not declaradas[nome].strip()] == []


def test_toda_rota_tem_exatamente_uma_tag():
    assert [(m, c) for m, c, o in OPERACOES if len(o.get("tags", [])) != 1] == []


def test_identificadores_das_operacoes_nao_se_repetem():
    ids = [o["operationId"] for _, _, o in OPERACOES]
    assert len(ids) == len(set(ids))


def test_rota_protegida_documenta_401():
    sem = [
        f"{m.upper()} {c}"
        for m, c, o in OPERACOES
        if o.get("security") and "401" not in o["responses"] and (m, c) not in COM_TOKEN_OPCIONAL
    ]
    assert sem == []


def test_rota_com_corpo_ou_parametro_documenta_422():
    sem = [
        f"{m.upper()} {c}"
        for m, c, o in OPERACOES
        if (o.get("requestBody") or o.get("parameters")) and "422" not in o["responses"]
    ]
    assert sem == []


@pytest.mark.parametrize("modelo", list(EXEMPLOS), ids=lambda m: m.__name__)
def test_exemplo_de_corpo_e_valido_para_o_schema(modelo):
    modelo.model_validate(EXEMPLOS[modelo])


def test_exemplos_chegam_ao_openapi():
    schemas = app.openapi()["components"]["schemas"]
    sem = []
    for modelo in EXEMPLOS:
        schema = schemas.get(modelo.__name__) or schemas[f"{modelo.__name__}-Input"]
        if "example" not in schema and "examples" not in schema:
            sem.append(modelo.__name__)
    assert sem == []
