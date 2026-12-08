import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.exceptions.db import erro_de_integridade_sql, instancia_nao_encontrada
from app.exceptions.genericos import dados_com_formato_errado, erro_interno_do_servidor

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("mensagem", "status", "detalhe"),
    [
        ("violates unique constraint", 400, "Violacao de unique constraint!"),
        ("violates check constraint", 422, "Check constraint violada!"),
        ("violates foreign key constraint", 400, "Foreign key constraint violada!"),
        ("falha interna da operação", 500, "Erro do banco de dados nao documentado!"),
    ],
)
def test_erro_de_integridade_traduz_a_falha_sem_expor_a_mensagem_sql(mensagem, status, detalhe):
    with pytest.raises(HTTPException) as erro:
        erro_de_integridade_sql(IntegrityError(None, None, RuntimeError(mensagem)))

    assert (erro.value.status_code, erro.value.detail) == (status, detalhe)


@pytest.mark.parametrize(
    ("funcao", "argumentos", "status", "detalhe"),
    [
        (instancia_nao_encontrada, ("Projeto",), 404, "Instancia Projeto nao encontrada!"),
        (erro_interno_do_servidor, (), 500, "Erro interno do servidor!"),
        (dados_com_formato_errado, (), 422, "Os dados não estão no formato apropriado."),
    ],
)
def test_excecoes_http_preservam_status_e_detalhe(funcao, argumentos, status, detalhe):
    with pytest.raises(HTTPException) as erro:
        funcao(*argumentos)

    assert (erro.value.status_code, erro.value.detail) == (status, detalhe)
