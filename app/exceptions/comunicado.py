from fastapi import HTTPException, status


def comunicado_nao_encontrado():
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Comunicado não encontrado.")


def edicao_encerrada():
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "A edição está finalizada ou cancelada: não é possível criar, agendar nem publicar "
        "comunicados.",
    )


def estado_invalido(acao: str, estado: str):
    raise HTTPException(
        status.HTTP_409_CONFLICT, f"Não é possível {acao} um comunicado em estado {estado}."
    )


def cancelamento_apos_inicio():
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "A publicação já começou (os destinatários estão fixados) e não pode mais ser cancelada.",
    )


def data_no_passado():
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_ENTITY, "A data de agendamento precisa estar no futuro."
    )


def segmento_sem_destinatarios():
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_ENTITY, "O segmento não alcança nenhum destinatário."
    )


def segmento_acima_do_limite(total: int, limite: int):
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        f"O segmento alcança {total} destinatários, acima do limite de {limite} por comunicado.",
    )


def tema_fora_da_edicao():
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Tema não encontrado nesta edição.")


def equipe_fora_da_edicao():
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipe não encontrada nesta edição.")


def trilha_invalida(codigo: str):
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        f"A trilha '{codigo}' não existe no resultado final desta edição.",
    )


def correcao_invalida():
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "Só é possível corrigir um comunicado PUBLICADO da mesma edição.",
    )


def publicacao_em_andamento():
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "Este comunicado está sendo publicado por outra execução. Tente novamente em instantes.",
    )
