from fastapi import HTTPException, status


def pesos_travados():
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            "Os pesos da nota final são definidos antes da abertura da avaliação e já estão "
            "travados: há avaliação iniciada, o resultado foi homologado ou o hackathon foi "
            "finalizado ou cancelado."
        ),
    )


def pesos_nao_configurados():
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Configure os pesos da nota final antes de liberar a nota para as equipes.",
    )


def publicacao_com_pendencias(pendencias: int):
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            f"Só é possível liberar a nota final para as equipes sem pendências. Há "
            f"{pendencias} pendência(s): consulte GET /admin/hackathons/{{id}}/ranking."
        ),
    )
