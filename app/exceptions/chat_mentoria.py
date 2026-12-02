from fastapi import HTTPException, status


def limite_de_mensagens(segundos: int):
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Muitas mensagens em pouco tempo. Tente novamente em instantes.",
        headers={"Retry-After": str(segundos)},
    )


def cursor_invalido():
    raise HTTPException(
        status_code=422,
        detail="Informe só um entre antes_de e depois_de.",
    )


def seq_inexistente():
    raise HTTPException(
        status_code=422,
        detail="ate_seq é maior que a última mensagem da equipe.",
    )
