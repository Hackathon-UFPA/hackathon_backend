"""Escrita de CSV segura para abrir em planilhas (BE-S7-08, RF63, RNF16).

Formato: RFC 4180 (vírgula, aspas duplas quando preciso, linhas terminadas em CRLF), UTF-8 com
BOM para o Excel reconhecer os acentos. Valores que uma planilha trataria como fórmula recebem
um apóstrofo na frente (CSV injection, orientação da OWASP)."""

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum

BOM = "﻿"
TERMINADOR = "\r\n"

# Uma célula que começa com um destes caracteres vira fórmula no Excel, no LibreOffice e no Google
# Planilhas. Tabulação e retorno de carro também entram: algumas planilhas os ignoram antes de
# avaliar o resto da célula.
INICIOS_DE_FORMULA = ("=", "+", "-", "@")
INICIOS_DE_CONTROLE = ("\t", "\r")
ESPACOS_IGNORADOS = " \t\r\n\x00"


def proteger_formula(texto: str) -> str:
    """Põe um apóstrofo antes do texto que uma planilha executaria como fórmula.

    O teste ignora espaços e quebras no começo, porque `" =1+1"` também é avaliado por algumas
    planilhas."""
    if not texto:
        return texto
    if texto.startswith(INICIOS_DE_CONTROLE) or texto.lstrip(ESPACOS_IGNORADOS).startswith(
        INICIOS_DE_FORMULA
    ):
        return "'" + texto
    return texto


def formatar_celula(valor: object) -> str:
    """Texto de uma célula. Só `str` passa pela proteção contra fórmulas: números, datas e ids
    vêm do banco e são formatados por regra própria, sem sinal nem espaço no começo."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "SIM" if valor else "NAO"
    if isinstance(valor, Enum):
        return str(valor.value)
    if isinstance(valor, Decimal):
        return format(valor, "f")
    if isinstance(valor, datetime):
        momento = valor.replace(tzinfo=UTC) if valor.tzinfo is None else valor.astimezone(UTC)
        return momento.isoformat(timespec="seconds").replace("+00:00", "Z")
    if isinstance(valor, str):
        return proteger_formula(valor)
    return str(valor)


class EscritorCsv:
    """Monta trechos de CSV. Cada chamada devolve as linhas pedidas já terminadas em CRLF."""

    def __init__(self) -> None:
        self._buffer = io.StringIO()
        self._escritor = csv.writer(self._buffer, lineterminator=TERMINADOR)

    def linhas(self, linhas: Iterable[Sequence[object]]) -> str:
        for linha in linhas:
            self._escritor.writerow([formatar_celula(valor) for valor in linha])
        trecho = self._buffer.getvalue()
        self._buffer.seek(0)
        self._buffer.truncate(0)
        return trecho
