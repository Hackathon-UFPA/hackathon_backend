"""BE-S6-10: consolidação da classificação técnica entregue ao ranking (BE-S6-11). Não usa banco."""

import pytest

from app.const.enums import ClassificacaoProjetoFinal as C
from app.controllers.nota_final import TrilhaTecnica, consolidar_classificacao

pytestmark = pytest.mark.unit


def test_sem_avaliacoes_fica_pendente():
    assert consolidar_classificacao([]) is None


def test_unanimidade_vira_trilha_com_titulo():
    assert consolidar_classificacao([C.PRODUTOS_STARTUPS, C.PRODUTOS_STARTUPS]) == TrilhaTecnica(
        codigo="PRODUTOS_STARTUPS", titulo="Produtos e Startups"
    )


def test_maioria_absoluta_decide():
    assert consolidar_classificacao(
        [C.IDEIAS_INOVADORAS, C.IDEIAS_INOVADORAS, C.NAO_APROVADO]
    ) == TrilhaTecnica(codigo="IDEIAS_INOVADORAS", titulo="Ideias Inovadoras")


def test_maioria_nao_aprovado():
    assert consolidar_classificacao([C.NAO_APROVADO, C.NAO_APROVADO, C.IDEIAS_INOVADORAS]) == (
        "NAO_APROVADO"
    )


@pytest.mark.parametrize(
    "classificacoes",
    [
        [C.IDEIAS_INOVADORAS, C.PRODUTOS_STARTUPS],
        [C.IDEIAS_INOVADORAS, C.PRODUTOS_STARTUPS, C.NAO_APROVADO],
    ],
)
def test_empate_ou_sem_maioria_fica_pendente(classificacoes):
    assert consolidar_classificacao(classificacoes) is None
