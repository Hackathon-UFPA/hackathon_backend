[← Voltar ao README](../README.md)

# Banco de dados

BE-S6-12: `V202612031300__homologacao_resultado_final.sql` adiciona `RESULTADO_FINAL` a `tipo_notificacao`, o tipo `situacao_resultado_final` e as tabelas `homologacoes_resultado_final` (única por hackathon, com autor, data, pesos, `divulgar_posicoes` e totais) e `resultados_projeto_final` (retrato por projeto, com trilha, posição, notas e pareceres anônimos em jsonb). Triggers impedem `UPDATE` nas duas. Detalhes em [Resultado final](resultado-final.md).

BE-S6-11 usa `V202611271000__pesos_nota_final.sql` para adicionar os pesos (`numeric(5,2)`, sem padrão) e `nota_final_visivel_equipes` (padrão `false`). `V202612011000__integridade_pesos_nota_final.sql` exige que os pesos sejam ambos nulos ou ambos preenchidos, entre 0 e 100 e com soma 100. A visibilidade exige os dois pesos, e o serviço trava alterações após o início da avaliação. Detalhes em [Nota final](nota-final.md).

BE-S6-05: `V202611261200__chat_mentoria.sql` adiciona `mensagens_chat_mentoria` (só inserção, com `seq` como cursor e lock por equipe no envio) e `leituras_chat_mentoria` (ponteiro de leitura por usuário e equipe). Detalhes em [Chat da mentoria](chat-mentoria.md).

BE-S6-03: `V202611261100__feedbacks_mentoria.sql` adiciona `feedbacks_mentoria` (só inserção: trigger bloqueia `UPDATE` e `DELETE`, correção por `corrige_id`, idempotência por autor e chaves compostas para equipe, marco, entrega e correção). Detalhes em [Feedbacks do mentor](feedbacks-mentoria.md).

BE-S5-02: `V202611161500__cadastro_por_convite_idempotencia.sql` adiciona `convites.token_hash` (SHA-256 do token do link de cadastro próprio), `token_expira_em` e `token_utilizado_em`, e `equipes.criada_por`, `chave_idempotencia` e `hash_requisicao` (único por `criada_por` e chave, para o `POST /equipes` idempotente). Detalhes em [Cadastro da equipe e dos integrantes](cadastro-equipe-integrantes.md).

BE-S5-03: `V202611161400__autodeclaracao_comprovantes.sql` adiciona `autodeclaracoes_vinculo` (declaração da própria pessoa por edição, só inserção: trigger barra `UPDATE`), `comprovantes_vinculo.tipo_vinculo` (legado = `ESTUDANTE`) e `autodeclaracao_id`, move o limite de comprovante em aberto ou aprovado para `(usuario, hackathon, tipo_vinculo)` e adiciona a política `hackathon.exige_autodeclaracao`, `exige_comprovante_estudante` e `exige_comprovante_profissional`. Detalhes em [Autodeclaração e comprovantes](autodeclaracao-e-comprovantes.md).

