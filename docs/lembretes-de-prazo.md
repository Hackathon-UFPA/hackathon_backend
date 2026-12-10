[← Voltar ao README](../README.md)

# Lembretes de prazo — BE-S7-06

RF60, RF61, RNF13, RNF18, Q16. Avisos automáticos, **só in-app** (tipo `PRAZO`, [central de notificações](central-de-notificacoes.md)), às equipes que ainda têm uma pendência perto do vencimento. Comunicados e campanhas livres do Organizador são da BE-S7-07; esta base (`notificar` + `executar_rodada` + registro de execuções) é reutilizável por ela.

## Quais prazos e quem recebe

| Prazo (origem) | `tipo_prazo` | Pendência | Quem recebe |
|---|---|---|---|
| Marco de mentoria, parcial ou final (`marcos_mentoria.data_limite`) | `MARCO` | Equipe homologada e **aprovada** sem entrega do marco | Todos os integrantes confirmados |
| Fim das propostas (`hackathon.propostas_fim`) | `PROPOSTAS` | Equipe homologada sem proposta `ENVIADA` (ausente ou rascunho) | Todos os integrantes confirmados |
| Fim das inscrições (`hackathon.inscricoes_fim`) | `INSCRICOES` | Equipe ainda `EM_FORMACAO` | **Só o líder** |

A pendência é avaliada **no momento do envio**: quem já cumpriu não recebe. Ficam de fora: equipes não homologadas ou reprovadas, contas inativas, edições `RASCUNHO`, `FINALIZADO` ou `CANCELADO`, e outras edições ou organizações (cada rodada só olha a edição do prazo). Não há lembrete para homologação, treinamento, avaliação ou cronograma extra (sem "equipe pendente" ou sem campo de prazo); isso fica para a BE-S7-07.

## Janelas

Em **horas antes do prazo**, sem sobreposição. Cada janela é `(início, fim]` em horas restantes:

| Janela | Falta | Em termos |
|---|---|---|
| 3 | mais de 24 h e até 72 h | de 72 h a 24 h antes |
| 2 | mais de 6 h e até 24 h | de 24 h a 6 h antes |
| 1 | mais de 0 h e até 6 h | últimas 6 h |

Em cada rodada vale **só a janela vigente** (a mais próxima do prazo). No instante do prazo e depois dele **nada é enviado**. Se o app ficou fora do ar, ao voltar só a janela atual sai: lembretes perdidos não são recuperados em bloco nem depois do vencimento. As janelas usam deslocamento em **horas absolutas**, sem ambiguidade de horário de verão.

## Idempotência

Chave por usuário: `prazo:{tipo_prazo}:{ref_id}:{prazo em epoch UTC}:{janela}`. O `ref_id` é o id do marco ou do hackathon. Como o prazo entra na chave, **prorrogar** abre janelas novas, e repetir a rodada (mesmo em reinício ou em várias instâncias) nunca duplica: vale o `UNIQUE (usuario_id, chave_idempotencia)` da central. Quem já recebeu o aviso é excluído já na consulta (candidatos = quem ainda não tem o aviso).

## Conteúdo e proteção de dados

`dados` traz só identificadores e a janela: `tipo_prazo`, `hackathon_id`, `referencia_id`, `equipe_id`, `janela`, `prazo_em` (UTC, ISO). Nenhum texto livre de mensagem, feedback ou entrega, e nenhum outro destinatário. O texto traz o prazo no fuso `LEMBRETES_FUSO`, por exemplo `10/06/2030 às 18:00 (UTC-03:00, America/Belem)`; no marco, o título dele (definido pela gestão da edição). O banco e as comparações são sempre em UTC (RNF13).

## Canais e opt-in

