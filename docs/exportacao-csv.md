[← Voltar ao README](../README.md)

# Exportação em CSV — BE-S7-08

O Organizador baixa em CSV os inscritos, as avaliações e os resultados da edição (RF63; RNF15 a
RNF18). As rotas ficam na seção **Exportação CSV** do `/docs`. Cada exportação é registrada
(quem, qual conjunto, quais filtros e quantas linhas), sem guardar os dados exportados.

## Rotas

Todas em `/admin/hackathons/{hackathon_id}/exportacoes`, só leitura.

| Método | Caminho | O que devolve |
| --- | --- | --- |
| GET | `` | Catálogo: cada conjunto, a rota, as colunas e os filtros aceitos |
| GET | `/historico` | Exportações da edição, da mais recente para a mais antiga (`conjunto`, `limite`, `deslocamento`) |
| GET | `/inscritos.csv` | Integrantes das equipes |
| GET | `/avaliacoes.csv` | Andamento das avaliações por proposta e por projeto final |
| GET | `/resultados-cientificos.csv` | Resultado científico homologado |
| GET | `/resultados-finais.csv` | Resultado final homologado |

**Quem acessa:** Organizador da organização dona da edição, e DEV (`PERFIS_QUE_EXPORTAM_DADOS`
em [permissões](../app/security/permissoes.py)). O Comitê Científico não exporta: o arquivo de
inscritos tem dados pessoais de contato.

| Código | Quando |
| --- | --- |
| 401 | Sem JWT, JWT inválido ou conta desativada |
| 403 | Perfil sem permissão, conta pendente ou edição de outra organização |
| 404 | Edição inexistente |
| 422 | Filtro ou paginação inválidos |

Em qualquer erro de autorização ou validação nenhuma exportação é registrada.

## Formato do arquivo

- **CSV do RFC 4180:** vírgula, aspas duplas só quando precisa (vírgula, aspas ou quebra de
  linha no valor) e linhas terminadas em CRLF. A primeira linha é o cabeçalho.
- **UTF-8 com BOM**, para o Excel reconhecer os acentos. Quem lê com outra ferramenta deve ignorar o
  BOM (`utf-8-sig` no Python).
- `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment` com o nome
  `<conjunto>-<hackathon_id>-<AAAAMMDDTHHMMSSZ>.csv`, `Cache-Control: private, no-store` e
  `X-Content-Type-Options: nosniff`.
- **`X-Exportacao-Id`** traz o id do registro desta exportação. Ele e o `Content-Disposition`
  estão em `expose_headers` do CORS, para o front ler.
- **Valores:** datas em UTC, `2026-12-14T20:30:05Z`; decimais com ponto e sem notação científica;
  booleanos `SIM` e `NAO`; enums pelo nome; vazio quando não há valor.
- **Cabeçalhos** são os mesmos nomes de campo da API, em minúsculas e com `_`. A lista de cada
  conjunto está no catálogo (`GET /exportacoes`), lida da própria consulta.

## Proteção contra injeção de fórmulas

Texto que uma planilha executaria como fórmula recebe um apóstrofo na frente. Vale para toda
célula de texto, o que inclui nome de equipe, nome de pessoa, instituição e título de proposta,
que são digitados por usuários.

| Começa com | Exemplo | Sai como |
| --- | --- | --- |
| `=`, `+`, `-`, `@` | `=HYPERLINK("http://x","a")` | `'=HYPERLINK(...)` |
| tabulação ou retorno de carro | `\t=1+1` | `'\t=1+1` |
| espaços ou quebras e depois um dos anteriores | ` =1+1` | `' =1+1` |

Números, datas, ids e enums não passam por essa regra: eles vêm do banco, são formatados pelo
servidor e não começam com sinal nem espaço. Assim uma nota nunca vira texto. O código está em
[`app/utils/csv_seguro.py`](../app/utils/csv_seguro.py).

## Conjuntos

### Inscritos

Uma linha por integrante de equipe da edição, em ordem de equipe e integrante. **É o único
conjunto com dados pessoais de contato.**

Colunas: `equipe_id`, `equipe_nome`, `equipe_categoria`, `equipe_situacao`, `integrante_nome`,
`integrante_email`, `instituicao`, `curso`, `periodo`, `funcao`, `tipo_integrante`,
`situacao_conta`, `comprovante_situacao` (`PENDENTE`, `APROVADO`, `RECUSADO` ou
`SEM_COMPROVANTE`) e `entrou_em`.

Filtros: `situacao_equipe`, `categoria`, `tipo_integrante`.

Não saem: link do comprovante, motivo de recusa, hash de senha, dados de sessão, tentativas de
login e tokens.

### Avaliações

Uma linha por proposta (fase `PROPOSTA`) ou por projeto final (fase `PROJETO_FINAL`) que tenha
avaliador designado, já somada: `avaliadores_designados`, `avaliacoes_enviadas`,
`avaliacoes_em_rascunho`, `nota_media` (só das enviadas) e a contagem de
`recomendacoes_aprovacao` e `recomendacoes_reprovacao` (proposta) ou de
`classificacoes_ideias_inovadoras`, `classificacoes_produtos_startups` e
`classificacoes_nao_aprovado` (projeto final). As colunas da outra fase ficam vazias. Além delas:
`fase`, `submissao_id`, `equipe_id`, `equipe_nome` e `titulo`. Ordem: fase (proposta primeiro),
equipe e id. Na fase técnica só contam as designações vigentes.

Filtros: `fase` e `andamento` (`EM_ANDAMENTO`: há designado sem avaliação enviada; `CONCLUIDA`:
todos enviaram).

