# Submissão final da mentoria — BE-S6-07 e BE-S6-08

O RF44 define a submissão final como a última entrega do calendário comum da mentoria (RF65
e RN17). O backend registra a entrega em `entregas_mentoria`, usando o marco `FINAL` cadastrado
para a edição. O campo `id` identifica a entrega. O campo `submissao_id` identifica a proposta
científica aprovada no resultado homologado e é o mesmo usado na avaliação técnica.
Consulte o [Documento de Requisitos](https://drive.google.com/file/d/1-9XQhZlE_ZbIGoY6Sw8Qb_a2PEcQ3d-Z/view).

## Contrato da API

As rotas exigem JWT de conta ativa e estão disponíveis no Swagger (`/docs`).

| Método | Caminho | Sucesso | Permissão |
| --- | --- | --- | --- |
| POST | `/equipes/{equipe_id}/mentoria/submissao-final` | 201 com a submissão registrada | Líder técnico da equipe ou DEV |
| POST | `/equipes/{equipe_id}/mentoria/submissao-final/reenviar` | 201 com a nova versão | Líder técnico da equipe ou DEV |
| GET | `/equipes/{equipe_id}/mentoria/submissao-final/versoes` | 200 com histórico paginado | Mesmas permissões da consulta |
| GET | `/equipes/{equipe_id}/mentoria/submissao-final/versoes/{versao_id}` | 200 com metadados históricos | Mesmas permissões da consulta |
| GET | `/equipes/{equipe_id}/mentoria/submissao-final/versoes/{versao_id}/relatorio` | 200 com PDF histórico | Mesmas permissões da consulta |
| POST | `/equipes/{equipe_id}/mentoria/submissao-final/versoes/{versao_id}/revalidar-repositorio` | 200 com estado e horário da verificação | Mesmas permissões da consulta, incluindo avaliador técnico designado e elegível |
| GET | `/equipes/{equipe_id}/mentoria/submissao-final` | 200 com a submissão registrada | Integrantes da equipe, mentor vigente, Comitê Científico e Organizador da organização proprietária, ou DEV |
| GET | `/equipes/{equipe_id}/mentoria/submissao-final/relatorio` | 200 com o PDF em anexo | Mesmas permissões da consulta da submissão |
| GET | `/comite-tecnico/projetos-finais/{submissao_id}/relatorio` | 200 com o PDF em anexo | Avaliador atualmente elegível e sem conflito, com designação vigente para o projeto |

No POST, envie `repositorio_url` na query e o arquivo como corpo binário com
`Content-Type: application/pdf`. A equipe vem do caminho. O servidor localiza o marco final
e a proposta aprovada na própria edição. O reenvio utiliza o mesmo contrato.
Ambos aceitam `Idempotency-Key` (1 a 128 caracteres), com escopo por autor.
A repetição da chave e conteúdo retorna a versão originalmente aceita, inclusive após o
prazo ou versões posteriores; conteúdo, equipe ou operação diferentes retornam 409.
O link `relatorio.url` da resposta identifica a versão exata; o endpoint legado
`/submissao-final/relatorio` continua retornando o PDF vigente.

```sh
curl --request POST \
  --url "$API/equipes/$EQUIPE_ID/mentoria/submissao-final?repositorio_url=https%3A%2F%2Fgithub.com%2Fequipe%2Fsolucao" \
  --header "Authorization: Bearer $TOKEN" \
  --header "Content-Type: application/pdf" \
  --data-binary @relatorio.pdf
```

POST e GET retornam `id`, `submissao_id`, `marco_id`, `equipe_id`, `hackathon_id`,
`enviado_por`, `enviado_em`, `data_limite_no_envio`, `repositorio` (`url`, `validado_em`)
e `relatorio` (`url`, `tipo`, `tamanho_bytes`), além de `versao_id`, `numero_versao`
e `protocolo` UUID único. As datas são UTC. O caminho retornado
em `relatorio.url` pertence à API e requer o token do usuário autorizado também no download.

| HTTP | Motivo |
| --- | --- |
| 401 | JWT ausente, inválido ou conta desativada |
| 403 | Conta pendente ou usuário sem permissão |
| 404 | Equipe, edição acessível, marco final ou submissão/relatório não encontrado |
| 409 | Equipe inelegível, prazo encerrado, avaliação iniciada, primeiro envio duplicado ou chave conflitante |
| 429 | Revalidação da mesma equipe solicitada em intervalo inferior a 60 segundos |
| 413 | Relatório com mais de 10.485.760 bytes |
| 415 | Tipo de mídia diferente de `application/pdf` no envio |
| 422 | URL inválida, repositório indisponível para acesso público ou PDF ilegível |
| 503 | Validação do GitHub temporariamente indisponível, inclusive por timeout ou limite da API |

## Regras do envio e histórico

A equipe precisa estar homologada e ter proposta aprovada no resultado homologado da própria
edição. A mentoria exige treinamento concluído e o envio deve ocorrer entre o início da mentoria
e o prazo inclusivo do marco `FINAL`. Edições `RASCUNHO`, `FINALIZADO` ou `CANCELADO` rejeitam
envios. As consultas históricas continuam disponíveis aos usuários autorizados. Prorrogações
preservam o prazo registrado no envio.

A entrega e os artefatos são gravados na mesma transação. O envio usa a trava compartilhada da
edição e a trava da equipe, como nas entregas parciais. As restrições de unicidade impedem envios
duplicados, inclusive concorrentes. A migration
[`V202611251300`](../migrations/V202611251300__submissao_final_mentoria.sql) acrescenta os
artefatos estruturados e vincula proposta, entrega, marco, equipe e edição por chaves compostas.
As rotas de entregas parciais conservam seus contratos e a política de imutabilidade. O painel
do mentor identifica a entrega final pelo mesmo calendário das demais entregas.

## Validação dos artefatos

- O relatório usa o PostgreSQL existente. A API mede os bytes efetivamente recebidos, limita
  o corpo a 10 MiB (10.485.760 bytes) e usa o parser pypdf em modo estrito para validar a estrutura
  do PDF. O arquivo precisa ter ao menos uma página e abrir sem senha. O banco calcula e limita
  o tamanho. O download sempre envia o arquivo como anexo autenticado.
- O RF45 usa a [API de metadados de repositórios do GitHub](https://docs.github.com/en/rest/repos/repos#get-a-repository).
  O backend valida o formato `https://github.com/dono/repositorio` e confirma que o repositório
  está acessível publicamente antes de aceitar o envio. A consulta usa destino HTTPS fixo
  `api.github.com`, caminho composto apenas por segmentos validados, limite de resposta e tempo
  total de cinco segundos. Redirecionamentos e proxies do ambiente ficam desativados.
- A Q13 segue aberta para repositórios privados. A validação implementada cobre o acesso
  público no instante do envio. A equipe responde por manter o acesso até o fim da avaliação
  (RN19). A revalidação sob demanda registra, em tabela separada, `verificado_em` e
  `estado`: `ACESSIVEL`, `INDISPONIVEL_RESTRITO` ou `FALHA_TEMPORARIA`. Não altera a URL,
  o horário da validação original nem os artefatos históricos. Há intervalo mínimo de 60
  segundos por equipe, serializado pela trava da equipe; 429 inclui `Retry-After`.
  A verificação sob demanda não garante monitoramento contínuo. Listagens e downloads
  não consultam o GitHub. Concessão de acesso privado continua pendente de Q13.

## Avaliação técnica e versões

Designações antecipadas permanecem disponíveis após a homologação científica. Os artefatos só
são liberados para avaliação depois de um envio válido e para quem mantém uma designação
elegível e sem conflito. Consulte [Avaliação técnica](avaliacao-tecnica.md).

A última versão aceita é a vigente. Reenvios preservam `id` da entrega e `submissao_id`,
criando somente uma versão com número sequencial, autoria, horário, prazo e protocolo próprios.
Erros de PDF, GitHub ou prazo preservam a versão vigente. O prazo é verificado novamente
depois da consulta externa. O mentor vigente recebe um aviso in-app por versão aceita;
repetições idempotentes não geram novos avisos.

O histórico aceita `limite` (1–100, padrão 50) e `deslocamento` (a partir de 0), em ordem
decrescente de versão. Consultas de metadados não carregam PDFs. As URLs de download do
histórico apontam para a versão exata, com autorização e isolamento por equipe e organização.

A avaliação técnica só pode iniciar após o prazo final, estritamente: o instante do prazo
ainda permite submissão. A primeira avaliação fixa a versão sob a trava exclusiva da edição.
Todos os avaliadores e substitutos usam essa versão. Após uma avaliação iniciada, reenvios
e alterações do prazo final são bloqueados. Consultas e downloads do Comitê usam a versão
fixada e o ranking só aceita notas dessa versão.

A migration `V202612021200__versoes_submissao_final.sql` converte os envios existentes em
versão 1, preserva seus artefatos, autoria e datas, gera protocolos e vincula avaliações
preexistentes. Remove os PDFs da tabela de identidade, evitando armazenamento permanente
duplicado. Versões são imutáveis também no PostgreSQL.
