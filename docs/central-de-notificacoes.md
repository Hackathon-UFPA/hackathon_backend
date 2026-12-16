[← Voltar ao README](../README.md)

# Central de notificações in-app — BE-S5-04

RF19, RF22, RF28, RF33, RF38, RF53, RF60, RF61. Generaliza o aviso do resultado ([RF33](notificacoes-e-somente-leitura.md)) em uma central de eventos dentro da plataforma. O e-mail continua na fila de [E-mails](emails.md), sem mudança: a central é só o canal in-app.

| Rota | Quem acessa | O que faz |
|------|-------------|-----------|
| `GET /me/notificacoes` | Usuário autenticado e ativo | Lista as próprias notificações (`lida`, `tipo`, `limite`, `deslocamento`) |
| `GET /me/notificacoes/nao-lidas/contagem` | idem | `{"nao_lidas": N}` |
| `POST /me/notificacoes/{notificacao_id}/lida` | idem | Marca uma como lida (idempotente) |
| `POST /me/notificacoes/lidas` | idem | Marca todas como lidas e devolve `{"marcadas": N}` |

Erros: 401 sem token ou token inválido; 403 conta pendente; 404 notificação inexistente **ou de outra pessoa** (nunca 403, para não revelar que existe); 422 parâmetro inválido.

## Privacidade

Toda consulta e atualização filtra por `usuario_id` do token. Não há rota de listagem administrativa, e o DEV também só vê as próprias. Marcar a notificação de outro usuário responde 404 com a mesma mensagem de uma inexistente, e não altera nada.

## Tipos

Enum `tipo_notificacao` (Postgres, como `tipo_email`). Adicionar um tipo é uma migration com `ALTER TYPE ... ADD VALUE`.

