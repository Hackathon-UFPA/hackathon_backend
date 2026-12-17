"""Regras para nomes digitados nos formulários.

Nome de pessoa, de organização, de equipe ou de hackathon precisa ter ao menos uma letra:
"12345" ou "!!!" não identificam ninguém e quebram listas, e-mails e a página pública.
Números continuam permitidos junto com letras ("Hackathon 2026", "Equipe 7").
"""

from typing import Annotated

from pydantic import AfterValidator, StringConstraints

TAMANHO_MAXIMO_DO_NOME = 255
MENSAGEM_SEM_LETRA = "Precisa ter pelo menos uma letra (não pode ser só números ou símbolos)"


def exigir_letra(valor: str) -> str:
    if not any(c.isalpha() for c in valor):
        raise ValueError(MENSAGEM_SEM_LETRA)
    return valor


Nome = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TAMANHO_MAXIMO_DO_NOME),
    AfterValidator(exigir_letra),
]
