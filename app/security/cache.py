from fastapi import Response


def nao_armazenar_resposta(response: Response) -> None:
    """Evita guardar tokens e respostas pessoais em caches do navegador ou intermediários."""
    response.headers["Cache-Control"] = "no-store"
