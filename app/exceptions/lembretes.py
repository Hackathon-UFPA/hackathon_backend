from fastapi import HTTPException, status


def rodada_em_andamento():
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Já existe uma rodada de lembretes em andamento. Tente novamente em instantes.",
    )
