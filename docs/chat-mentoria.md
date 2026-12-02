[← Voltar ao README](../README.md)

# Chat privado equipe–mentor — BE-S6-05

Conversa em texto entre o mentor com atribuição vigente e os integrantes de uma equipe, com
histórico (RF43). Vale a atribuição vigente (RN16) e o aviso é só in-app, nunca por e-mail (RF60,
RN32). As rotas ficam na seção **Chat da mentoria** do `/docs` e exigem JWT de conta ativa.

## Quem participa

| Papel | Lê | Envia |
| --- | --- | --- |
| Mentor com atribuição vigente na equipe | Sim | Sim |
| Integrante confirmado da equipe | Sim | Sim |
| DEV | Sim | Sim |
| Gestor da organização, avaliador, outro mentor, integrante de outra equipe | Não (404) | Não (404) |

A conversa é privada: o gestor **não** lê o chat. Quem não participa recebe o mesmo 404 de uma
equipe inexistente, em qualquer rota. O 403 só aparece para conta pendente e, no resumo, para quem
não é mentor nem participante. Um mentor substituído ou com vínculo encerrado perde leitura e envio
na consulta seguinte (404). O mentor novo lê todo o histórico (as mensagens do anterior aparecem com
o nome do autor) e começa com o ponteiro de leitura em zero.

## Rotas

Todas em `/equipes/{equipe_id}/mentoria/chat`, exceto o resumo.

| Método | Caminho | Sucesso |
| --- | --- | --- |
| POST | `/mensagens` | 201 (200 na repetição da `Idempotency-Key`) |
| GET | `/mensagens?limite&antes_de&depois_de` | 200 |
| POST | `/leitura` | 200 `{ "nao_lidas": n }` |
| GET | `/nao-lidas` | 200 `{ "nao_lidas": n, "ultima_seq": n }` |
| GET | `/me/mentoria/chat/resumo` | 200 |

| Código | Quando |
| --- | --- |
| 401 | Sem JWT, JWT inválido ou conta desativada |
| 403 | Conta pendente; no resumo, perfil que não é mentor nem participante |
| 404 | Equipe inexistente ou fora da conversa (mesma resposta) |
| 409 | Equipe inelegível (sem homologação ou proposta aprovada), edição `FINALIZADO` ou `CANCELADO`, equipe sem mentor vigente, `Idempotency-Key` com outro conteúdo |
| 422 | Conteúdo vazio ou acima de 2.000 caracteres, `antes_de` e `depois_de` juntos, `ate_seq` maior que a última mensagem |
| 429 | Limite de envio atingido, com `Retry-After` em segundos |

Com a edição encerrada, a equipe inelegível ou sem mentor vigente, só o **envio** é recusado (409):
leitura, não lidas, resumo e marcar como lido continuam funcionando.

## Enviar

```json
{ "conteudo": "Bom dia! Podemos revisar o fluxo de cadastro?" }
```

- `conteudo`: de 1 a 2.000 caracteres, sem espaços nas pontas. Só texto, sem anexos.
- O autor vem sempre do JWT. Campos desconhecidos dão 422.
- A mensagem é imutável: não há edição nem exclusão.
- Resposta: `seq`, `autor_nome`, `minha`, `conteudo`, `criado_em`. Nunca há id do autor nem vínculo.

### Idempotency-Key

Cabeçalho opcional. Repetir o envio com a mesma chave e o mesmo conteúdo devolve a mensagem
original com 200, sem criar outra. A mesma chave com outro conteúdo (ou em outra equipe) dá 409. A
chave é tratada **antes** do limite de envio e das regras de estado: um retry idempotente nunca
recebe 429 nem 409 por edição encerrada. Gere um UUID por mensagem digitada e reutilize-o nos
retries.

### Limite de envio (429)

No máximo **30 mensagens por 60 segundos**, por autor e equipe. Ao passar disso a API responde 429
com `Retry-After` (segundos até abrir uma vaga) e não grava a mensagem. Os valores ficam em
`CHAT_MENTORIA_LIMITE_MENSAGENS` e `CHAT_MENTORIA_JANELA_SEGUNDOS` (`.env.example`).

## Ler: cursor, ordem e polling

O cursor é o `seq` da mensagem: único, crescente dentro da equipe e na ordem em que as mensagens
foram confirmadas. O envio toma um lock por equipe, então uma mensagem com `seq` maior nunca fica
visível antes de uma de `seq` menor: o polling não perde mensagem.

`GET /mensagens` devolve **sempre em ordem cronológica crescente** dentro da página:

| Chamada | Resultado |
| --- | --- |
| sem cursor | as `limite` mensagens mais recentes |
| `antes_de={seq}` | as `limite` anteriores a essa `seq` (rolagem para o histórico antigo) |
| `depois_de={seq}` | as `limite` seguintes (polling) |

`limite` vai de 1 a 100 (padrão 50). `antes_de` e `depois_de` juntos dão 422. A lista vazia com
`depois_de` quer dizer "nada novo".

Receita para o frontend:

1. Abra a conversa com `GET /mensagens` e guarde a maior `seq` recebida.
2. A cada 5–10 s, chame `GET /mensagens?depois_de={maior seq}`; acrescente o que vier.
3. Para o contador fora da conversa, use `GET /nao-lidas` (leve) ou o resumo.
4. Ao rolar para o topo, chame `GET /mensagens?antes_de={menor seq}`.
5. Ao exibir mensagens, chame `POST /leitura` com `ate_seq` da última exibida.