BE-S5-01: `V202611161300__equipes_por_categoria.sql` adiciona os tipos `categoria_equipe` e `tipo_integrante`, `equipes.categoria`, `convites.tipo_integrante`, `membros_equipe.tipo_integrante` e a política de elegibilidade por edição (`hackathon.aceita_equipe_estudantes`, `aceita_equipe_profissionais` e `aceita_equipe_mista`, ao menos uma verdadeira: `ck_hackathon_categorias`). Equipes, convites e vínculos que já existiam entram como `ESTUDANTES`/`ESTUDANTE` (eram todos acadêmicos) e as três categorias nascem liberadas. Detalhes em [Equipes e membros](equipes-e-membros.md#categorias-e-composição-informada-pelo-líder-be-s5-01).

BE-S5-04: `V202611161200__central_notificacoes.sql` adiciona o tipo `tipo_notificacao` e a tabela `notificacoes` (central in-app, com `lida_em`, chave de idempotência por usuário e jsonb opcional) e migra como lidos o histórico de `notificacoes_resultado` (canal `PLATAFORMA`) e os eventos de mentoria pendentes. Detalhes em [Central de notificações](central-de-notificacoes.md).

BE-S5-12: `V202611161100__conteudo_institucional.sql` adiciona `hackathon.descricao`, `termos.rascunho` (rascunho nunca é vigente: `ck_termos_rascunho_nao_vigente`) e as tabelas `apoiadores`, `faq_itens`, `fases_cronograma`, `sessoes_treinamento` e `materiais_treinamento`. Todo conteúdo nasce não publicado; arquivos nunca são guardados, só links (RNF20). Detalhes em [Conteúdo institucional](conteudo-institucional.md).

BE-S5-07: `V202611161000__perfil_recuperacao_senha.sql` adiciona `usuarios.email_confirmado_em` (informativo; contas com mentor ativado já nascem confirmadas), `usuarios.versao_sessao` (entra no token de acesso; aumentar encerra as sessões), o tipo `finalidade_token` e a tabela `tokens_usuario`, com o SHA-256 do token de uso único, a finalidade (`REDEFINICAO_SENHA` ou `CONFIRMACAO_EMAIL`), o e-mail a confirmar, a validade e o uso. O valor puro do token nunca é gravado. Detalhes em [Autenticação e permissões](autenticacao.md).

BE-S5-11: `V202611121300__atribuicao_mentores.sql` adiciona `atribuicoes_mentor` (histórico e unicidade parcial por equipe), `eventos_notificacao_mentoria` (integração da central), marco auditado de treinamento em `hackathon` e o tipo de e-mail `ATRIBUICAO_MENTOR`. Detalhes em [Atribuição de mentores](atribuicao-mentores.md).

BE-S5-10: `V202611121100__ativacao_mentores.sql` adiciona `usuarios.mentor_perfil_concluido_em`, `usuarios.mentor_ativado_em` e `convites_mentor` (hash de token, validade e consumo). Reutiliza os campos de perfil de mentor e as tabelas de termos existentes. A pendência de ativação é independente da comprovação acadêmica. Detalhes em [Mentores](mentores.md).

## Modelo de dados

```mermaid
erDiagram
    hackathon ||--o{ equipes : possui
    hackathon ||--o{ submissoes : recebe
    equipes ||--o{ membros_equipe : tem
    usuarios ||--o{ membros_equipe : participa
    equipes ||--o{ artefatos : produz
    equipes ||--o{ submissoes : envia
    submissoes ||--o{ avaliacoes : recebe
    submissoes ||--o{ versoes_proposta : historico
    protocolos ||--|| versoes_proposta : identifica
    usuarios ||--o{ avaliacoes : avalia
    submissoes ||--o{ designacoes_avaliacao : designada
    usuarios ||--o{ designacoes_avaliacao : avalia_se_designado
    submissoes ||--o{ designacoes_projeto_final : projeto_final
    usuarios ||--o{ designacoes_projeto_final : avalia_projeto_final
    equipes ||--o{ conflitos_projeto_final : conflito
    submissoes ||--o{ avaliacoes_tecnicas : projeto_final_avaliado
    usuarios ||--o{ avaliacoes_tecnicas : avalia_tecnicamente
    avaliacoes_tecnicas ||--o{ notas_criterio_avaliacao_tecnica : tem
    hackathon ||--o{ temas : oferece
    temas ||--o{ submissoes : escolhido
    hackathon ||--o{ rubricas : avalia_com
    rubricas ||--o{ criterios_rubrica : tem
    rubricas ||--o{ avaliacoes : utilizada
    avaliacoes ||--o{ notas_criterio_avaliacao : registra
    criterios_rubrica ||--o{ notas_criterio_avaliacao : pontuado
    equipes ||--o{ convites : envia
    hackathon ||--o{ termos : publica
    hackathon ||--o{ apoiadores : apoiada_por
    hackathon ||--o{ faq_itens : responde
    hackathon ||--o{ fases_cronograma : programa
    hackathon ||--o{ sessoes_treinamento : treina_em
    sessoes_treinamento ||--o{ materiais_treinamento : tem
    termos ||--o{ aceites_termos : recebe
    usuarios ||--o{ aceites_termos : aceita
    usuarios ||--o{ comprovantes_vinculo : envia
    usuarios ||--o{ tokens_usuario : recebe_link
    equipes ||--o{ protocolos : recebe
    submissoes ||--o{ protocolos : gera
```

| Tabela                 | Descrição                                                                                     |
|------------------------|-----------------------------------------------------------------------------------------------|
| `usuarios`             | Pessoas do sistema; `email` único, `papel`, `ativo`, instituição, curso e período; dados do mentor (empresa, área, máx. de equipes); `senha_hash` (Argon2), `tentativas_login`, `bloqueado_ate`, `situacao_conta`, `email_confirmado_em` e `versao_sessao` |
| `tokens_usuario`       | Token de uso único de redefinição de senha e confirmação de e-mail (BE-S5-07): `finalidade`, `token_hash` (SHA-256, único), `email` (só na confirmação), `expira_em` e `utilizado_em` |
| `hackathon`            | Edição do evento: datas, `status`, tamanho da equipe (`min/max_integrantes`), categorias de equipe aceitas (`aceita_equipe_*`), prazos da Fase 1 e `avaliadores_por_proposta` e `avaliadores_por_projeto_final` (2 a 3, sem padrão) |
| `equipes`              | Equipes de um hackathon, com a `categoria` indicada pelo líder e a `situacao` (Em formação → Homologada) |
| `membros_equipe`       | Usuário ↔ equipe com a `funcao` e o `tipo_integrante` indicado pelo líder; uma equipe por pessoa em cada hackathon e um único `LIDER` |
| `autodeclaracoes_vinculo` | Declaração de vínculo da própria pessoa por edição (estudante ou profissional); só inserção, sem `UPDATE` (trigger) |
| `convites`             | Integrantes informados pelo líder (nome, e-mail e `tipo_integrante`) aguardando confirmação    |
| `termos`               | Regulamento e termo de consentimento, versionados; uma versão vigente por tipo; `rascunho` até publicar (BE-S5-12) |
| `apoiadores`           | Realizadores, apoiadores e patrocinadores da edição: `categoria`, `logo_url`, `site_url`, `ordem`, `publicado` (RF14) |
| `faq_itens`            | Perguntas frequentes ordenáveis (`ordem`), com `publicado` (RF12)                              |
| `fases_cronograma`     | Fases extras do cronograma (`inicio` e `fim`, `fim >= inicio`); as datas do edital vêm de `hackathon` (RF13) |
| `sessoes_treinamento`  | Sessões do treinamento: data e horário, local ou link (um dos dois é obrigatório), `publicado` (RF35) |
| `materiais_treinamento` | Links de materiais de uma sessão (`ON DELETE CASCADE`) (RF35, RNF20)                          |
| `aceites_termos`       | Aceite de um usuário a uma versão de termo, com data e hora                                    |
| `comprovantes_vinculo` | Comprovante de vínculo e a conferência do Comitê Científico; reenvio cria uma linha nova       |
| `temas`                | Temas do edital, com ODS relacionados e `ativo`                                               |
| `rubricas`             | Rubrica de avaliação da edição, uma por fase (`PROPOSTA` e `PROJETO_FINAL`, `uq_rubricas_hackathon_fase`); `publicada_em` preenchida a torna imutável |
| `versoes_proposta`     | Cada envio definitivo da proposta (BE-S5-09): número da versão, conteúdo enviado, quem e quando enviou e o protocolo próprio; imutável |
| `criterios_rubrica`    | Critérios da rubrica: nome, descrição, peso (%), escala mínima e máxima e ordem de exibição    |
| `submissoes`           | Proposta da equipe (uma por equipe): rascunho até ser enviada com tema, ODS e bases de dados    |
| `protocolos`           | Comprovante da conclusão da inscrição e do envio da proposta (`numero` gerado pelo banco)       |
| `artefatos`            | Entregáveis da equipe (`url` externa: GitHub, Cloudinary...)                                  |
| `avaliacoes`           | Avaliação única por proposta/avaliador, rubrica, estado, parecer, recomendação e nota ponderada final |
| `notas_criterio_avaliacao` | Nota Decimal por critério; `unique(avaliacao_id, criterio_id)` |
| `designacoes_avaliacao` | Proposta designada a um avaliador (RF29); `unique(submissao_id, avaliador_id)`. A nota continua em `avaliacoes` |
| `designacoes_projeto_final` | Projeto final (proposta aprovada) designado a um avaliador do Comitê Técnico (RF47, RF48). Nunca apagada: redistribuir preenche `removida_em`/`removida_por`; índice único parcial nas vigentes |
| `avaliacoes_tecnicas` | Avaliação do projeto final pelo Comitê Técnico (BE-S6-10): uma por projeto/avaliador, rubrica `PROJETO_FINAL` da mesma edição (trigger), parecer, `classificacao` e `nota_final`. Enviada é imutável (trigger) |
| `notas_criterio_avaliacao_tecnica` | Nota por critério da avaliação técnica; `unique(avaliacao_id, criterio_id)`; sem mudanças depois do envio (trigger) |
| `conflitos_projeto_final` | Conflito de interesse declarado avaliador × equipe (RN13); `unique(equipe_id, avaliador_id)`, `motivo` obrigatório |
| `homologacoes_resultado` | Homologação do resultado da avaliação (RF31): quem, quando e totais; uma por hackathon, sem `UPDATE` (trigger) |
| `resultados_proposta` | Retrato de cada proposta na homologação: equipe, tema, título, média, classificação, recomendações e `aprovada`; sem `UPDATE` (trigger) |
| `notificacoes_resultado` | Aviso do resultado a cada integrante (RF33): `canal`, `status_envio` (`PENDENTE`, `ENVIADO`, `FALHA` com `erro`), `aprovada` e `mensagem`; única por `(homologacao_id, usuario_id, canal)` |
| `notificacoes` | Central de notificações in-app (BE-S5-04): `tipo`, `titulo`, `mensagem`, `dados` (jsonb), `referencia_tipo`/`referencia_id`, `chave_idempotencia`, `lida_em`; `unique(usuario_id, chave_idempotencia)`; `notificacao_resultado_id` liga o tipo `RESULTADO` à linha do RF33 |
| `emails_outbox` | Fila de e-mails transacionais (RNF28), gravada na transação da ação de origem: `tipo`, destinatário, `assunto`, corpo (apagado depois do envio), `status`, `tentativas`, `proxima_tentativa_em`, `reservado_ate`, `ultimo_erro` e `chave_idempotencia` única |

As constraints do banco garantem as regras que dependem de uma única tabela (ex.: proposta enviada exige tema, comprovante recusado exige motivo). Regras que dependem de contagem, prazo ou perfil (3 a 5 integrantes, homologação automática, bloqueio após o prazo) ficam nos services.

Todos os IDs são **UUID** gerados pelo banco (`uuid_generate_v4()`).

## Enums

O líder técnico não é um papel: é `membros_equipe.funcao = LIDER`, porque vale por equipe.

Definidos como `ENUM` nativo no Postgres (migration) e espelhados em [`app/const/enums.py`](../app/const/enums.py). Valores sempre em **MAIÚSCULO**.

| Tipo                 | Valores                                                                                         |
|----------------------|-------------------------------------------------------------------------------------------------|
| `papel_usuario`      | `PARTICIPANTE`, `MENTOR`, `COMITE_TECNICO`, `COMITE_CIENTIFICO`, `ORGANIZADOR`, `DEV` (time de desenvolvimento: acesso a todas as rotas) |
| `status_hackathon`   | `RASCUNHO`, `INSCRICOES` (padrão), `INSCRICOES_ENCERRADAS`, `ATIVO`, `EM_AVALIACAO`, `FINALIZADO`, `CANCELADO` |
| `funcao_membro`      | `LIDER`, `DESENVOLVEDOR`, `DESIGNER`, `NEGOCIOS`, `OUTRO`                                       |
| `categoria_artefato` | `REPOSITORIO_CODIGO`, `DIAGRAMA`, `VIDEO`, `APRESENTACAO`, `DOCUMENTACAO`, `PROTOTIPO`, `OUTRO` |
| `situacao_equipe`    | `EM_FORMACAO` (padrão), `AGUARDANDO_HOMOLOGACAO`, `HOMOLOGADA`, `NAO_HOMOLOGADA`                 |
| `status_convite`     | `PENDENTE` (padrão), `ACEITO`, `RECUSADO`, `CANCELADO`                                          |
| `categoria_equipe`   | `ESTUDANTES` (padrão, legado), `PROFISSIONAIS`, `MISTA`                                          |
| `tipo_integrante`    | `ESTUDANTE` (padrão, legado), `PROFISSIONAL`                                                     |
| `tipo_termo`         | `REGULAMENTO`, `TERMO_CONSENTIMENTO`                                                            |
| `status_comprovante` | `PENDENTE` (padrão), `APROVADO`, `RECUSADO`                                                     |
| `situacao_conta`     | `ATIVA` (padrão), `PENDENTE` (participante até o comprovante ser aprovado)                      |
| `finalidade_token`   | `REDEFINICAO_SENHA`, `CONFIRMACAO_EMAIL`                                                        |
| `status_proposta`    | `RASCUNHO` (padrão), `ENVIADA`                                                                  |
| `tipo_protocolo`     | `INSCRICAO_EQUIPE`, `PROPOSTA`                                                                  |
| `status_avaliacao`    | `RASCUNHO`, `ENVIADA` |
| `recomendacao_avaliacao` | `APROVACAO`, `REPROVACAO` |
| `classificacao_projeto_final` | `IDEIAS_INOVADORAS`, `PRODUTOS_STARTUPS`, `NAO_APROVADO` |
| `fase_rubrica` | `PROPOSTA` (padrão; avaliação científica), `PROJETO_FINAL` |
| `canal_notificacao` | `PLATAFORMA`, `EMAIL` (reservado e sem uso: o e-mail é rastreado em `emails_outbox`) |
| `status_envio_notificacao` | `PENDENTE`, `ENVIADO`, `FALHA` |
| `tipo_notificacao` | `CONVITE`, `ACEITE`, `INSCRICAO`, `PROPOSTA`, `RESULTADO`, `MENTOR`, `CHAT`, `PRAZO`, `RESULTADO_FINAL`, `FINALISTA`, `COMUNICADO` |
| `tipo_email` | `CONFIRMACAO_EMAIL`, `RECUPERACAO_SENHA`, `DEFINICAO_SENHA`, `CONVITE_EQUIPE`, `INSCRICAO_CONCLUIDA`, `EQUIPE_HOMOLOGADA`, `PROTOCOLO_PROPOSTA`, `RESULTADO_PROPOSTA`, `ATRIBUICAO_MENTOR`, `COMPROVANTE_CONFERIDO` |
| `status_email` | `PENDENTE`, `ENVIANDO`, `ENVIADO`, `FALHA` |
| `estado_decisao_premiacao` | `APROVADA` |
| `tipo_evento_premiacao` | `PREMIO_CRIADO`, `PREMIO_ATUALIZADO`, `PREMIO_REMOVIDO`, `PREMIO_ATRIBUIDO`, `ATRIBUICAO_REMOVIDA`, `PREMIACAO_APROVADA` |

Colunas preenchidas pelo banco (datas de envio/aceite, número do protocolo) usam `server_default` no model (`AGORA_UTC` em `app/db/defaults.py`), para o ORM não mandar `NULL` no insert.

Para adicionar um valor: crie uma migration nova com `ALTER TYPE <tipo> ADD VALUE '<VALOR>';` e acrescente o membro na classe correspondente em `enums.py`. Nos models, colunas enum usam o helper `pg_enum(...)`, que mapeia para o tipo criado pelo Flyway.

## Migrations (Flyway)

- Nome: `V<AAAAMMDDHHMM>__descricao.sql` (ex.: `V202610151530__adicionar_coluna_premio.sql`).
- **Nunca edite uma migration já aplicada**; crie uma nova. Se você subiu o banco antes de uma migration ser alterada, rode `make clean && make up` (apaga os dados locais).
- O compose roda as migrations ao subir, no banco de desenvolvimento e no de testes. Para aplicar sem reiniciar: `make migrate`.

---

[← Voltar ao README](../README.md)
## Versões da submissão final — BE-S6-08

Migration aditiva `V202612021200__versoes_submissao_final.sql` (migrations anteriores intactas):

- `submissoes_finais`: identidade estável da entrega/proposta e `versao_avaliacao_id` fixada.
- `versoes_submissao_final`: UUID, número único por entrega, repositório e validação original,
  PDF e tamanho calculado (até 10 MiB), autor, envio, prazo vigente, protocolo UUID único,
  chave de idempotência por autor e hash SHA-256 do conteúdo/operação.
- `verificacoes_repositorio_final`: último horário e estado de acessibilidade por versão,
  separados dos dados imutáveis de envio.
- `avaliacoes_tecnicas.versao_id`: obrigatório; FK composta para projeto/versão fixada,
  impedindo que o mesmo projeto seja avaliado em versões diferentes.

O backfill cria versão 1 a partir de cada envio/entrega existente e vincula avaliações
preexistentes. Os bytes são removidos da tabela antiga na mesma migration, sem duplicação
permanente. Gatilhos impedem edição, exclusão ou truncamento das versões e troca da versão
fixada. A API usa a última versão aceita como vigente; o Comitê usa a fixada após início da
avaliação. Envios usam as travas existentes da edição/equipe, e avaliações fixam a versão
sob a trava exclusiva do hackathon. Metadados usam consultas com PDF adiado e `raiseload`.

## Premiação por trilha — BE-S7-02

Migration aditiva `V202612141000__premiacao_por_trilha.sql` (migrations anteriores intactas):

- `premios`: catálogo por edição e trilha (`nome`, `descricao`, `valor`). Índice único em `(hackathon_id, trilha_codigo, lower(btrim(nome)))` impede duplicidade.
- `atribuicoes_premio`: um vencedor por prêmio e um prêmio por finalista. Chaves compostas ligam o prêmio e o finalista à mesma trilha (`finalistas` ganhou `uq_finalistas_id_trilha`), e um gatilho confere que o finalista é da mesma edição do prêmio.
- `decisoes_premiacao`: decisão única e imutável do Organizador por edição, com totais e hash da observação. Gatilhos em `premios` e `atribuicoes_premio` recusam qualquer mudança depois dela, exceto a exclusão em cascata da própria edição.
- `eventos_premiacao`: auditoria append-only (gatilhos recusam `UPDATE` e, desde a BE-S7-10, `DELETE` direto), sem chave para o prêmio, para sobreviver à exclusão dele.
- Enums novos: `estado_decisao_premiacao` (`APROVADA`) e `tipo_evento_premiacao`.

## Publicação dos resultados — BE-S7-03

Migration aditiva `V202612141400__publicacao_resultados.sql`:

- `publicacoes_resultado`: retrato público único por edição (`conteudo` em JSONB, com `trilhas` obrigatoriamente lista), autor, data UTC, `posicoes_divulgadas` e totais. Chaves compostas ligam a publicação à homologação do resultado final, à seleção de finalistas e à decisão da premiação da mesma edição (`selecoes_finalistas` e `decisoes_premiacao` ganharam `UNIQUE (id, hackathon_id)`). Gatilho recusa `UPDATE`.

## Auditoria dos fluxos críticos — BE-S7-10

Migration aditiva `V202612151000__auditoria_fluxos_criticos.sql`:

- `eventos_auditoria`: trilha única (`fluxo`, `acao`, autor e perfil, referência, `antes` e `depois` em JSONB, data UTC). Sem chaves estrangeiras, para sobreviver à exclusão da edição, da equipe ou da conta. `sequencia` dá a ordem de gravação, e um gatilho copia a organização da edição. Gatilhos recusam `UPDATE`, `DELETE` e `TRUNCATE`.
- `eventos_premiacao`: passa a recusar a exclusão direta; a exclusão da própria edição continua levando o histórico junto.
BE-S7-07: `V202612152100__comunicados.sql` adiciona `COMUNICADO` a `tipo_notificacao`, `COMUNICACAO` a `fluxo_auditoria`, o enum `estado_comunicado` e as tabelas `comunicados` (imutável depois de publicada ou cancelada, nunca apagada) e `comunicado_destinatarios` (só inserção). Detalhes em [Comunicados](comunicados.md).

BE-S7-14: `V202612161000__historico_de_contas_e_aviso_de_comprovante.sql` adiciona `USUARIO` a `fluxo_auditoria` e `COMPROVANTE_CONFERIDO` a `tipo_email`.

- Enum novo: `fluxo_auditoria`. A ação é texto, para um fluxo novo não exigir migration.
- Detalhes em [Auditoria](auditoria.md).
