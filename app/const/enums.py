from enum import Enum, StrEnum

from sqlalchemy import Enum as SAEnum


# Perfis do RF06. Líder técnico não é papel: é membros_equipe.funcao = LIDER
class PapelUsuario(StrEnum):
    PARTICIPANTE = "PARTICIPANTE"
    MENTOR = "MENTOR"
    COMITE_TECNICO = "COMITE_TECNICO"
    COMITE_CIENTIFICO = "COMITE_CIENTIFICO"
    ORGANIZADOR = "ORGANIZADOR"
    # Time de desenvolvimento: acesso a todas as rotas para testes (exceção à RN24)
    DEV = "DEV"


class StatusHackathon(StrEnum):
    RASCUNHO = "RASCUNHO"
    INSCRICOES = "INSCRICOES"
    INSCRICOES_ENCERRADAS = "INSCRICOES_ENCERRADAS"
    ATIVO = "ATIVO"
    EM_AVALIACAO = "EM_AVALIACAO"
    FINALIZADO = "FINALIZADO"
    CANCELADO = "CANCELADO"


class FuncaoMembro(StrEnum):
    LIDER = "LIDER"
    DESENVOLVEDOR = "DESENVOLVEDOR"
    DESIGNER = "DESIGNER"
    NEGOCIOS = "NEGOCIOS"
    OUTRO = "OUTRO"


class CategoriaArtefato(StrEnum):
    REPOSITORIO_CODIGO = "REPOSITORIO_CODIGO"
    DIAGRAMA = "DIAGRAMA"
    VIDEO = "VIDEO"
    APRESENTACAO = "APRESENTACAO"
    DOCUMENTACAO = "DOCUMENTACAO"
    PROTOTIPO = "PROTOTIPO"
    OUTRO = "OUTRO"


class CategoriaEquipe(StrEnum):
    """Indicada pelo líder ao montar a equipe (decisão de 05/11, BE-S5-01)."""

    ESTUDANTES = "ESTUDANTES"
    PROFISSIONAIS = "PROFISSIONAIS"
    MISTA = "MISTA"


class TipoIntegrante(StrEnum):
    """Indicado pelo líder para cada pessoa da equipe; define qual vínculo ela vai comprovar."""

    ESTUDANTE = "ESTUDANTE"
    PROFISSIONAL = "PROFISSIONAL"


class SituacaoEquipe(StrEnum):
    EM_FORMACAO = "EM_FORMACAO"
    AGUARDANDO_HOMOLOGACAO = "AGUARDANDO_HOMOLOGACAO"
    HOMOLOGADA = "HOMOLOGADA"
    NAO_HOMOLOGADA = "NAO_HOMOLOGADA"


class StatusConvite(StrEnum):
    PENDENTE = "PENDENTE"
    ACEITO = "ACEITO"
    RECUSADO = "RECUSADO"
    CANCELADO = "CANCELADO"


class TipoTermo(StrEnum):
    REGULAMENTO = "REGULAMENTO"
    TERMO_CONSENTIMENTO = "TERMO_CONSENTIMENTO"


class StatusComprovante(StrEnum):
    PENDENTE = "PENDENTE"
    APROVADO = "APROVADO"
    RECUSADO = "RECUSADO"


class StatusProposta(StrEnum):
    RASCUNHO = "RASCUNHO"
    ENVIADA = "ENVIADA"


class TipoMarcoMentoria(StrEnum):
    PARCIAL = "PARCIAL"
    FINAL = "FINAL"


class TipoProtocolo(StrEnum):
    INSCRICAO_EQUIPE = "INSCRICAO_EQUIPE"
    PROPOSTA = "PROPOSTA"


class FaseRubrica(StrEnum):
    """Cada edição tem uma rubrica por fase, com critérios e pesos independentes (BE-S5-08)."""

    PROPOSTA = "PROPOSTA"  # avaliação científica das propostas
    PROJETO_FINAL = "PROJETO_FINAL"


class StatusAvaliacao(StrEnum):
    RASCUNHO = "RASCUNHO"
    ENVIADA = "ENVIADA"


