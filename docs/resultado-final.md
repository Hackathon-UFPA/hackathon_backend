[← Voltar ao README](../README.md)

# Homologação e divulgação do resultado final — BE-S6-12

RF52, RF53, RN14, RN20, RN22 e RN26. Depende da designação (BE-S6-09), da avaliação técnica (BE-S6-10) e do ranking da nota final (BE-S6-11).

| Rota | Quem acessa | O que faz |
|------|-------------|-----------|
| `GET /admin/hackathons/{id}/resultado-final` | Organizador (e DEV) | Antes: prévia do ranking, `pendencias` e `pode_homologar`. Depois: o retrato oficial |
| `POST /admin/hackathons/{id}/resultado-final/homologar` | Organizador (e DEV) | Homologa o resultado final e avisa as equipes na central |
| `GET /equipes/{id}/resultado-final` | Integrantes da equipe (e DEV) | Painel privado: situação, trilha, composição da nota e pareceres técnicos |
| `GET /hackathons/{id}/resultado-final` | Público, sem login | Projetos classificados por trilha, sem notas nem pareceres |

## Quando é possível homologar

A prévia usa o mesmo cálculo do [ranking](nota-final.md). `pode_homologar` só é verdadeiro sem nenhuma pendência:

| Código | Quando |
|--------|--------|
| `PESOS_NAO_CONFIGURADOS` | Algum peso da nota final é `NULL` |
| `RESULTADO_NAO_HOMOLOGADO` | O resultado científico (RF31) ainda não foi homologado |
| `AVALIACAO_TECNICA_PENDENTE` | Projeto aprovado sem avaliação técnica `ENVIADA` em todas as vagas vigentes e elegíveis |
| `CLASSIFICACAO_TECNICA_PENDENTE` | Todas as avaliações enviadas, mas a classificação não tem maioria (Q07) |
| `SEM_PROJETOS` | Nenhuma proposta aprovada no resultado científico |
| `HACKATHON_CANCELADO` | O hackathon foi cancelado |

Com pendências, `POST .../homologar` responde 409 e não grava nada. Um hackathon `FINALIZADO` ainda pode homologar.

## Homologação

O corpo é opcional:

```json
{"divulgar_posicoes": false}
```