**Nenhum e-mail de lembrete nesta entrega.** Não existe preferência de notificação por usuário, e não foi criado `TipoEmail` para lembretes: o aviso é in-app (também RF60, canal "plataforma"). O `CHAT` continua sem e-mail, e `notificar` não usa a fila de e-mails. Veja [Decisões pendentes](#decisões-pendentes).

## Agendador

- **Loop** em `app/jobs/lembretes.py`, no mesmo padrão do worker de e-mail: tarefa de segundo plano criada no `lifespan` (`LEMBRETES_WORKER_ATIVO`), a cada `LEMBRETES_INTERVALO_SEGUNDOS` (60). Um erro de rodada vai para o log e o loop segue. Os testes o desligam.
- **Uma função só**: `executar_rodada(db, agora, *, hackathon_id=None, origem)`. O `agora` é injetável (testes sem relógio real nem `sleep`). Ela faz commit ao final: avisos e registro da rodada na mesma transação.
- **Trava**: `pg_try_advisory_xact_lock`, **a mesma** para o loop e para o disparo manual, sem esperar. Quem encontra a trava ocupada desiste (o loop tenta no próximo intervalo; o endpoint responde 409). A trava vence junto com a transação, inclusive se o processo cair.
- **Sem estado em memória**: tudo vem do banco, então reinício e várias instâncias são seguros.
- **Isolamento**: a consulta de cada prazo roda num savepoint e cada equipe é avisada por `notificar` (também num savepoint). Uma falha vira contagem em `falhas`; o resto da rodada segue.
- **Retry**: o que falhou não grava a chave, então a rodada seguinte (60 s depois) tenta de novo, até o prazo vencer. Não há backoff próprio porque o custo de repetir é uma consulta; o backoff continua sendo o da fila de e-mails.

## Registro de execuções

Tabela `execucoes_lembrete` (migration `V202612101000__lembretes_prazo.sql`), uma linha por edição e rodada, **só** quando houve candidatos ou falhas; rodadas vazias vão apenas para o log (`DEBUG`). Campos: `hackathon_id`, `origem` (`AGENDADOR` ou `MANUAL`), `referencia_agora`, `iniciada_em`, `concluida_em`, `candidatos`, `enviados`, `falhas`, `erro` (só a classe do erro, até 500 caracteres, sem destinatário nem texto). Não há mudança em `tipo_notificacao`: `PRAZO` já existia.

## Endpoints

Restritos ao Organizador da edição e a DEV (`gestor_do_hackathon`). 401 sem token, 403 para outro perfil, conta pendente ou edição de outra organização, 404 para hackathon inexistente.

| Rota | O que faz |
|---|---|
| `GET /admin/hackathons/{id}/lembretes/execucoes` | Rodadas da edição, mais recentes primeiro (`limite` 1 a 100, `deslocamento`; total em `X-Total-Count`) |
| `POST /admin/hackathons/{id}/lembretes/executar` | Roda agora, só para esta edição, e devolve `{candidatos, enviados, falhas}`. Idempotente (repetir dá `enviados = 0`). `409` se já houver rodada em andamento |

## Configuração

| Variável | Padrão | Descrição |
|---|---|---|
| `LEMBRETES_WORKER_ATIVO` | `true` | Liga o agendador dentro da API (os testes o desligam) |
| `LEMBRETES_INTERVALO_SEGUNDOS` | `60` | Intervalo entre rodadas |
| `LEMBRETES_FUSO` | `America/Belem` | Fuso usado só para **exibir** o prazo no texto. Inválido: a API não sobe |

## Decisões pendentes

1. **E-mail de lembrete de prazo**: sim ou não, e com opt-in? O sistema não tem preferências por usuário. Se o grupo quiser, serão necessários um novo `TipoEmail`, template e uma tabela `preferencias_notificacao` (canal e tipo), com e-mail só para quem consentiu. Até lá, só in-app.
2. Prazos de avaliação (científica e técnica) e de homologação não têm lembrete (sem campo de prazo ou sem equipe pendente). Dependem da BE-S7-07.

## Testes

`tests/test_lembretes_prazo.py`: fronteiras das janelas, exibição em Belém e em fuso com horário de verão, destinatário correto e só com pendência, sem duplicata em rodadas repetidas, em outro processo e simultâneas, trava ocupada, prorrogação, nada após o prazo, edição encerrada ou cancelada, isolamento entre edições, falha com retry, falha isolada entre prazos, registro só com candidatos ou falhas, sem e-mail, permissões e 409 dos endpoints, e o loop com relógio injetado e parada por evento.

---

[← Voltar ao README](../README.md)