WebSocket fica como evolução e não muda o contrato do cursor.

## Não lidas

Cada usuário tem um ponteiro por equipe (`ultima_seq_lida`) que só avança. Não lidas são as
mensagens com `seq` maior que o ponteiro e autor diferente do usuário.

- `POST /leitura` com `{ "ate_seq": n }` (opcional; sem ele, até a última). Um `ate_seq` menor que o
  ponteiro não o move. Maior que a última `seq` da equipe dá 422.
- Ao zerar as não lidas, o aviso do chat na central de notificações também vira lido. Numa leitura
  parcial o aviso continua pendente.
- `GET /me/mentoria/chat/resumo`: uma linha por equipe do usuário (mentor vigente ou integrante),
  com `nao_lidas` e `ultima_mensagem_em`, mais `total_nao_lidas`. É uma única consulta agrupada.

## Notificação in-app

Tipo `CHAT`, sem e-mail e sem o texto da mensagem, produzida por `_notificar_mensagem`
(`app/services/chat_mentoria.py`). A tabela completa de eventos de mentoria está em
[Central de notificações](central-de-notificacoes.md#eventos-de-mentoria).

- Destinatários: mentor vigente e integrantes, menos o autor.
- Chave `chat_mentoria:{equipe_id}:{ultima_seq_lida do destinatário}`. Enquanto o destinatário não
  lê, as novas mensagens caem na mesma chave: **um aviso por conversa**. Ao ler, o ponteiro avança e
  a próxima mensagem cria um aviso novo.
- **Reabertura (BE-S6-06).** Se o destinatário marcou o aviso como lido na central **sem abrir o
  chat**, a mensagem seguinte o reabre: um único `INSERT ... ON CONFLICT (usuario_id,
  chave_idempotencia) DO UPDATE SET lida_em = NULL, criado_em = now() WHERE lida_em IS NOT NULL`,
  sem SELECT antes. Se o aviso já está não lido, nada muda e o contador da central não sobe.
  **O `criado_em` do aviso do chat pode ser renovado**, então ele sobe na lista da central.
  O contador de não lidas do próprio chat (ponteiro) é independente do aviso.
- Quando o mentor é substituído ou a atribuição é encerrada, os avisos de chat daquela equipe do
  mentor antigo viram lidos (ele não acessa mais a conversa).
- `referencia_tipo = CHAT_MENTORIA`, `referencia_id = equipe_id`, `dados = { "equipe_id": ... }`.
- A gravação roda num savepoint: se falhar, a mensagem é gravada mesmo assim.

## Banco de dados

[Migration V202611261200](../migrations/V202611261200__chat_mentoria.sql).

- `mensagens_chat_mentoria`: só inserção (trigger bloqueia `UPDATE` e `DELETE`). `seq` é
  `GENERATED ALWAYS AS IDENTITY` e único. FK composta `(equipe_id, hackathon_id)` para `equipes`.
  `atribuicao_id` só é preenchido quando o autor é o mentor e não é exposto. `CHECK` de 1 a 2.000
  caracteres. `UNIQUE (autor_id, chave_idempotencia)`. Índices `(equipe_id, seq DESC)` e
  `(autor_id, criado_em)` (limite de envio).
- `leituras_chat_mentoria`: `(equipe_id, usuario_id)` com `ultima_seq_lida`. É a única tabela mutável.
- O envio toma `pg_advisory_xact_lock` por equipe: dentro da equipe a ordem de `seq` é a ordem de
  commit, e o limite de envio é contado dentro desse lock, sem cache nem Redis.
- As chaves estrangeiras não têm `ON DELETE CASCADE`. Os testes limpam as duas tabelas com
  `session_replication_role = replica` numa sessão própria.

## Decisões provisórias (pendentes do grupo)

- **Q30, retenção e moderação.** Guarda-se tudo: nada é apagado e não há moderação. Quem poderia
  ler o chat em caso de denúncia está **em aberto**.
- **Gestor não lê o chat.** A conversa é privada. Se o grupo decidir o contrário, é preciso
  definir o escopo e registrar o acesso.
- **Tamanho e ritmo.** 2.000 caracteres e 30 mensagens por minuto são valores provisórios.
- **Só texto.** Sem anexos, imagens ou links com pré-visualização.

## Limitações conhecidas

1. O mentor novo vê o histórico de integrantes e do mentor anterior como **não lido**, porque o
   ponteiro dele começa em zero.
2. Apagar um usuário ou uma equipe com mensagens falha (chaves sem cascata), como nas outras
   tabelas só de inserção.
3. O polling é por consulta; não há push. O processo é único, sem Redis nem WebSocket.

## Testes

[`tests/test_chat_mentoria.py`](../tests/test_chat_mentoria.py): privacidade (duas organizações,
outro mentor, outro integrante, avaliador, gestor), equipe inelegível, mentor substituído, cursor e
ordem, envios simultâneos com polling sem perda nem repetição, leitura e não lidas, edição
encerrada, limite de envio, tamanho, idempotência, trigger, notificação, resumo sem N+1 e Swagger. A reabertura do aviso (incluindo concorrência e contador) e os
demais avisos da mentoria estão em `tests/test_notificacoes_mentoria.py` e `tests/test_chat_mentoria.py`.
