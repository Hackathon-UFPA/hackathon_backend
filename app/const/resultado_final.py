from enum import StrEnum


class CodigoPendenciaResultadoFinal(StrEnum):
    """O que impede homologar o resultado técnico definitivo (BE-S6-12).

    Reúne as pendências do ranking (BE-S6-11) e as da própria homologação. Fica fora de
    `enums.py` de propósito: aquele arquivo espelha só os tipos do Postgres.
    """

    PESOS_NAO_CONFIGURADOS = "PESOS_NAO_CONFIGURADOS"
    RESULTADO_NAO_HOMOLOGADO = "RESULTADO_NAO_HOMOLOGADO"
    AVALIACAO_TECNICA_PENDENTE = "AVALIACAO_TECNICA_PENDENTE"
    CLASSIFICACAO_TECNICA_PENDENTE = "CLASSIFICACAO_TECNICA_PENDENTE"
    # Nenhuma proposta aprovada no resultado científico: não há projeto final para homologar
    SEM_PROJETOS = "SEM_PROJETOS"
    HACKATHON_CANCELADO = "HACKATHON_CANCELADO"
