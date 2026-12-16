"""Regras da trilha de auditoria (BE-S7-10): as ações, o fluxo de cada uma e os campos que podem
ser gravados. Ações e referências são texto no banco; por isso não ficam em `app/const/enums.py`.

A lista de campos é fechada. Senha, token, e-mail, nota, parecer, comentário, motivo e conteúdo da
proposta não estão nela, e `app.services.auditoria` recusa qualquer campo de fora."""

from enum import StrEnum

from app.const.enums import FluxoAuditoria


class AcaoAuditoria(StrEnum):
    """O que aconteceu. No banco é texto: uma ação nova não precisa de migration, só de uma linha
    aqui e do fluxo dela em `FLUXOS`."""

    EQUIPE_CRIADA = "EQUIPE_CRIADA"
    EQUIPE_ALTERADA = "EQUIPE_ALTERADA"
    COMPOSICAO_ALTERADA = "COMPOSICAO_ALTERADA"
    MEMBRO_ADICIONADO = "MEMBRO_ADICIONADO"
    MEMBRO_ALTERADO = "MEMBRO_ALTERADO"
    MEMBRO_REMOVIDO = "MEMBRO_REMOVIDO"
    INSCRICAO_CONCLUIDA = "INSCRICAO_CONCLUIDA"
    EQUIPE_HOMOLOGADA = "EQUIPE_HOMOLOGADA"
    HOMOLOGACAO_REVERTIDA = "HOMOLOGACAO_REVERTIDA"

    PROPOSTA_ENVIADA = "PROPOSTA_ENVIADA"
    PROPOSTA_REENVIADA = "PROPOSTA_REENVIADA"
    SUBMISSAO_FINAL_ENVIADA = "SUBMISSAO_FINAL_ENVIADA"

    AVALIADORES_DISTRIBUIDOS = "AVALIADORES_DISTRIBUIDOS"
    AVALIADORES_REDISTRIBUIDOS = "AVALIADORES_REDISTRIBUIDOS"
    AVALIADOR_SUBSTITUIDO = "AVALIADOR_SUBSTITUIDO"
    CONFLITO_REGISTRADO = "CONFLITO_REGISTRADO"
    AVALIACAO_ENVIADA = "AVALIACAO_ENVIADA"

    PESOS_ALTERADOS = "PESOS_ALTERADOS"
    VISIBILIDADE_DA_NOTA_ALTERADA = "VISIBILIDADE_DA_NOTA_ALTERADA"
    RESULTADO_CIENTIFICO_HOMOLOGADO = "RESULTADO_CIENTIFICO_HOMOLOGADO"
    RESULTADO_FINAL_HOMOLOGADO = "RESULTADO_FINAL_HOMOLOGADO"
    FINALISTAS_SELECIONADOS = "FINALISTAS_SELECIONADOS"
    RESULTADOS_PUBLICADOS = "RESULTADOS_PUBLICADOS"

    EDICAO_CRIADA = "EDICAO_CRIADA"
    EDICAO_ALTERADA = "EDICAO_ALTERADA"
    STATUS_DA_EDICAO_ALTERADO = "STATUS_DA_EDICAO_ALTERADO"
    INSCRICOES_REABERTAS = "INSCRICOES_REABERTAS"
    FASE_PRORROGADA = "FASE_PRORROGADA"
    EDICAO_EXCLUIDA = "EDICAO_EXCLUIDA"
    FASE_CRIADA = "FASE_CRIADA"
    FASE_ALTERADA = "FASE_ALTERADA"
    FASE_EXCLUIDA = "FASE_EXCLUIDA"
    TREINAMENTO_CONCLUIDO = "TREINAMENTO_CONCLUIDO"

    MENTOR_CADASTRADO = "MENTOR_CADASTRADO"
    MENTOR_ALTERADO = "MENTOR_ALTERADO"
    MENTOR_ATIVADO = "MENTOR_ATIVADO"
    MENTOR_REATIVADO = "MENTOR_REATIVADO"
    MENTOR_DESATIVADO = "MENTOR_DESATIVADO"
    MENTOR_ATRIBUIDO = "MENTOR_ATRIBUIDO"
    MENTOR_SUBSTITUIDO = "MENTOR_SUBSTITUIDO"
    MENTORIA_ENCERRADA = "MENTORIA_ENCERRADA"

    PREMIO_CRIADO = "PREMIO_CRIADO"
    PREMIO_ATUALIZADO = "PREMIO_ATUALIZADO"
    PREMIO_REMOVIDO = "PREMIO_REMOVIDO"
    PREMIO_ATRIBUIDO = "PREMIO_ATRIBUIDO"
    ATRIBUICAO_REMOVIDA = "ATRIBUICAO_REMOVIDA"
    PREMIACAO_APROVADA = "PREMIACAO_APROVADA"

    EXPORTACAO_INICIADA = "EXPORTACAO_INICIADA"

    PAINEL_CONSULTADO = "PAINEL_CONSULTADO"

    COMUNICADO_CRIADO = "COMUNICADO_CRIADO"
    COMUNICADO_AGENDADO = "COMUNICADO_AGENDADO"
    COMUNICADO_PUBLICADO = "COMUNICADO_PUBLICADO"
    COMUNICADO_CANCELADO = "COMUNICADO_CANCELADO"
    COMUNICADO_DESTINATARIOS_CONSULTADOS = "COMUNICADO_DESTINATARIOS_CONSULTADOS"

    USUARIO_CADASTRADO = "USUARIO_CADASTRADO"
    USUARIO_ALTERADO = "USUARIO_ALTERADO"
    USUARIO_DESATIVADO = "USUARIO_DESATIVADO"
    USUARIO_REATIVADO = "USUARIO_REATIVADO"


