from fastapi import HTTPException, status


def resultado_final_ja_homologado():
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            "O resultado final deste hackathon já foi homologado e está bloqueado: não é mais "
            "possível alterar designações, avaliações técnicas ou o resultado."
        ),
    )


def resultado_final_com_pendencias(pendencias: int):
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            "Só é possível homologar o resultado final com todas as avaliações técnicas "
            f"elegíveis concluídas e consolidadas. Há {pendencias} pendência(s): consulte "
            "GET /admin/hackathons/{id}/resultado-final."
        ),
    )


def resultado_final_da_equipe_nao_encontrado():
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="A equipe não tem projeto no resultado final homologado deste hackathon.",
    )
