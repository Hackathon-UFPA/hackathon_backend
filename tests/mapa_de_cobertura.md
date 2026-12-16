# Mapa de cobertura da suíte

Revisão de 14 de dezembro de 2026 sobre a `main` no commit `d4765a9`.
A coleta da base identificou 2.969 casos, dos quais 652 são unitários. A linha de base
vem dos nove arquivos de cobertura da [execução aprovada no CI](https://github.com/Hackathon-UFPA/hackathon_backend/actions/runs/48434006805).
A comparação reúne esses dados com os testes novos executados localmente com
Python 3.13, PostgreSQL 18.1 em UTC e as 40 migrations aplicadas pelo Flyway.
Na primeira rodada, 54 dos 56 novos casos passaram e dois registraram as falhas esperadas
descritas abaixo. Os 25 casos acrescentados na segunda rodada passaram.
Na terceira rodada, os 45 novos casos passaram. As duas regressões de fuso continuaram
reproduzíveis na mesma execução.
O Coverage.py mede o código de `app`. Os testes de integração também exercitam
restrições SQL das migrations, que ficam fora dessas métricas.

| Métrica | Na main | Após a primeira rodada | Após a segunda rodada | Após a terceira rodada | Pendências |
|---|---:|---:|---:|---:|---:|
| Linhas executáveis | 11066/11435 (96,77%) | 11319/11435 (98,99%) | 11349/11435 (99,25%) | 11417/11435 (99,84%) | 18 |
| Ramificações | 1683/1850 (90,97%) | 1787/1850 (96,59%) | 1808/1850 (97,73%) | 1842/1850 (99,57%) | 8 |
| Total combinado | 12749/13285 (95,97%) | 13106/13285 (98,65%) | 13157/13285 (99,04%) | 13259/13285 (99,80%) | 26 |

## Cenários acrescentados

| Fluxo | Cenários exercitados |
|---|---|
| [Seleção de finalistas](test_finalistas.py) | Exigência da homologação, posições oficiais, validações da agenda e das trilhas, repetição com ordenação e fuso equivalentes, permissões por equipe e organização, visibilidade da posição, vínculos no banco e rollback da seleção. |
| [Dados pessoais](test_dados_pessoais.py) | Exportação do próprio titular, acesso de conta pendente, vínculos por edição, protocolo idempotente em concorrência, paginação, histórico imutável e rollback. Os testes também verificam o cabeçalho de cache no login, no perfil e nas rotas de dados pessoais. |
| [Mentoria, designações e propostas](test_lacunas_fluxos.py) | Prazos e elegibilidade de entregas, substituição de avaliador antes de iniciar a avaliação, preservação de designação já avaliada, rollback de substituição, colisão no número de versão de proposta e consultas com listas vazias. |
| [Rollback de operações](test_rollback_fluxos.py) | Distribuição científica e técnica, publicação de rubrica, aprovação de comprovante e colisão de comprovante no reenvio. |
| [Mentoria](test_mentoria_lacunas.py) | Conflitos de integridade, ordem de gravação e aviso, registros removidos antes da trava, restrição de acesso ao calendário, equipes inexistentes e erro de revalidação sem alteração do histórico. |
| [Designação técnica](test_designacao_tecnica_lacunas.py) | Edição inexistente, designação legada de proposta reprovada, ausência de PDF em designação antecipada, revalidação da designação removida e rollback de configuração, redistribuição, substituição e declaração de conflito. |
| [Feedbacks da mentoria](test_feedbacks_mentoria.py) | Restrição de acesso em edição em rascunho e rollback de feedback e aviso em falha de integridade sem registro recuperável. |
| [Catálogo](test_transacoes_catalogo.py) | Rollback no cadastro e na edição de hackathon, quantidade de avaliadores em edição encerrada, conflitos na gravação de rubrica e tema referenciado por proposta. A edição de tema também verifica a ordenação e a deduplicação dos ODS. |
| [Participação](test_transacoes_participacao.py) | Rollback na conclusão de inscrição, autodeclaração, recusa e reenvio de comprovantes e envio e reenvio de propostas. Verifica consultas quando a edição ou o protocolo da proposta está ausente. |
| [Avaliações](test_transacoes_avaliacao.py) | Critérios duplicados na API e após a validação do schema, envio científico sem rascunho, rubrica legada de outra edição, configuração técnica ausente e rollback de notas e designações. |
| [Contratos do backend](test_contratos_pendentes.py) | Ajuda do CLI, conferência e leitura sem trava de comprovantes, notificação interna de chat sem atribuição, criação de usuário com falha de integridade, listagem global para DEV e atualização de organização. |
| [Mentores](test_mentores.py) | E-mail equivalente preserva o convite, alteração de endereço exige indicar a edição e mentor legado sem capacidade pode reutilizar o convite após regularização. |

### Cobertura dos serviços da segunda rodada

| Serviço | Linhas antes | Linhas depois | Ramificações antes | Ramificações depois |
|---|---:|---:|---:|---:|
| Mentoria | 299/311 | **311/311** | 108/120 | **120/120** |
| Designação de projetos finais | 220/234 | **234/234** | 76/82 | **82/82** |
| Feedbacks da mentoria | 134/138 | 137/138 | 53/56 | 55/56 |

## Falhas reproduzidas

> **Atualização de 16/12/2026 (BE-S7-14).** As duas falhas foram corrigidas e os testes não usam mais
> `xfail`. O texto abaixo é o registro da revisão de 14/12.

- Um `POST /admin/hackathons/{id}/finalistas` com agenda válida falha ao gravar
  `apresentacao_em`. O serviço remove o fuso antes de entregar o valor ao SQLModel 0.0.48.
  A seleção é revertida antes de gravar os avisos. As consultas pós-seleção e a repetição de uma
  decisão existente são verificadas com registros preparados no PostgreSQL.
- Um `POST /admin/hackathons/{id}/solicitacoes-dados/{id}/responder` válido falha
  ao gravar um horário sem fuso no evento de resposta. O pedido permanece aberto e
  o histórico inicial é preservado. A consulta e a reabertura de pedidos respondidos
  são verificadas com um evento preparado no PostgreSQL.

Os dois testes de regressão usam `xfail(strict=True)` e confirmam a mensagem do
SQLModel. A criação bem-sucedida da seleção, o envio atômico dos avisos e a gravação
da resposta LGPD continuam pendentes de correção no backend.

## O que ainda falta cobrir

- O sucesso da seleção de finalistas e da resposta LGPD depende das correções de fuso
  descritas acima. A seleção ainda precisa exercitar a confirmação dos avisos e a
  concorrência entre decisões inéditas.
- As guardas defensivas restantes protegem invariantes já garantidas fora do ponto de
  execução. A consulta de finalistas filtra os projetos classificados. O PostgreSQL
  vincula a avaliação técnica à rubrica publicada de projeto final da mesma edição e
  admite uma rubrica por fase. A recomendação científica aceita aprovação e reprovação.
  Em feedbacks, o rollback remove da sessão o objeto que acabou de ser inserido.

### Linhas e ramificações pendentes por arquivo

As linhas correspondem ao backend de `d4765a9`. Cada par indica a transição de uma
ramificação ainda sem execução. Um destino negativo representa a saída de uma função.

| Arquivo | Linhas pendentes | Ramificações pendentes | Linhas | Transições |
|---|---:|---:|---|---|
| `app/services/finalista.py` | 13 | 5 | 167, 221–224, 236–237, 253–258 | 166→167, 222→223, 222→253, 236→222, 236→237 |
| `app/services/dados_pessoais.py` | 3 | 0 | 266–268 | — |
| `app/services/avaliacao_tecnica.py` | 1 | 1 | 179 | 178→179 |
| `app/services/feedback_mentoria.py` | 1 | 1 | 222 | 221→222 |
| `app/services/resultado.py` | 0 | 1 | — | 151→138 |

## Como reproduzir a medição local

Com as dependências do projeto e um PostgreSQL exclusivo para testes, configure as
variáveis de teste da mesma forma que o CI, use UTC na sessão do banco e aplique as
migrations a uma base com sufixo `_test`.

```powershell
poetry run coverage run -m pytest
poetry run coverage report -m
```