class ReferenciaAuditoria(StrEnum):
    """Tipo do registro a que o evento se refere (`referencia_id`)."""

    EQUIPE = "EQUIPE"
    PROPOSTA = "PROPOSTA"
    AVALIACAO = "AVALIACAO"
    EDICAO = "EDICAO"
    FASE_CRONOGRAMA = "FASE_CRONOGRAMA"
    RESULTADO = "RESULTADO"
    MENTOR = "MENTOR"
    PREMIO = "PREMIO"
    EXPORTACAO = "EXPORTACAO"
    COMUNICADO = "COMUNICADO"
    USUARIO = "USUARIO"


A = AcaoAuditoria

FLUXOS: dict[FluxoAuditoria, tuple[A, ...]] = {
    FluxoAuditoria.EQUIPE: (
        A.EQUIPE_CRIADA,
        A.EQUIPE_ALTERADA,
        A.COMPOSICAO_ALTERADA,
        A.MEMBRO_ADICIONADO,
        A.MEMBRO_ALTERADO,
        A.MEMBRO_REMOVIDO,
        A.INSCRICAO_CONCLUIDA,
        A.EQUIPE_HOMOLOGADA,
        A.HOMOLOGACAO_REVERTIDA,
    ),
    FluxoAuditoria.PROPOSTA: (A.PROPOSTA_ENVIADA, A.PROPOSTA_REENVIADA, A.SUBMISSAO_FINAL_ENVIADA),
    FluxoAuditoria.AVALIACAO: (
        A.AVALIADORES_DISTRIBUIDOS,
        A.AVALIADORES_REDISTRIBUIDOS,
        A.AVALIADOR_SUBSTITUIDO,
        A.CONFLITO_REGISTRADO,
        A.AVALIACAO_ENVIADA,
    ),
    FluxoAuditoria.RESULTADO: (
        A.PESOS_ALTERADOS,
        A.VISIBILIDADE_DA_NOTA_ALTERADA,
        A.RESULTADO_CIENTIFICO_HOMOLOGADO,
        A.RESULTADO_FINAL_HOMOLOGADO,
        A.FINALISTAS_SELECIONADOS,
        A.RESULTADOS_PUBLICADOS,
    ),
    FluxoAuditoria.FASE: (
        A.EDICAO_CRIADA,
        A.EDICAO_ALTERADA,
        A.STATUS_DA_EDICAO_ALTERADO,
        A.INSCRICOES_REABERTAS,
        A.FASE_PRORROGADA,
        A.EDICAO_EXCLUIDA,
        A.FASE_CRIADA,
        A.FASE_ALTERADA,
        A.FASE_EXCLUIDA,
        A.TREINAMENTO_CONCLUIDO,
    ),
    FluxoAuditoria.MENTORIA: (
        A.MENTOR_CADASTRADO,
        A.MENTOR_ALTERADO,
        A.MENTOR_ATIVADO,
        A.MENTOR_REATIVADO,
        A.MENTOR_DESATIVADO,
        A.MENTOR_ATRIBUIDO,
        A.MENTOR_SUBSTITUIDO,
        A.MENTORIA_ENCERRADA,
    ),
    FluxoAuditoria.PREMIACAO: (
        A.PREMIO_CRIADO,
        A.PREMIO_ATUALIZADO,
        A.PREMIO_REMOVIDO,
        A.PREMIO_ATRIBUIDO,
        A.ATRIBUICAO_REMOVIDA,
        A.PREMIACAO_APROVADA,
    ),
    FluxoAuditoria.EXPORTACAO: (A.EXPORTACAO_INICIADA,),
    FluxoAuditoria.PAINEL: (A.PAINEL_CONSULTADO,),
    FluxoAuditoria.COMUNICACAO: (
        A.COMUNICADO_CRIADO,
        A.COMUNICADO_AGENDADO,
        A.COMUNICADO_PUBLICADO,
        A.COMUNICADO_CANCELADO,
        A.COMUNICADO_DESTINATARIOS_CONSULTADOS,
    ),
    FluxoAuditoria.USUARIO: (
        A.USUARIO_CADASTRADO,
        A.USUARIO_ALTERADO,
        A.USUARIO_DESATIVADO,
        A.USUARIO_REATIVADO,
    ),
}
FLUXO_DA_ACAO = {acao: fluxo for fluxo, acoes in FLUXOS.items() for acao in acoes}