**Não identifica avaliador** e não traz nota individual, parecer, comentário nem recomendação por
avaliador. É o mesmo nível de detalhe que a lista de resultados do Organizador já mostra (nota
média por proposta).

### Resultados científicos

O retrato do resultado científico homologado (RF31), uma linha por proposta, por classificação:
`classificacao`, `equipe_id`, `equipe_nome`, `submissao_id`, `titulo`, `tema_titulo`,
`nota_media`, `avaliacoes`, `recomendacoes_aprovacao`, `recomendacoes_reprovacao` e `aprovada`.
Filtro: `aprovada`. Antes da homologação o arquivo sai só com o cabeçalho.

### Resultados finais

O retrato do resultado final homologado (RF52), uma linha por projeto, por trilha e posição:
`situacao`, `trilha_codigo`, `trilha_titulo`, `posicao`, `equipe_id`, `equipe_nome`,
`submissao_id`, `titulo`, `tema_titulo`, `nota_cientifica`, `nota_tecnica`, `nota_final` e
`avaliacoes_tecnicas`. Filtros: `situacao` e `trilha_codigo`. Antes da homologação, só o
cabeçalho.

A posição sai sempre para o Organizador, mesmo quando a divulgação dela não foi autorizada
(`divulgar_posicoes`, RN26): essa decisão vale para a equipe e para o público. Os pareceres
anônimos do Comitê Técnico ficam fora.

## Fluxo contínuo e volume

O arquivo não é montado na memória. O banco entrega as linhas por cursor, em lotes de 500
(`TAMANHO_DO_LOTE`), e cada lote vira um trecho da resposta, então a memória não cresce com o
volume. O mesmo `SELECT` lê o arquivo inteiro, então o conteúdo é de um instante só, mesmo que a
edição mude durante o download. O fluxo usa uma sessão própria do banco, porque a da requisição já
foi entregue à rota quando o corpo começa.

A primeira consulta roda antes de a resposta começar. Se ela falhar, a rota responde erro (500) em
vez de enviar um arquivo cortado. Uma falha **depois** do primeiro trecho não consegue mudar o
status, que já foi enviado como 200: a conexão termina com erro, o arquivo chega incompleto e o
registro fica sem fechamento (veja abaixo).

Não há geração assíncrona nem fila: o arquivo é entregue na própria resposta, e "pronto" é o fim
do download. Se o volume esperado pedir (a decisão de volume de participantes ainda está pendente
no ClickUp), a evolução natural é gerar em segundo plano e avisar pela central de notificações.

## Registro das exportações (RF63, RNF18)

Tabela `exportacoes_csv` (`V202612141000__exportacoes_csv.sql`). A linha nasce **antes** do
primeiro trecho, com quem exportou, o conjunto e os filtros pedidos (só os valores informados,
nunca os dados). Quando o último trecho é enviado, ela é fechada com `concluida_em` (UTC do
servidor, RNF13) e `total_linhas` (sem o cabeçalho).

- `GET /historico` mostra cada exportação com `concluida`. `concluida = false` é a que não
  terminou: erro, ou o cliente desconectou no meio. Compare `total_linhas` com as linhas que o
  arquivo recebido tem para saber se ele veio inteiro.
- O banco recusa apagar um registro e alterar qualquer campo, exceto fechar a exportação **uma
  vez**, com `concluida_em` e `total_linhas` juntos (gatilho `tg_exportacoes_csv_imutavel`).
- A chave estrangeira impede apagar a edição ou o usuário que tenha exportação registrada, para o
  registro não sumir junto.

## Decisões provisórias e pendências

- **Avaliações agregadas.** O card não diz se a exportação de avaliações é por avaliador ou por
  proposta. Ficou agregada, sem identificar avaliador nem trazer nota individual, porque a
  plataforma trata pareceres e avaliadores de forma anônima (RNF16). Exportar por avaliador, com
  nota individual, exige validar com o Squad 1.
- **Dados pessoais dos inscritos.** Nome, e-mail e dados acadêmicos ou profissionais saem porque o
  Organizador precisa deles para acompanhar a inscrição (RNF17, minimização: nada além disso).
  Confirmar com quem responde pela LGPD se o e-mail deve sair no arquivo.
- **Separador.** Vírgula, como no RFC 4180. O Excel configurado em português costuma esperar ponto
  e vírgula e abre este arquivo em uma coluna só; nesse caso use "Dados > De Texto/CSV". Um
  parâmetro de separador pode entrar se o front pedir.
- **Auditoria consolidada.** Este registro cobre só as exportações. A trilha única dos fluxos
  críticos é a BE-S7-10, que deve incorporar esta tabela em vez de criar outra.
- **Retenção do registro.** Sem política definida (veja [Segurança e LGPD](lgpd-seguranca.md)).

## Testes

[`tests/test_csv_seguro.py`](../tests/test_csv_seguro.py) (unitários) cobre o formato, a proteção
contra fórmulas e os tipos de célula. [`tests/test_exportacao_csv.py`](../tests/test_exportacao_csv.py)
confere o conteúdo de cada conjunto contra o banco, o arquivo (BOM, CRLF, cabeçalhos, cabeçalho
igual ao do catálogo), a injeção de fórmulas em todos os conjuntos, os filtros, a ausência de dados
privados, o fluxo em lotes (com 5 e com 1.305 linhas), o registro e a imutabilidade dele,
exportações interrompidas e a autorização (401, 403 por perfil e por organização, 404, DEV, 422,
método não permitido).

```sh
docker compose run --rm flyway_test
docker compose run --rm --no-deps app python -m pytest tests/test_csv_seguro.py tests/test_exportacao_csv.py
```

---

[← Voltar ao README](../README.md)