| Tipo | Quando | Quem recebe | Chave de idempotência |
|------|--------|-------------|-----------------------|
| `CONVITE` | Convite criado (RF19) | Convidado, **só se já tem conta** | `convite:{convite_id}` (reenvio: `convite:{convite_id}:envio:{n}`) |
| `ACEITE` | Convite aceito ou recusado; `dados.resposta` = `ACEITO` ou `RECUSADO` | Líder que convidou | `convite-resposta:{convite_id}:{status}` |
| `INSCRICAO` | Inscrição concluída (`dados.evento = CONCLUIDA`) e equipe homologada (`HOMOLOGADA`) (RF22, RF23) | Todos os integrantes | `inscricao:{protocolo_id}` e `equipe_homologada:{equipe_id}:{homologada_em}` |
| `INSCRICAO` | Comprovante conferido (`dados.evento = COMPROVANTE_APROVADO` ou `COMPROVANTE_RECUSADO`), sem o motivo (RF21) | Quem enviou o comprovante | `comprovante:{comprovante_id}:{status}` |
| `PROPOSTA` | Proposta enviada (RF28) | Líder | `protocolo_proposta:{protocolo_id}` |
| `RESULTADO` | Resultado homologado (RF33) | Todos os integrantes de cada equipe com proposta | `resultado:{homologacao_id}:{equipe_id}` |
| `MENTOR` | Eventos de mentoria (RF38, RF39, RF40, RF53, RF65): ver [Eventos de mentoria](#eventos-de-mentoria) | Varia por evento | Varia por evento |
| `CHAT` | Nova mensagem no [chat da mentoria](chat-mentoria.md), sem e-mail e sem o texto | Mentor vigente e integrantes, menos o autor | `chat_mentoria:{equipe_id}:{ultima_seq_lida}` (reabre se já lido) |
| `PRAZO` | Lembrete de prazo para quem tem pendência ([BE-S7-06](lembretes-de-prazo.md)); `dados` só com ids e janela, **sem e-mail** | Integrantes (líder, na inscrição) | `prazo:{tipo_prazo}:{ref_id}:{prazo em epoch}:{janela}` |
| `COMUNICADO` | Comunicado do Organizador ([BE-S7-07](comunicados.md)); `titulo` e `mensagem` são o título e o corpo (texto simples: **o frontend deve escapar**), `dados` traz só `comunicado_id` e `hackathon_id`, `referencia` = `COMUNICADO`. **Nunca gera e-mail** | Os destinatários fixados na publicação (só quem tem vínculo com a edição), sem ver uns aos outros | `comunicado:{comunicado_id}` |
| `RESULTADO_FINAL` | Resultado final homologado ([BE-S6-12](resultado-final.md)); `dados` traz situação e trilha, sem nota nem parecer | Todos os integrantes de cada equipe com projeto no resultado final | `resultado_final:{homologacao_id}:{equipe_id}` |

Convidado sem conta recebe só o e-mail. A notificação não é retroativa se a conta for criada depois.

## Formato da resposta e compatibilidade com o RF33

`GET /me/notificacoes` devolve uma **lista pura** (o mesmo formato de antes). O consumidor distingue os itens pelo campo `tipo` (união discriminada no OpenAPI).

Campos comuns: `id`, `notificacao_id`, `tipo`, `titulo`, `mensagem`, `dados` (objeto opcional, varia por tipo), `referencia` (`{tipo, id}` do objeto de origem, opcional), `criado_em`, `lida_em` (nulo se não lida).

O item `RESULTADO` mantém **todos** os campos do RF33 com o mesmo nome e significado: `id` (o da linha de `notificacoes_resultado`, preservado), `hackathon_id`, `equipe_id`, `submissao_id`, `aprovada`, `mensagem`, `canal`, `status_envio`, `enviado_em`, `erro`, `criado_em` e `pareceres`.

**Única mudança de contrato, aditiva:** todo item ganha `notificacao_id` (o id na central, usado nas rotas de leitura) e os itens de resultado ganham também `tipo`, `titulo`, `dados`, `referencia` e `lida_em`. Nos itens de resultado, `id` e `notificacao_id` são diferentes; nos demais, são iguais. Usar o `id` do RF33 na rota de leitura dá 404.

Clientes antigos que ignoram campos desconhecidos continuam funcionando. Eles passam a receber, na mesma lista, itens de outros tipos, sem `aprovada`, `canal` e `pareceres`.

## Paginação

`limite` (1 a 100, padrão 100) e `deslocamento` (padrão 0), no padrão do repo. Ordem: mais recentes primeiro, com `id` como desempate. O total que o filtro alcança vem no cabeçalho `X-Total-Count`. Para o navegador ler esse cabeçalho, ele é exposto no CORS (`expose_headers`), junto com `Retry-After`.

Quem tinha mais de 100 notificações passa a receber só as 100 mais recentes até paginar.

## Leitura

`lida_em` é preenchido uma vez. Marcar de novo uma já lida devolve a notificação com o `lida_em` original, e marcar todas repetidas devolve `marcadas = 0`. A atualização é um `UPDATE` atômico, então chamadas simultâneas não se atrapalham.

## Serviço único `notificar`

```python
from app.services.notificacao import notificar

await notificar(
    db,
    [usuario_id, ...],
    TipoNotificacao.CHAT,
    "Nova mensagem",
    "Maria escreveu na conversa",
    chave=f"chat:{mensagem_id}",
    referencia_tipo="CONVERSA",
    referencia_id=conversa_id,
    dados={"conversa_id": conversa_id},
)
```

- Chamado **dentro da transação do fato gerador**, sem commit.
- **Idempotente por `(usuario_id, chave)`**: `INSERT ... ON CONFLICT DO NOTHING` no banco, igual a `emails_outbox`. Repetir o fato, inclusive com transações simultâneas, não cria duplicata. Devolve quantos avisos novos criou.
- **Não derruba a ação principal:** a gravação roda num savepoint. Se falhar, o erro vai para o log, nada é gravado, a transação de quem chamou segue válida e o retorno é `None`. Antes do savepoint o serviço faz `flush`, para que um erro das escritas do próprio fato (por exemplo, violação de unicidade) chegue a quem chamou e não seja engolido.
- **Exceção, o resultado (RF33) e o resultado final (BE-S6-12):** são atômicos com a homologação. A linha da central é criada na mesma transação, sem savepoint, e se falhar a homologação inteira é desfeita. Os tipos `RESULTADO` e `RESULTADO_FINAL` não são aceitos por `notificar`.
- **CHAT nunca gera e-mail:** `notificar` só grava na central e não usa o módulo de e-mail. Nenhum fluxo de e-mail existe para esse tipo (decisão de 05/11, RN32). Os produtores de chat (BE-S6-05) e de prazo ([BE-S7-06](lembretes-de-prazo.md), `lembretes_prazo.py`, que chama `notificar` por equipe) existem; comunicados segmentados são da BE-S7-07. Com `reabrir=True`, repetir a chave de um aviso já lido o reabre (usado só pelo chat).

Os produtores atuais ficam em `app/services/notificacao_eventos.py`, ao lado de `email_eventos.py`, e usam as mesmas chaves.

## Modelo de dados

Tabela `notificacoes` (migration `V202611161200__central_notificacoes.sql`): `usuario_id`, `tipo`, `titulo`, `mensagem`, `dados` (jsonb), `referencia_tipo` e `referencia_id`, `chave_idempotencia`, `notificacao_resultado_id`, `criado_em`, `lida_em`. `UNIQUE (usuario_id, chave_idempotencia)`; índices por `(usuario_id, criado_em DESC, id)` e parcial das não lidas. A constraint `ck_notificacoes_resultado` garante que só o tipo `RESULTADO` aponta para `notificacoes_resultado`.

`notificacoes_resultado` **não mudou**: segue como fonte de `status_envio`, `erro` e `pareceres` do RF33. A linha `RESULTADO` da central aponta para ela e a resposta junta as duas.

**Migração dos dados existentes.** Cada linha de `notificacoes_resultado` do canal `PLATAFORMA` e cada evento de mentoria ainda não publicado entram na central já **lidos** (`lida_em = criado_em`), para não inflar o contador de não lidas. Os eventos migrados passam a ter `publicado_na_plataforma_em` preenchido.

## Eventos de mentoria

Todos in-app. **O único com e-mail é a atribuição de mentor** (RF60, fila de e-mails); chat e os demais avisos nunca enfileiram e-mail. Nenhum aviso leva o texto de mensagem, feedback ou entrega em `dados`. Destinatários são sempre integrantes confirmados (tabela de integrantes, nunca convites pendentes) e o mentor vigente.

| Evento | Quem recebe | Tipo | Chave | E-mail |
|--------|-------------|------|-------|--------|
| Mensagem no chat (RF43) | Mentor vigente e integrantes, menos o autor | `CHAT` | `chat_mentoria:{equipe_id}:{ultima_seq_lida}` | Não |
| Feedback do mentor (RF40) | Integrantes da equipe | `MENTOR` | `feedback_mentoria:{feedback_id}` | Não |
| Entrega parcial registrada (RF39) | Mentor vigente da equipe | `MENTOR` | `entrega_mentoria:{entrega_id}` | Não |
| Submissão final registrada | Mentor vigente da equipe | `MENTOR` | `submissao_final_mentoria:{equipe_id}` | Não |
| Prazo de marco alterado, adiado ou antecipado (RF65) | Integrantes das equipes elegíveis que **ainda não entregaram** o marco e mentores vigentes de **todas** as elegíveis | `MENTOR` | `marco_prazo:{marco_id}:{atualizado_em ISO}` | Não |
| Mentor atribuído, substituído ou encerrado (RF38, RF53) | Integrantes, mentor e mentor anterior | `MENTOR` | `mentoria:{atribuicao_id}:{tipo}` | **Sim** (RF60) |

Sem aviso, de propósito: marco criado e marco excluído (calendário em lote, sem impacto para a equipe), entrega de colega para o resto da equipe e comunicados de organização (BE-S7-07); lembretes de prazo têm o tipo `PRAZO` ([BE-S7-06](lembretes-de-prazo.md)). O chat não é canal de broadcast.

- **Elegíveis** são as equipes homologadas com proposta aprovada, da edição do marco. Outra equipe, outra edição ou organização, equipe reprovada e mentor anterior não recebem.
- **Prazo.** A chave usa `atualizado_em` do marco, que muda a cada edição: A→B→A gera três avisos. Só mudança de `data_limite` avisa (editar o título não).
- **Chat reaberto.** O aviso do chat é o único que reabre: repetir a chave de um aviso lido o devolve a não lido (ver [Chat](chat-mentoria.md#notificação-in-app)). Isso é pedido a `notificar(..., reabrir=True)` e vale só para ele.
- **Mentor que sai.** Na substituição ou no encerramento, os avisos de chat, entrega parcial e submissão final da equipe viram lidos para o mentor antigo. O aviso da própria mudança continua não lido.
- **Contagem de não lidas.** Cada aviso novo soma 1 por destinatário. Ler o chat até o fim marca o aviso do chat como lido; ler o aviso na central não mexe no ponteiro do chat.
- **Falha.** Todos passam por `notificar` num savepoint (best-effort): se falhar, a operação principal segue.

## Atribuição de mentor (registro durável)

`eventos_notificacao_mentoria` continua como registro durável de cada evento. Agora `notificacao_mentoria.registrar` também chama `notificar` (tipo `MENTOR`) e preenche `publicado_na_plataforma_em`. Se a gravação na central falhar, o evento fica com `publicado_na_plataforma_em` nulo (pendente) e a atribuição segue válida. `eventos_pendentes_plataforma()` lista esses pendentes para reprocessamento.

## Testes

`tests/test_notificacoes.py`: idempotência e concorrência (transações simultâneas), falha isolada do aviso, CHAT sem e-mail, privacidade entre usuários (inclui DEV), lidas e não lidas, contagem, paginação e `X-Total-Count`, exposição no CORS, compatibilidade do RF33, integração com cada fluxo e o backfill da migration. Eventos de mentoria: `tests/test_notificacoes_mentoria.py`; reabertura do chat: `tests/test_chat_mentoria.py`.

---

[← Voltar ao README](../README.md)
