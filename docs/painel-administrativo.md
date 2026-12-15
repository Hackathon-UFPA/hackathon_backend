[← Voltar ao README](../README.md)

# Painel administrativo — BE-S7-04

Indicadores da edição e listas filtráveis para o Organizador acompanhar o hackathon (RF58, RF59;
RNF08, RNF15, RNF25). As rotas são somente de leitura e ficam na seção **Painel administrativo**
do `/docs`. Não há tabela nem migration nova: o painel agrega o que as outras entregas já
gravam, e os índices existentes cobrem todos os filtros.

O escopo segue o card: usuários, equipes, propostas, submissões, avaliações, pendências e
resultados, com filtros por fase, tema e status. Se o requisito pedir outro indicador, ele entra
como mais uma consulta agrupada no [controller](../app/controllers/painel_admin.py).

## Critérios do RF58

O texto do requisito está no ClickUp (lista Requisitos > Backlog, "RF58 · Criar painel
administrativo").

| Critério | Situação |
| --- | --- |
| Só quem tem permissão administrativa acessa | Atendido: Organizador da organização dona da edição, e DEV |
| Indicadores das principais fases e processos | Atendido pelo resumo e pelas pendências |
| Dados refletem o estado atual do sistema | Atendido: nada é guardado nem colocado em cache, cada chamada consulta o banco |
| Acesso aos módulos autorizados a partir do painel | Fora do backend: é a navegação do front-end (o RF58 tem a tag front-end). Cada pendência cita a lista que a detalha |
| Acesso e ações registrados quando aplicável | Atendido: cada consulta às quatro rotas grava quem consultou, a lista e os filtros na [auditoria](auditoria.md) (BE-S7-10). O texto buscado não é guardado |

## Rotas

Todas em `/admin/hackathons/{hackathon_id}/painel`.

| Método | Caminho | O que devolve |
| --- | --- | --- |
| GET | `` | Indicadores da edição: usuários, equipes, propostas, avaliações, submissões finais, resultados e pendências |
| GET | `/equipes` | Equipes com situação, categoria, integrantes e situação da proposta |
| GET | `/propostas` | Propostas com tema, status, andamento da avaliação e decisão homologada |
| GET | `/avaliacoes` | Uma linha por avaliador designado, nas duas fases |

**Quem acessa:** Organizador da organização dona da edição, e DEV. A lista de perfis está em
`PERFIS_QUE_ACOMPANHAM_PAINEL_ADMIN` ([permissões](../app/security/permissoes.py)); mudar a
constante muda as quatro rotas. Como nas demais rotas de gestão, o recurso de outra organização
responde 403.

| Código | Quando |
| --- | --- |
| 401 | Sem JWT, JWT inválido ou conta desativada |
| 403 | Perfil sem permissão, conta pendente ou edição de outra organização |
| 404 | Edição inexistente |
| 422 | Filtro ou paginação inválidos |

## Indicadores (`GET /painel`)

| Bloco | Conteúdo |
| --- | --- |
| `edicao` | Id, nome e status |
| `gerado_em` | Início da leitura, em UTC |
| `usuarios` | Participantes com equipe na edição (e quantos têm conta pendente, RN25) e as contas da organização por perfil, ativas e desativadas. Participante e DEV não entram na equipe interna |
| `equipes` | Total, por situação e por categoria. Todos os valores do enum aparecem, com zero quando não há equipe |
| `propostas` | Total, rascunhos e enviadas, por tema (todos os temas da edição, mesmo sem proposta) e `sem_tema` (só rascunho pode ficar sem tema) |
| `avaliacoes` | `cientifica` (fase `PROPOSTA`) e `tecnica` (fase `PROJETO_FINAL`, só designações vigentes): designações, pendentes, rascunhos e enviadas |
| `submissoes_finais` | Equipes com submissão final e quantas já tiveram a versão fixada para a avaliação técnica |
| `resultados` | Totais do resultado científico e do resultado final homologados (ou `null`) e a quantidade de finalistas |
| `pendencias` | Sete contagens para agir (tabela abaixo) |

### Pendências e a lista de cada uma

| Campo | Lista que detalha |
| --- | --- |
| `comprovantes_pendentes` | Conferência em [Comprovantes](autodeclaracao-e-comprovantes.md) |
| `equipes_aguardando_homologacao` | `/equipes?situacao=AGUARDANDO_HOMOLOGACAO` |
| `propostas_sem_avaliadores` | `/propostas?avaliacao=SEM_AVALIADORES` |
| `avaliacoes_cientificas_nao_enviadas` | `/avaliacoes?fase=PROPOSTA`, com `situacao` `PENDENTE` ou `RASCUNHO` |
| `avaliacoes_tecnicas_nao_enviadas` | `/avaliacoes?fase=PROJETO_FINAL`, com `situacao` `PENDENTE` ou `RASCUNHO` |
| `projetos_finais_sem_submissao` | Propostas aprovadas cuja equipe ainda não enviou a submissão final |
| `solicitacoes_dados_abertas` | Pedidos de acesso ou exclusão de dados pessoais sem resposta ([LGPD](lgpd-seguranca.md)) |

## Listas e filtros

Todas aceitam `limite` (1 a 100, padrão 50) e `deslocamento` (a partir de 0). `total` conta os
registros que atendem aos filtros, antes da paginação. Os filtros se combinam (E lógico). `busca`
ignora maiúsculas e minúsculas e trata `%` e `_` como texto comum; texto em branco é ignorado.

| Rota | Filtros | Ordem |
| --- | --- | --- |
| `/equipes` | `situacao`, `categoria`, `proposta` (`SEM_PROPOSTA`, `RASCUNHO`, `ENVIADA`), `tema_id`, `busca` (nome) | Nome da equipe e id |
| `/propostas` | `status`, `tema_id`, `resultado` (`APROVADA`, `REPROVADA`, `SEM_RESULTADO`), `avaliacao` (`SEM_AVALIADORES`, `EM_ANDAMENTO`, `CONCLUIDA`), `busca` (título ou nome da equipe) | Nome da equipe e id |
| `/avaliacoes` | `fase` (`PROPOSTA`, `PROJETO_FINAL`), `situacao` (`PENDENTE`, `RASCUNHO`, `ENVIADA`), `avaliador_id` | Fase (proposta antes), equipe, avaliador e id |

Em `/propostas`, `avaliacao` compara avaliadores designados com avaliações enviadas:
`SEM_AVALIADORES` é a proposta enviada que ainda não foi distribuída, `EM_ANDAMENTO` tem
designados sem avaliação enviada e `CONCLUIDA` tem todos enviados. Em `/avaliacoes`, `PENDENTE`
é a designação sem avaliação iniciada.

## Dados expostos

O painel não devolve e-mails, integrantes, notas, pareceres, comentários, recomendações,
classificações, comprovantes, repositórios nem relatórios. Equipes e propostas aparecem pelo nome
e título; o avaliador, pelo id e nome. Do resultado, só a decisão homologada (`APROVADA` ou
`REPROVADA`) e os totais. Os testes percorrem as respostas procurando esses campos e os valores
gravados no cenário.

## Consultas e desempenho

- **Resumo:** uma consulta agrupada por indicador, 19 consultas no total (já contando a
  autorização), qualquer que seja o volume. Reaproveita `contar_por_situacao` (equipes),
  `get_homologacao` e `get_homologacao_final`.
- **Listas:** uma consulta de contagem e uma da página, com paginação no banco. `/avaliacoes`
  junta as duas fases com `UNION ALL`; com `fase`, só a fase pedida é lida.
- **Índices:** `idx_equipes_hackathon_id`, `idx_submissoes_hackathon_id`,
  `idx_designacoes_avaliacao_hackathon_id`, `idx_designacoes_projeto_final_hackathon_id`,
  `idx_comprovantes_vinculo_hackathon_id`, `idx_resultados_proposta_hackathon_id`,
  `idx_solicitacoes_dados_edicao`, `idx_avaliacoes_submissao_id` e
  `idx_avaliacoes_tecnicas_hackathon_id`.
- **Consistência:** cada consulta lê o banco no momento dela; o resumo não é uma fotografia
  única. Com a edição parada, os números reconciliam exatamente com o banco.

### Medição

Edição com 1.506 equipes, 1.504 propostas enviadas, 3.005 designações científicas e 1.503
avaliações enviadas, PostgreSQL 17 em Docker local, primeira consulta depois de abrir a conexão
(`pytest -s tests/test_painel_admin.py::test_painel_responde_rapido_com_volume`):

| Rota | Tempo |
| --- | --- |
| Resumo | 0,09 a 0,2 s, com 19 consultas (50 a 100 ms de SQL) |
| `/equipes?situacao=HOMOLOGADA&limite=100` | cerca de 0,06 s |
| `/propostas?avaliacao=EM_ANDAMENTO&limite=100` | cerca de 0,18 s |
| `/avaliacoes?situacao=PENDENTE&limite=100` | cerca de 0,14 s |
| `/avaliacoes?fase=PROPOSTA&limite=100&deslocamento=2000` | cerca de 0,13 s |

A quantidade de consultas é a mesma com 6 e com 306 equipes (o teste compara as duas). O teste
de tempo só falha acima de 2 s, para pegar regressões grosseiras como uma consulta sem índice ou
um N+1; os valores acima são de uma máquina de desenvolvimento, não um contrato.

## Testes

[`tests/test_painel_admin.py`](../tests/test_painel_admin.py) cobre os números do resumo contra o
cenário conhecido e contra SQL independente, cada filtro e a paginação, a relação entre
pendências e listas, ausência de dados privados, autorização (401, 403 por perfil e por
organização, 404, DEV, 422, método não permitido), a quantidade de consultas com 6 e com 306
equipes e o tempo de resposta com 1.500 equipes (3.000 designações).

```sh
docker compose run --rm flyway_test
docker compose run --rm --no-deps app python -m pytest tests/test_painel_admin.py
```

---

[← Voltar ao README](../README.md)
