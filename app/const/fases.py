"""Regras provisórias das fases do edital (BE-S7-05, RF59), à espera de validação do Squad 1.

Tudo o que muda de fase consulta este arquivo, então ajustar uma regra é mexer aqui."""

from app.const.enums import FaseDoEdital
from app.const.enums import StatusHackathon as S

# Um passo por vez. CANCELADO vale de qualquer estado que ainda não terminou. FINALIZADO e
# CANCELADO são finais.
TRANSICOES: dict[S, frozenset[S]] = {
    S.RASCUNHO: frozenset({S.INSCRICOES, S.CANCELADO}),
    S.INSCRICOES: frozenset({S.INSCRICOES_ENCERRADAS, S.CANCELADO}),
    S.INSCRICOES_ENCERRADAS: frozenset({S.ATIVO, S.CANCELADO}),
    S.ATIVO: frozenset({S.EM_AVALIACAO, S.CANCELADO}),
    S.EM_AVALIACAO: frozenset({S.FINALIZADO, S.CANCELADO}),
    S.FINALIZADO: frozenset(),
    S.CANCELADO: frozenset(),
}

# Único retrocesso permitido: reabrir as inscrições, com justificativa e novo prazo, enquanto o
# resultado científico não foi homologado.
REABERTURAS: dict[S, S] = {S.INSCRICOES_ENCERRADAS: S.INSCRICOES}

STATUS_FINAIS = frozenset({S.FINALIZADO, S.CANCELADO})

# O envio de proposta só vale com a edição em um destes status (além da janela de datas).
STATUS_COM_ENVIO_DE_PROPOSTA = frozenset({S.INSCRICOES, S.INSCRICOES_ENCERRADAS, S.ATIVO})

# (campo do início, campo do fim) de cada fase. A homologação das equipes começa quando as
# inscrições terminam.
CAMPOS_DA_FASE: dict[FaseDoEdital, tuple[str, str]] = {
    FaseDoEdital.INSCRICOES: ("inscricoes_inicio", "inscricoes_fim"),
    FaseDoEdital.HOMOLOGACAO: ("inscricoes_fim", "homologacao_fim"),
    FaseDoEdital.PROPOSTAS: ("propostas_inicio", "propostas_fim"),
}

# Em que status cada fase aceita prorrogação.
STATUS_QUE_ACEITAM_PRORROGACAO: dict[FaseDoEdital, frozenset[S]] = {
    FaseDoEdital.INSCRICOES: frozenset({S.INSCRICOES}),
    FaseDoEdital.HOMOLOGACAO: frozenset({S.INSCRICOES, S.INSCRICOES_ENCERRADAS}),
    FaseDoEdital.PROPOSTAS: frozenset({S.INSCRICOES, S.INSCRICOES_ENCERRADAS, S.ATIVO}),
}

# Datas do edital que ficam travadas depois da homologação do resultado científico e nas edições
# finalizadas ou canceladas.
CAMPOS_DE_PRAZO = (
    "inscricoes_inicio",
    "inscricoes_fim",
    "homologacao_fim",
    "propostas_inicio",
    "propostas_fim",
)

TAMANHO_MINIMO_DA_JUSTIFICATIVA = 10
TAMANHO_MAXIMO_DA_JUSTIFICATIVA = 1000