CAMPOS_DA_EQUIPE = ("nome", "categoria", "situacao")
CAMPOS_DO_MEMBRO = ("usuario_id", "funcao", "tipo_integrante")
CAMPOS_DA_FASE = ("nome", "inicio", "fim", "publicado")
CAMPOS_DO_MENTOR = ("ativo", "max_equipes", "empresa_parceira", "area_atuacao")
# Configuração da edição. A descrição fica de fora por ser texto longo.
CAMPOS_DA_EDICAO = (
    "nome",
    "tema",
    "local",
    "status",
    "data_inicio",
    "data_fim",
    "inscricoes_inicio",
    "inscricoes_fim",
    "homologacao_fim",
    "propostas_inicio",
    "propostas_fim",
    "min_integrantes",
    "max_integrantes",
    "avaliadores_por_proposta",
    "avaliadores_por_projeto_final",
    "aceita_equipe_estudantes",
    "aceita_equipe_profissionais",
    "aceita_equipe_mista",
    "exige_autodeclaracao",
    "exige_comprovante_estudante",
    "exige_comprovante_profissional",
    "peso_comite_cientifico",
    "peso_comite_tecnico",
    "nota_final_visivel_equipes",
    "treinamento_concluido_em",
)

CAMPOS_PERMITIDOS: dict[ReferenciaAuditoria, frozenset[str]] = {
    ReferenciaAuditoria.EQUIPE: frozenset(
        {
            *CAMPOS_DA_EQUIPE,
            *CAMPOS_DO_MEMBRO,
            "integrantes",
            "convites_enviados",
            "convites_cancelados",
            "convite_id",
            "protocolo",
            "avaliador_id",
            "mentor_id",
            "atribuicao_id",
        }
    ),
    ReferenciaAuditoria.PROPOSTA: frozenset(
        {
            "equipe_id",
            "versao",
            "protocolo",
            "campos_alterados",
            "fase",
            "avaliador_ids",
            "entrega_id",
        }
    ),
    ReferenciaAuditoria.AVALIACAO: frozenset({"fase", "submissao_id", "status"}),
    ReferenciaAuditoria.EDICAO: frozenset(
        {
            *CAMPOS_DA_EDICAO,
            # Distribuição de avaliadores
            "fase",
            "designacoes",
            "removidas",
            "submissao_id",
            "avaliador_id",
            # Decisão da premiação
            "total_premios",
            "total_atribuicoes",
            # Consulta do painel: a lista pedida e os filtros, sem o texto buscado
            "lista",
            "filtros",
            "com_busca",
            "situacao",
            "categoria",
            "proposta",
            "tema_id",
            "resultado",
            "avaliacao",
        }
    ),
    ReferenciaAuditoria.FASE_CRONOGRAMA: frozenset(CAMPOS_DA_FASE),
    ReferenciaAuditoria.RESULTADO: frozenset(
        {
            "total_propostas",
            "total_aprovadas",
            "aprovadas",
            "total_projetos",
            "total_classificados",
            "total_nao_aprovados",
            "divulgar_posicoes",
            "peso_comite_cientifico",
            "peso_comite_tecnico",
            "finalistas",
            "submissao_id",
            "trilha_codigo",
            "posicao",
            "total_vencedores",
            "total_finalistas",
            "posicoes_divulgadas",
        }
    ),
    ReferenciaAuditoria.MENTOR: frozenset({*CAMPOS_DO_MENTOR, "campos_alterados"}),
    ReferenciaAuditoria.PREMIO: frozenset(
        {"nome", "trilha_codigo", "valor", "finalista_id", "equipe_id", "submissao_id"}
    ),
    ReferenciaAuditoria.EXPORTACAO: frozenset(
        {
            "conjunto",
            "filtros",
            "situacao_equipe",
            "categoria",
            "tipo_integrante",
            "fase",
            "andamento",
            "aprovada",
            "situacao",
            "trilha_codigo",
        }
    ),
    # Sem título, corpo, lista de destinatários nem e-mail: só estado, datas, contagem e as chaves
    # do segmento
    ReferenciaAuditoria.COMUNICADO: frozenset(
        {
            "estado",
            "agendado_para",
            "total_destinatarios",
            "segmento",
            "canais",
            "corrige_comunicado_id",
            "limite",
            "deslocamento",
        }
    ),
    # Sem nome, e-mail nem dados acadêmicos: quais campos mudaram, nunca os valores pessoais
    ReferenciaAuditoria.USUARIO: frozenset({"papel", "ativo", "campos_alterados"}),
}
