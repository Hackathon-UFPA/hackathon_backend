from enum import StrEnum


class CodigoPendenciaNotaFinal(StrEnum):
    """O que impede de publicar o ranking final (RF50, RF51).

    Fica fora de `enums.py` de propósito: aquele arquivo espelha só os tipos do Postgres.
    """

    PESOS_NAO_CONFIGURADOS = "PESOS_NAO_CONFIGURADOS"
    # A nota científica oficial é a do resultado homologado (RF31)
    RESULTADO_NAO_HOMOLOGADO = "RESULTADO_NAO_HOMOLOGADO"
    # Projeto aprovado sem todas as avaliações técnicas concluídas (depende da BE-S6-10)
    AVALIACAO_TECNICA_PENDENTE = "AVALIACAO_TECNICA_PENDENTE"
    CLASSIFICACAO_TECNICA_PENDENTE = "CLASSIFICACAO_TECNICA_PENDENTE"