class RecomendacaoAvaliacao(StrEnum):
    APROVACAO = "APROVACAO"
    REPROVACAO = "REPROVACAO"


class ClassificacaoProjetoFinal(StrEnum):
    """Classificação única dada pelo Comitê Técnico a cada projeto final (BE-S6-10)."""

    IDEIAS_INOVADORAS = "IDEIAS_INOVADORAS"
    PRODUTOS_STARTUPS = "PRODUTOS_STARTUPS"
    NAO_APROVADO = "NAO_APROVADO"


class SituacaoResultadoFinal(StrEnum):
    """Situação de um projeto no resultado final homologado (BE-S6-12)."""

    CLASSIFICADO = "CLASSIFICADO"  # entrou em uma trilha, com posição
    NAO_APROVADO = "NAO_APROVADO"  # classificação técnica consolidada NAO_APROVADO


class EstadoSelecaoFinalistas(StrEnum):
    CONCLUIDA = "CONCLUIDA"


class EstadoFinalista(StrEnum):
    SELECIONADO = "SELECIONADO"


class FormatoApresentacaoFinalista(StrEnum):
    PRESENCIAL = "PRESENCIAL"
    ONLINE = "ONLINE"
    HIBRIDO = "HIBRIDO"


class EstadoDecisaoPremiacao(StrEnum):
    APROVADA = "APROVADA"


class TipoEventoPremiacao(StrEnum):
    PREMIO_CRIADO = "PREMIO_CRIADO"
    PREMIO_ATUALIZADO = "PREMIO_ATUALIZADO"
    PREMIO_REMOVIDO = "PREMIO_REMOVIDO"
    PREMIO_ATRIBUIDO = "PREMIO_ATRIBUIDO"
    ATRIBUICAO_REMOVIDA = "ATRIBUICAO_REMOVIDA"
    PREMIACAO_APROVADA = "PREMIACAO_APROVADA"


class TipoSolicitacaoDados(StrEnum):
    ACESSO = "ACESSO"
    EXCLUSAO = "EXCLUSAO"


class SituacaoSolicitacaoDados(StrEnum):
    ABERTA = "ABERTA"
    RESPONDIDA = "RESPONDIDA"


class EventoSolicitacaoDados(StrEnum):
    CRIADA = "CRIADA"
    RESPONDIDA = "RESPONDIDA"


class FaseDoEdital(StrEnum):
    """Fases com prazo próprio no edital, que o Organizador pode prorrogar (BE-S7-05, RF59)."""

    INSCRICOES = "INSCRICOES"
    HOMOLOGACAO = "HOMOLOGACAO"
    PROPOSTAS = "PROPOSTAS"


class TipoMudancaDeFase(StrEnum):
    TRANSICAO = "TRANSICAO"  # muda o status da edição
    REABERTURA = "REABERTURA"  # volta das inscrições encerradas para as abertas, com novo prazo
    PRORROGACAO = "PRORROGACAO"  # adia o fim de uma fase, sem mudar o status


class ConjuntoExportacao(StrEnum):
    """Conjuntos de dados que o Organizador exporta em CSV (BE-S7-08, RF63)."""

    INSCRITOS = "INSCRITOS"
    AVALIACOES = "AVALIACOES"
    RESULTADOS_CIENTIFICOS = "RESULTADOS_CIENTIFICOS"
    RESULTADOS_FINAIS = "RESULTADOS_FINAIS"


class FluxoAuditoria(StrEnum):
    """Fluxos críticos acompanhados pela trilha de auditoria (BE-S7-10, RNF18)."""

    EQUIPE = "EQUIPE"
    PROPOSTA = "PROPOSTA"
    AVALIACAO = "AVALIACAO"
    RESULTADO = "RESULTADO"
    FASE = "FASE"  # status, datas e cronograma da edição; a BE-S7-05 usa este fluxo
    MENTORIA = "MENTORIA"
    PREMIACAO = "PREMIACAO"
    EXPORTACAO = "EXPORTACAO"
    PAINEL = "PAINEL"
    COMUNICACAO = "COMUNICACAO"  # comunicados da edição (BE-S7-07)
    USUARIO = "USUARIO"  # gestão de contas pelo Organizador e Comitê Científico (RF07, BE-S7-14)


