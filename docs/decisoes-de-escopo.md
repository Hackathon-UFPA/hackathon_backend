# Decisões de escopo — OAuth, treinamento e Fase 4 (BE-S7-13)

Registro das decisões sobre os requisitos RF03, RF35, RF36 e RF57 e sobre as questões Q09, Q17, Q20 e Q21. O material de apoio é o documento de decisões preparado por Esdras Silva para a reunião do grupo. Aqui ficam o que foi decidido, o que isso muda no backend e o que ainda precisa de resposta.

Posição de 16/12/2026. **Nenhuma decisão muda código**: todas mantêm o que o backend já faz. Por isso esta entrega só atualiza a documentação e a [matriz de requisitos](matriz-de-requisitos.md), e **nenhum card técnico foi criado**, já que nada foi reativado.

## Decisões

| Item | Requisitos | Decisão | Efeito no backend | Card técnico |
| --- | --- | --- | --- | --- |
| Login com Google ou GitHub | RF03, Q17 | **Adiar** para depois do MVP | Nenhum. O login segue por senha (Argon2 + JWT), com perfil, recuperação de senha e confirmação de e-mail | Nenhum |
| Registrar presença no treinamento | RF36 | **Manter removido** até a resposta da Q09 estar documentada | Nenhum. Não há presença por integrante nem relatório | Nenhum |
| Aviso às equipes quando o treinamento muda | RF35 | **Não fazer** | Nenhum. Agenda e materiais seguem visíveis só às equipes aprovadas e ao comitê, sem aviso de mudança | Nenhum |
| Continuidade pós-hackathon (Fase 4) | RF57, Q20 | **Adiar** | Nenhum. A edição não tem fase posterior à premiação; ver [Fases do edital](fases-do-edital.md) | Nenhum |
| IA dentro da plataforma | Q21 | **Excluída do MVP**, como já descreve o ClickUp | Nenhum | Nenhum |

### Por quê

- **RF03 adiado.** A Q17 continua em aberto no ClickUp, e abrir um fluxo de segurança novo (parâmetro `state`, PKCE, vínculo por e-mail verificado, conta pendente) no fim da Sprint 7 traria mais risco do que ganho, porque o login por senha já cobre o cadastro. Se voltar ao escopo, precisa de card próprio, **separado do login de senha**, com a escolha dos provedores, a política de vínculo à conta existente e testes de segurança e de permissão.
- **RF36 removido.** A presença depende da Q09 (onde será o treinamento), e a resposta não está registrada em lugar nenhum. Se voltar: tabela de presença (sessão, integrante, quem registrou, quando), rotas do Organizador, relatório por equipe e testes de acesso.
- **Aviso de mudança do treinamento não será feito.** Como não haverá aviso, não é preciso definir a política de e-mail. As sessões e os materiais já guardam `atualizado_em`, que serviria de gatilho caso a decisão mude (canal in-app e agendador de lembretes já existem).
- **Fase 4 adiada.** Exigiria definir o que é um encaminhamento (quem registra, sobre qual equipe, com quais campos) e uma fase nova no edital, com transições e permissões.

## Rastreabilidade

| Requisito | Situação no backend | Decisão | Onde está |
| --- | --- | --- | --- |
| RF03 | Não implementado | Adiado | [D03](divergencias-e-decisoes.md#d03) |
| RF35 | Parcial: agenda e materiais existem, sem aviso de mudança | Aviso não será feito | [D15](divergencias-e-decisoes.md#d15) |
| RF36 | Não implementado | Mantido removido | [D16](divergencias-e-decisoes.md#d16) |
| RF57 | Não implementado | Adiado | [D16](divergencias-e-decisoes.md#d16) |
| Q09 | Sessão com local ou link; sem aviso | Resposta ainda sem registro | Ver abaixo |
| Q17 | Em aberto | Segue aberta; RF03 adiado | [D03](divergencias-e-decisoes.md#d03) |
| Q20 | Marcada como respondida no ClickUp | Resposta ainda sem registro; Fase 4 adiada | [D16](divergencias-e-decisoes.md#d16) |
| Q21 | Marcada como respondida | Excluída do MVP | — |

## O que continua pendente

Estas respostas não estão no ClickUp nem no repositório e precisam de quem as tem (professor ou Squad 1):

1. A resposta registrada para **Q09** e **Q20**, que aparecem como resolvidas.
2. O texto exato da **RN23**, citada no card e sem referência no repositório (ver [D32](divergencias-e-decisoes.md#d32)).
3. A confirmação de que **RF36 não é necessário para a avaliação do projeto**.

## Ata

- **Data do registro:** 16/12/2026.
- **Base:** documento de decisões do BE-S7-13 (Esdras Silva), com a sugestão do documento adotada em cada item.
- **Registrado por:** Hiago Silva.
- **Confirmação do grupo e do professor:** pendente. Este registro não substitui a validação do Squad 1.
- **Cards técnicos criados:** nenhum, porque nenhuma funcionalidade foi reativada.
- **Link da ata no ClickUp (card BE-S7-13):** a ser preenchido ao anexar este documento ao card.
