[← Voltar ao README](../README.md)

# Comunicados do Organizador (BE-S7-07)

RF62, RF60, RNF15, RNF16, RNF17. O Organizador cria comunicados gerais ou segmentados, agenda ou publica, e consulta o histórico. O envio é **in-app**: o comunicado aparece na [central de notificações](central-de-notificacoes.md) de cada destinatário com o tipo `COMUNICADO`. **Não há e-mail** (veja [E-mail](#e-mail-e-chat)).

O **chat nunca é canal de broadcast**: comunicados institucionais vivem aqui, e o chat da mentoria continua só entre equipe e mentor. Os lembretes automáticos de prazo são da [BE-S7-06](lembretes-de-prazo.md) e não passam por aqui.

## Rotas

Todas em `/admin/hackathons/{hackathon_id}/comunicados`, restritas ao Organizador da edição (e DEV).

| Método e caminho | O que faz | Erros além dos comuns |
| --- | --- | --- |
| `POST /` | Cria rascunho (201) | 404 tema/equipe fora da edição; 409 edição encerrada ou correção inválida; 422 conteúdo, segmento ou trilha inválidos |
| `GET /` | Histórico, mais recentes primeiro. Filtro `estado`; `limite` (1 a 100, padrão 50), `deslocamento`; total em `X-Total-Count` | |
| `GET /{id}` | Detalhe com `total_destinatarios` e `entregues`; **sem** lista | 404 |
| `PATCH /{id}` | Edita rascunho | 409 se não for `RASCUNHO` |
| `POST /{id}/agendar` | `{"agendado_para": "<data com fuso>"}`. `RASCUNHO` ou `AGENDADO` ainda não iniciado → `AGENDADO` | 409 estado ou edição encerrada; 422 data passada ou sem fuso |
| `POST /{id}/publicar` | Publica agora. Idempotente | 409 cancelado, edição encerrada ou publicação em andamento por outra execução; 422 segmento vazio ou acima do limite |
| `POST /{id}/cancelar` | Cancela `RASCUNHO` ou `AGENDADO` que ainda não começou a publicar | 409 |
| `GET /{id}/destinatarios` | Lista administrativa **auditada** (`limite` 1 a 100, padrão 50, `deslocamento` ≥ 0, `X-Total-Count`). Só `usuario_id` e `nome` | 404 |

Erros comuns: 401 sem token ou token inválido; 403 perfil sem permissão (participante, mentor e comitês), conta pendente ou **edição de outra organização** (o mesmo comportamento de `gestor_do_hackathon` nas demais rotas por edição); 404 edição ou comunicado inexistente, ou de outra edição.

Corpo de criação:

```json
{
  "titulo": "Prorrogação das propostas",
  "corpo": "O prazo foi estendido até sexta.",
  "segmento": {"papeis": ["PARTICIPANTE"], "etapa": ["HOMOLOGADA"]},
  "canais": ["PLATAFORMA"],
  "corrige_comunicado_id": null
}
```

Título de 1 a 150 e corpo de 1 a 5000 caracteres. **O corpo é texto simples**: HTML (qualquer `<tag`, `</tag`, `<!--`) é recusado com 422, mas `a < b` é aceito. **O frontend deve escapar o texto ao exibir** e tratar as quebras de linha. O título não aceita quebra de linha.

## Estados

```
RASCUNHO ──agendar──► AGENDADO ──(hora chegou)──► PUBLICADO
    │  └──────────publicar─────────────────────────────▲
    └──cancelar──► CANCELADO ◄──cancelar (antes de começar)──┘
```

- `PUBLICADO` e `CANCELADO` são finais. O **banco recusa** alterar ou apagar um comunicado publicado ou cancelado (`tg_comunicado_protegido`), e nenhum comunicado é apagado. A correção é um **novo comunicado** com `corrige_comunicado_id`, que só pode apontar para um comunicado `PUBLICADO` da mesma edição (409 caso contrário).
- Publicar com algum aviso falhando deixa o comunicado `AGENDADO` (com `agendado_para` = agora). O agendador completa só quem falta. Como o conjunto de destinatários já está fixado, esse comunicado não pode mais ser cancelado nem reagendado (409).
- Edição `FINALIZADO` ou `CANCELADO`: criar, agendar e publicar respondem 409. Um comunicado `AGENDADO` numa edição que se encerrou **vira `CANCELADO`** pelo agendador (`cancelado_por` nulo) e não é publicado. Exceção: se a publicação já tinha começado (conjunto fixado), ela é concluída.
- Editar o rascunho não gera evento de auditoria; a criação, o agendamento, a publicação e o cancelamento geram.

## Segmentos

`segmento` é um objeto estruturado. Campos combinam com **E**; os valores dentro de um campo, com **OU**. `{}` é a edição inteira.

| Campo | Valores | Como é resolvido |
| --- | --- | --- |
| `papeis` | `PARTICIPANTE`, `MENTOR`, `COMITE_TECNICO`, `COMITE_CIENTIFICO` | Papel do usuário **e** vínculo com a edição (abaixo). Organizador e DEV nunca são destinatários |
| `situacao_equipe` | `EM_FORMACAO`, `AGUARDANDO_HOMOLOGACAO`, `HOMOLOGADA`, `NAO_HOMOLOGADA` | `equipes.situacao` |
| `etapa` | `INSCRICAO_CONCLUIDA`, `HOMOLOGADA`, `PROPOSTA_ENVIADA`, `PROPOSTA_APROVADA`, `FINALISTA` | **Fase = funil derivado dos dados**, não o cronograma. Veja abaixo |
| `tema_ids` | ids de temas da edição | Equipes com proposta nesse tema (`submissoes.tema_id`). Tema de outra edição: 404 |
| `trilha_codigos` | códigos de trilha do resultado final da edição | `resultados_projeto_final.trilha_codigo`. Código inexistente na edição: 422 |
| `equipe_ids` | ids de equipes da edição | Integrantes. Equipe de outra edição: 404 |

Os filtros de equipe (`situacao_equipe`, `etapa`, `tema_ids`, `trilha_codigos`, `equipe_ids`) valem **só para `PARTICIPANTE`**. Sem `papeis`, assumem `PARTICIPANTE`; combinados com outro perfil, 422.

**Vínculo com a edição**: participante = integrante de equipe da edição; mentor = atribuição vigente (não encerrada) na edição; comitês = designação de avaliação (científica ou de projeto final vigente) na edição. Mentor ou avaliador **sem vínculo não recebe**, mesmo da mesma organização. Só recebem usuários ativos e com conta `ATIVA`.

`etapa` (equipe):

| Valor | Critério |
| --- | --- |
| `INSCRICAO_CONCLUIDA` | `inscricao_concluida_em` preenchida |
| `HOMOLOGADA` | situação `HOMOLOGADA` |
| `PROPOSTA_ENVIADA` | proposta com status `ENVIADA` |
| `PROPOSTA_APROVADA` | aprovada no resultado das propostas |
| `FINALISTA` | selecionada como finalista |

O segmento é resolvido em **uma consulta** (`SELECT` único com `EXISTS`, sem N+1), limitada por `COMUNICADO_MAX_DESTINATARIOS` (5000 por padrão, configurável). Segmento vazio ou acima do limite: 422 na publicação, sem gravar nada (se acontecer com um agendado, o agendador o cancela e registra).

## Publicação, destinatários fixados e idempotência

1. Na **primeira tentativa** de publicar (manual ou do agendador), o segmento é resolvido uma vez e **todo o conjunto** é gravado em `comunicado_destinatarios` (tabela só de inserção), junto com `destinatarios_fixados_em` e `total_destinatarios`.
2. Os avisos saem **a partir dessa tabela**, com `notificar()` (tipo `COMUNICADO`, chave `comunicado:{id}` por usuário). Tenta-se o lote (500 por vez); se o lote falhar, cada usuário é isolado num savepoint.
3. O retry cria só os avisos que faltam (`NOT EXISTS` sobre a chave). **Quem entra no segmento depois da fixação nunca recebe**, nem em retry.
4. Quando todos têm o aviso, vira `PUBLICADO`, com `publicado_em` (e `publicado_por`, nulo se foi o agendador).

Publicar duas vezes, ou o agendador rodar duas vezes, não duplica: a chave e o `UNIQUE (usuario_id, chave_idempotencia)` garantem. A publicação concorrente é protegida por `pg_try_advisory_xact_lock(CHAVE_TRAVA_COMUNICADOS, hash(id))` mais `SELECT ... FOR UPDATE`: a segunda execução recebe 409 (manual) ou pula o comunicado (agendador) sem esperar.

O aviso na central traz `titulo`, `mensagem` (o corpo), `referencia = {tipo: "COMUNICADO", id}` e `dados = {comunicado_id, hackathon_id}`.

## Agendamento

Reaproveita o agendador da [BE-S7-06](lembretes-de-prazo.md): `executar_rodada(db, agora)` primeiro chama `publicar_agendados(db, agora)` e depois faz os lembretes. Cada comunicado tem transação e trava próprias, e uma falha nele nunca impede os lembretes. Publica quando `agendado_para <= agora` (nunca antes) com o "agora" injetável. Não há novo loop nem variável de intervalo: vale `LEMBRETES_INTERVALO_SEGUNDOS`, então o atraso máximo é um intervalo (60 s). Se `LEMBRETES_WORKER_ATIVO=false`, nada é publicado automaticamente.

## Privacidade

- Um destinatário nunca vê os outros: cada aviso é individual, sem cópia nem lista.
- O Organizador vê a contagem (`total_destinatarios`, `entregues`). A lista (`/destinatarios`) devolve só `usuario_id` e `nome` (**nunca e-mail**), é paginada e **cada consulta gera o evento `COMUNICADO_DESTINATARIOS_CONSULTADOS`**. Justificativa: o Organizador precisa responder "meu aviso chegou para fulano?", e a consulta fica rastreável.
- Log e auditoria levam só ids e contagens. A auditoria registra estado, datas, contagem, canais e os **nomes** dos filtros do segmento; nunca título, corpo, lista de destinatários nem e-mail.

## Auditoria

Fluxo `COMUNICACAO`, referência `COMUNICADO`: `COMUNICADO_CRIADO`, `COMUNICADO_AGENDADO`, `COMUNICADO_PUBLICADO`, `COMUNICADO_CANCELADO` e `COMUNICADO_DESTINATARIOS_CONSULTADOS` (veja [Auditoria](auditoria.md)). Autoria também fica no próprio registro: `criado_por`, `agendado_por`, `publicado_por`, `cancelado_por` e as datas. `ator_id` nulo na trilha, ou `publicado_por`/`cancelado_por` nulos, significam a plataforma (agendador).

## E-mail e chat

- `canais` aceita só `["PLATAFORMA"]`; `EMAIL` responde 422 e há um `CHECK` no banco. Não existe `TipoEmail` nem template de comunicado, e o serviço não usa a fila `emails_outbox`.
- O tipo `COMUNICADO` nunca gera e-mail, e o chat nunca é usado para comunicados nem gera e-mail (RN32).

## Configuração

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `COMUNICADO_MAX_DESTINATARIOS` | `5000` | Máximo de destinatários por comunicado |

## Decisões pendentes (grupo)

1. **E-mail de comunicado**: sim ou não? Quais eventos o autorizam, e o consentimento é opt-in por usuário ou obrigatório só para avisos de processo? Exigiria `TipoEmail`, template e uma tabela de preferências (a mesma pendência do lembrete de prazo). Até lá, só in-app.
2. **"Fase"** como funil derivado (`etapa`) atende, ou querem outra definição?
3. **Comitê e mentor**: só por vínculo com a edição, ou também "toda a equipe interna da organização"?
4. **Lista administrativa de destinatários**: mantida e auditada; confirmar.
5. **Limite de 5000** por comunicado serve?
6. **Trilha só existe depois do resultado final**; antes disso `trilha_codigos` é sempre recusado.

## Testes

`tests/test_comunicados.py`: acesso (401, 403 por perfil, 403 de outra organização, 404 de outra edição), validação de conteúdo e canal, segmentos (papel, situação, etapa, tema, equipe, inativos, mentor encerrado), quem é de outra edição ou entra depois, aviso na central, idempotência e concorrência, limite e segmento vazio, agendamento com "agora" controlável (nunca antes da hora), cancelamento, falha parcial e retry sem quem entrou depois, edição encerrada, correção inválida, imutabilidade no banco, privacidade, auditoria sem título e corpo, e ausência de e-mail e de aviso de chat.

---

[← Voltar ao README](../README.md)