class EstadoComunicado(StrEnum):
    RASCUNHO = "RASCUNHO"
    AGENDADO = "AGENDADO"
    PUBLICADO = "PUBLICADO"
    CANCELADO = "CANCELADO"


class CanalNotificacao(StrEnum):
    PLATAFORMA = "PLATAFORMA"
    EMAIL = "EMAIL"  # reservado: depende da decisão Q16 e da infraestrutura de e-mail


class StatusEnvioNotificacao(StrEnum):
    PENDENTE = "PENDENTE"
    ENVIADO = "ENVIADO"
    FALHA = "FALHA"


class TipoNotificacao(StrEnum):
    """Natureza de uma notificação da central in-app (BE-S5-04). CHAT e PRAZO só têm o canal
    in-app; os produtores deles chegam com BE-S6-06 e BE-S7-06/07."""

    CONVITE = "CONVITE"
    ACEITE = "ACEITE"  # resposta (aceite ou recusa) a um convite; veja `dados.resposta`
    INSCRICAO = "INSCRICAO"  # inscrição concluída e equipe homologada
    PROPOSTA = "PROPOSTA"
    RESULTADO = "RESULTADO"
    MENTOR = "MENTOR"
    CHAT = "CHAT"  # nunca gera e-mail (RN32)
    PRAZO = "PRAZO"
    RESULTADO_FINAL = "RESULTADO_FINAL"  # resultado técnico definitivo (BE-S6-12)
    FINALISTA = "FINALISTA"  # convocação para apresentação (BE-S7-01)
    COMUNICADO = "COMUNICADO"  # comunicado do Organizador (BE-S7-07); nunca gera e-mail


class TipoOrganizacao(StrEnum):
    EMPRESA = "EMPRESA"
    INSTITUICAO_ENSINO = "INSTITUICAO_ENSINO"
    OUTRO = "OUTRO"


class SituacaoConta(StrEnum):
    PENDENTE = "PENDENTE"
    ATIVA = "ATIVA"


class FinalidadeToken(StrEnum):
    """Para que serve um token de uso único enviado por e-mail (BE-S5-07)."""

    REDEFINICAO_SENHA = "REDEFINICAO_SENHA"
    CONFIRMACAO_EMAIL = "CONFIRMACAO_EMAIL"


class TipoEmail(StrEnum):
    """Cada tipo tem um template em `app/templates/emails/` (RNF28, RF60)."""

    CONFIRMACAO_EMAIL = "CONFIRMACAO_EMAIL"
    RECUPERACAO_SENHA = "RECUPERACAO_SENHA"
    DEFINICAO_SENHA = "DEFINICAO_SENHA"
    CONVITE_EQUIPE = "CONVITE_EQUIPE"
    INSCRICAO_CONCLUIDA = "INSCRICAO_CONCLUIDA"
    EQUIPE_HOMOLOGADA = "EQUIPE_HOMOLOGADA"
    PROTOCOLO_PROPOSTA = "PROTOCOLO_PROPOSTA"
    RESULTADO_PROPOSTA = "RESULTADO_PROPOSTA"
    ATRIBUICAO_MENTOR = "ATRIBUICAO_MENTOR"
    COMPROVANTE_CONFERIDO = "COMPROVANTE_CONFERIDO"


class StatusEmail(StrEnum):
    PENDENTE = "PENDENTE"  # na fila: ainda não tentou, ou aguardando a próxima tentativa
    ENVIANDO = "ENVIANDO"  # reservado por um worker
    ENVIADO = "ENVIADO"  # o provedor aceitou a mensagem
    FALHA = "FALHA"  # erro permanente ou tentativas esgotadas; só sai daqui com reenvio manual


def pg_enum(enum_cls: type[Enum], nome: str):
    """Mapeia um Enum Python para o tipo ENUM nativo do Postgres (criado pelo Flyway)."""
    return SAEnum(
        enum_cls,
        name=nome,
        create_type=False,
        values_callable=lambda e: [m.value for m in e],
    )
