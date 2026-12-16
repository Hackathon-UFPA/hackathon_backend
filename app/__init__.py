# Tags de agrupamento do swagger. Adicione uma entrada para cada router novo.
tags = [
    {
        "name": "Atribuições de mentores",
        "description": "Mentoria de equipes aprovadas (RF38, RN16)",
    },
    {
        "name": "Entregas da mentoria",
        "description": (
            "Calendário da edição, entregas parciais e submissão final (RF65, RF39, RF44)."
        ),
    },
    {
        "name": "Painel do mentor",
        "description": "Acompanhamento das equipes designadas ao mentor (RF41)",
    },
    {"name": "Mentores", "description": "Cadastro e ativação de mentores (RF37, RN24, RN33)"},
    {"name": "Health", "description": "Verificação de saúde da API e do banco de dados"},
    {
        "name": "Autenticação",
        "description": (
            "Cadastro de participante e de organização, login, recuperação de senha, "
            "confirmação de e-mail e encerramento da sessão (RF01, RF02, RF04, RF09)"
        ),
    },
    {
        "name": "Perfil",
        "description": "Dados da própria conta, troca de e-mail e de senha (RF05, RF09)",
    },
    {
        "name": "Autodeclaração",
        "description": (
            "Declaração do próprio vínculo (estudante ou profissional), separada da comprovação "
            "aprovada (RF01, RF21, RN25)"
        ),
    },
    {
        "name": "Usuários",
        "description": (
            "Cadastro, edição, desativação e reativação de usuários por perfil (RF07, RF08, RN24)"
        ),
    },
    {
        "name": "Organizações",
        "description": "Empresas e instituições de ensino que organizam hackathons",
    },
    {
        "name": "Hackathons",
        "description": "Consulta, cadastro, edição e exclusão das edições do hackathon",
    },
    {
        "name": "Fases do edital",
        "description": (
            "Situação das fases, mudança de status, reabertura das inscrições e prorrogação "
            "de prazos, com histórico (RF59)"
        ),
    },
    {
        "name": "Conteúdo institucional",
        "description": "Apoiadores, FAQ e cronograma da edição, para a organização (RF12 a RF14)",
    },
    {
        "name": "Página pública",
        "description": "Página da edição sem login: descrição, regulamento, FAQ, cronograma e "
        "apoiadores publicados (RF10 a RF14)",
    },
    {
        "name": "Regulamento e termos (admin)",
        "description": "Versões do regulamento e dos termos: rascunho, publicação e histórico "
        "(RF11)",
    },
    {
        "name": "Treinamento (admin)",
        "description": "Sessões e materiais do treinamento, para a organização (RF35)",
    },
    {
        "name": "Treinamento",
        "description": "Agenda e materiais do treinamento, para equipes aprovadas (RF35)",
    },
    {
        "name": "Equipes",
        "description": "Criação, consulta e edição de equipes e membros (RF18, RF24)",
    },
    {
        "name": "Convites",
        "description": "Convidar integrantes, aceitar ou recusar convites (RF18, RF19)",
    },
    {
        "name": "Termos",
        "description": "Regulamento e termo de consentimento vigentes e seus aceites (RF20)",
    },
    {
        "name": "Comprovantes",
        "description": "Conferência e reenvio do comprovante de vínculo (RF21, RN25)",
    },
    {
        "name": "Inscrição",
        "description": "Painel da equipe, conclusão da inscrição e homologação (RF22, RF23, RF25)",
    },
    {
        "name": "Propostas",
        "description": "Rascunhos e envio definitivo com protocolo (RF26, RF27, RF28)",
    },
    {
        "name": "Temas",
        "description": "Cadastro, edição, ativação e exclusão de temas do edital (RF15, RN04)",
    },
    {
        "name": "Rubrica",
        "description": "Critérios, pesos e escalas da avaliação; publicação imutável (RF16, RF17)",
    },
    {
        "name": "Avaliação",
        "description": "Distribuição e avaliação científica de propostas pela rubrica (RF29, RF30)",
    },
    {
        "name": "Avaliação técnica",
        "description": (
            "Designação dos projetos finais ao Comitê Técnico e conflitos de interesse "
            "(RF47, RF48, RN13)"
        ),
    },
    {
        "name": "Resultado",
        "description": "Homologação do resultado e divulgação das propostas aprovadas (RF31, RF32)",
    },
    {
        "name": "Premiações",
        "description": (
            "Catálogo de prêmios por trilha, atribuição a finalistas e decisão do "
            "Organizador (BE-S7-02)"
        ),
    },
    {
        "name": "Publicação de resultados",
        "description": (
            "Publicação pública dos vencedores, prêmios e finalistas, com prévia e retrato "
            "imutável (BE-S7-03)"
        ),
    },
    {
        "name": "Nota final",
        "description": (
            "Pesos por comitê, composição da nota final e ranking por trilha (RF50, RF51)"
        ),
    },
    {
        "name": "Exportação CSV",
        "description": (
            "Arquivos CSV de inscritos, avaliações e resultados, com filtros e registro de "
            "cada exportação (RF63)"
        ),
    },
    {
        "name": "E-mails",
        "description": "Fila de e-mails transacionais e reenvio dos que falharam (RNF28)",
    },
    {
        "name": "Painel administrativo",
        "description": (
            "Indicadores da edição e listas filtráveis de equipes, propostas e avaliações "
            "(RF58, RF59)"
        ),
    },
    {
        "name": "Auditoria",
        "description": "Trilha imutável dos fluxos críticos: quem fez o quê, e quando (RNF18)",
    },
    {
        "name": "Lembretes de prazo",
        "description": "Rodadas do agendador de lembretes e disparo manual idempotente (BE-S7-06)",
    },
    {
        "name": "Comunicados",
        "description": (
            "Comunicados do Organizador a públicos da edição: rascunho, agendamento, "
            "publicação e histórico (BE-S7-07, RF62)"
        ),
    },
    {
        "name": "Resultado final",
        "description": "Homologação e consulta do resultado final da edição (RF52)",
    },
    {
        "name": "Finalistas",
        "description": "Seleção dos finalistas por trilha e agenda das apresentações (RF54)",
    },
    {
        "name": "Dados pessoais",
        "description": "Consulta dos próprios dados e solicitações de acesso ou exclusão (RNF17)",
    },
    {
        "name": "Notificações",
        "description": (
            "Central de notificações da própria conta: listar e marcar como lidas (RF60, RF61)"
        ),
    },
    {
        "name": "Feedbacks da mentoria",
        "description": (
            "Feedbacks do mentor às equipes que acompanha e linha do tempo da mentoria (RF40, RF42)"
        ),
    },
    {
        "name": "Chat da mentoria",
        "description": "Conversa de texto entre o mentor e a equipe, na plataforma (RF43)",
    },
]