`divulgar_posicoes` (padrão `false`) é a autorização do Organizador sobre a posição na trilha. Com `false`, as equipes e o público veem só a trilha e a situação. Com `true`, a posição aparece também no painel da equipe, no aviso e na lista pública. A decisão fica gravada e não muda depois. A [nota final](nota-final.md#privacidade-e-visibilidade-rn26) deixou a divulgação da posição para alinhamento com o grupo; o padrão é o mais restritivo até essa decisão. Campo desconhecido no corpo responde 422.

**Retrato.** A homologação grava:

- `homologacoes_resultado_final`: quem homologou, quando, a homologação científica de origem, os pesos em vigor, `divulgar_posicoes` e os totais (projetos, classificados, não aprovados e avisos criados). É única por hackathon.
- `resultados_projeto_final`: uma linha por projeto aprovado na fase científica, com equipe, título e tema (copiados do retrato científico), `situacao` (`CLASSIFICADO` ou `NAO_APROVADO`), trilha, posição, as notas de cada fase, a nota final, a quantidade de avaliações técnicas e os pareceres.

**Situação.** `CLASSIFICADO` é o projeto com classificação técnica consolidada em uma trilha. Ele tem `trilha_codigo`, `trilha_titulo` e `posicao`. `NAO_APROVADO` é o projeto com classificação consolidada `NAO_APROVADO`, sem trilha e sem posição. O banco confere essa coerência (`ck_resultados_projeto_final_situacao`).

**Pareceres.** Ficam no retrato como lista JSON `[{"parecer": "...", "classificacao": "..."}]`, só das avaliações que entraram na nota (designação vigente, elegível e com submissão final válida). Não guardam avaliador, nota individual nem data. A ordem segue o id da avaliação, que não tem relação com quem avaliou.

**Imutabilidade.** Triggers (`resultado_final_imutavel`) impedem `UPDATE` nas duas tabelas. Excluir continua possível, para remover uma edição inteira, como no resultado científico. O projeto precisa existir em `resultados_proposta` (FK) e pertencer à equipe e à edição informadas (FK composta com `submissoes`). Homologar de novo responde 409. Não existe rota para desfazer a homologação.

**Concorrência.** A homologação trava a linha do `hackathon` (`SELECT ... FOR UPDATE`), a mesma trava da avaliação técnica, da distribuição, da redistribuição, da substituição e do registro de conflito. Duas homologações simultâneas resultam em um sucesso e um 409.

## Bloqueios depois da homologação

Respondem 409 com a mensagem do resultado final:

- salvar ou enviar avaliação técnica;
- configurar `avaliadores_por_projeto_final`, distribuir e redistribuir projetos finais;
- substituir avaliador e registrar conflito de interesse.

Os pesos e a submissão final já estavam travados desde a primeira avaliação técnica. O ranking e a rota `GET /equipes/{id}/nota-final` continuam calculados na hora; como tudo o que os alimenta está congelado, o resultado coincide com o retrato.

## Aviso às equipes (central de notificações)

Na mesma transação, cada integrante (`membros_equipe`) de cada equipe com projeto no resultado final recebe um aviso do tipo `RESULTADO_FINAL` na [central](central-de-notificacoes.md), classificada ou não. Equipes reprovadas na fase científica não entram no resultado final e não são avisadas.

| Campo | Valor |
|-------|-------|
| `titulo` | `Resultado final do hackathon` |
| `mensagem` | Situação e trilha (e posição, se autorizada), com o caminho do painel. Sem nota e sem parecer |
| `dados` | `hackathon_id`, `equipe_id`, `submissao_id`, `situacao`, `trilha_codigo`, `trilha_titulo`, `posicao` (nula sem autorização) |
| `referencia` | `{"tipo": "HOMOLOGACAO_RESULTADO_FINAL", "id": <homologação>}` |
| Chave | `resultado_final:{homologacao_id}:{equipe_id}` |

**Rollback.** O aviso não passa pelo `notificar`, que é best-effort. As linhas entram sem savepoint: se não for possível criá-las, ou se qualquer passo seguinte falhar, a transação inteira é desfeita, inclusive os avisos já criados. A homologação nunca existe sem o aviso, e nenhum aviso existe sem a homologação. `notificar` recusa o tipo `RESULTADO_FINAL`.

**Só na plataforma.** Esta tarefa usa apenas a central in-app. O e-mail do resultado final não foi incluído; se o grupo estender a ele a decisão Q16 do resultado científico, basta um tipo novo em `tipo_email` e um produtor em `email_eventos.py`, na mesma transação.

## Painel privado da equipe

`GET /equipes/{id}/resultado-final`:

- 401 sem token; 403 se não for integrante (nem DEV); 404 se a equipe não existe.
- Antes da homologação: 200 com `divulgado = false` e nenhum dado de avaliação.
- Depois: `situacao`, `trilha_codigo`, `trilha_titulo`, `posicao` (só com autorização), `composicao` (notas de cada fase, pesos, quantidade de avaliações técnicas e nota final) e `pareceres` (`parecer` e `classificacao`).
- Equipe sem projeto no resultado final (reprovada na fase científica ou sem proposta): 404.

A resposta lê só o retrato. Nunca traz avaliador, nota individual nem dados de outra equipe.

## Divulgação pública

`GET /hackathons/{id}/resultado-final` não exige token. Antes da homologação responde 200 com `divulgado = false` e `trilhas` vazia. Depois, lista por trilha só os projetos `CLASSIFICADO`, com `equipe`, `titulo` e `tema`. Com posições autorizadas, a ordem é a posição e o campo `posicao` vem preenchido; sem autorização, a ordem é alfabética pela equipe e `posicao` é nula. Não traz notas, pareceres nem projetos não aprovados. Hackathon inexistente responde 404.

## Contrato para o frontend

- Botão de homologar: habilitar com `pode_homologar`; exibir `pendencias` como lista. Depois do 200, a mesma tela mostra o retrato (`homologado = true`).
- Pergunte ao Organizador, antes de confirmar, se as posições serão divulgadas (`divulgar_posicoes`).
- Central: itens `tipo = RESULTADO_FINAL` chegam pela união discriminada genérica (`id == notificacao_id`); o link do item é `/equipes/{dados.equipe_id}/resultado-final`.
- Painel da equipe: trate 404 como "a equipe não participa do resultado final".

## Migration

[`V202612031300__homologacao_resultado_final.sql`](../migrations/V202612031300__homologacao_resultado_final.sql) adiciona o valor `RESULTADO_FINAL` a `tipo_notificacao`, o tipo `situacao_resultado_final` e as tabelas `homologacoes_resultado_final` e `resultados_projeto_final`, com as triggers de imutabilidade.

## Testes

`tests/test_resultado_final.py`: pendências e ausência de divulgação antes da homologação, retrato e auditoria, imutabilidade no banco, dados posteriores sem efeito no resultado, trilhas e não aprovados, lista pública sem notas nem pareceres, autorização das posições, painel privado e permissões, aviso a todos os integrantes, rollback do aviso (falha antes e depois de criá-lo), homologações simultâneas, pareceres anônimos com avaliações técnicas reais e bloqueio da avaliação, das designações e dos conflitos.

---

[← Voltar ao README](../README.md)
