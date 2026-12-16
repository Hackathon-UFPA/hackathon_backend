from enum import StrEnum


class CodigoPendenciaPublicacao(StrEnum):
    """O que impede publicar os vencedores e o resultado final (BE-S7-03).

    Fica fora de `enums.py` de propósito: aquele arquivo espelha só os tipos do Postgres.
    """

    EDICAO_EM_RASCUNHO = "EDICAO_EM_RASCUNHO"
    HACKATHON_CANCELADO = "HACKATHON_CANCELADO"
    RESULTADO_FINAL_NAO_HOMOLOGADO = "RESULTADO_FINAL_NAO_HOMOLOGADO"
    FINALISTAS_NAO_SELECIONADOS = "FINALISTAS_NAO_SELECIONADOS"
    PREMIACAO_NAO_APROVADA = "PREMIACAO_NAO_APROVADA"
