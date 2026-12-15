"""BE-S7-08 (RF63, RNF16): formato do CSV e proteção contra injeção de fórmulas."""

import csv
import io
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.const.enums import CategoriaEquipe
from app.utils.csv_seguro import EscritorCsv, formatar_celula, proteger_formula

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "texto",
    [
        "=1+1",
        "+55 91 99999-0000",
        "-2+3",
        "@SUM(A1:A9)",
        '=HYPERLINK("http://evil.example","clique")',
        "\t=1+1",
        "\r=1+1",
        " =1+1",
        "  \t@x",
        "\n=1+1",
        "- item",
    ],
)
def test_texto_que_vira_formula_recebe_apostrofo(texto):
    assert proteger_formula(texto) == "'" + texto


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "Equipe Alfa",
        "a=b",
        "1+1",
        "100%",
        "João-Pedro",
        "e-mail@exemplo.com",
        "'=1",
        "#1",
        "«=»",
    ],
)
def test_texto_comum_passa_sem_alteracao(texto):
    assert proteger_formula(texto) == texto


def test_celulas_de_cada_tipo():
    id_ = UUID("12345678-1234-5678-1234-567812345678")
    assert formatar_celula(None) == ""
    assert formatar_celula(True) == "SIM"
    assert formatar_celula(False) == "NAO"
    assert formatar_celula(0) == "0"
    assert formatar_celula(7) == "7"
    assert formatar_celula(id_) == str(id_)
    assert formatar_celula(CategoriaEquipe.MISTA) == "MISTA"
    assert formatar_celula("Équipe") == "Équipe"


@pytest.mark.parametrize(
    ("numero", "esperado"),
    [
        (Decimal("8.5"), "8.5"),
        (Decimal("8.50"), "8.50"),
        (Decimal("0.00"), "0.00"),
        (Decimal("1E+2"), "100"),
        (Decimal("-1.25"), "-1.25"),
    ],
)
def test_decimal_sem_notacao_cientifica_e_sem_apostrofo(numero, esperado):
    # Só texto passa pela proteção: um número negativo legítimo não pode virar texto
    assert formatar_celula(numero) == esperado


def test_data_sai_em_utc_com_z():
    assert formatar_celula(datetime(2026, 12, 14, 20, 30, 5)) == "2026-12-14T20:30:05Z"
    assert formatar_celula(datetime(2026, 12, 14, 20, 30, 5, 999, tzinfo=UTC)) == (
        "2026-12-14T20:30:05Z"
    )
    belem = timezone(timedelta(hours=-3))
    assert formatar_celula(datetime(2026, 12, 14, 17, 30, 5, tzinfo=belem)) == (
        "2026-12-14T20:30:05Z"
    )


def test_texto_perigoso_nao_vira_formula_depois_de_escrito():
    escritor = EscritorCsv()
    saida = escritor.linhas([["=cmd|' /C calc'!A0", "+1", "ok"]])

    (linha,) = csv.reader(io.StringIO(saida))

    assert linha == ["'=cmd|' /C calc'!A0", "'+1", "ok"]
    assert all(not celula.startswith(("=", "+", "-", "@")) for celula in linha)


def test_virgula_aspas_e_quebra_de_linha_voltam_iguais():
    original = ['Silva, "Zé"', "linha 1\nlinha 2", "tab\taqui", "ç ã é — ü", "", "a\r\nb"]
    saida = EscritorCsv().linhas([original])

    (volta,) = csv.reader(io.StringIO(saida, newline=""))

    assert volta == original


def test_linhas_terminam_em_crlf_e_o_buffer_nao_acumula():
    escritor = EscritorCsv()

    primeiro = escritor.linhas([["a", "b"], ["c", "d"]])
    segundo = escritor.linhas([["e", "f"]])
    vazio = escritor.linhas([])

    assert primeiro == "a,b\r\nc,d\r\n"
    assert segundo == "e,f\r\n"
    assert vazio == ""
