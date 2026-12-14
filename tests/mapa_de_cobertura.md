# Mapa de cobertura da suíte

Revisão de 14 de dezembro de 2026 sobre a `main` no commit `d4765a9`.
A coleta da base identificou 2.969 casos, dos quais 652 são unitários. A linha de base
vem dos nove arquivos de cobertura da [execução aprovada no CI](https://github.com/Hackathon-UFPA/hackathon_backend/actions/runs/48434006805).
A segunda medição reúne esses dados com os testes novos executados localmente com
Python 3.13, PostgreSQL 18.1 em UTC e as 40 migrations aplicadas pelo Flyway.
Dos 56 novos casos, 54 passaram e dois registraram as falhas esperadas descritas abaixo.
O Coverage.py mede o código de `app`. Os testes de integração também exercitam
restrições SQL das migrations, que ficam fora dessas métricas.

| Métrica | Na main | Com os testes novos | Pendências |
|---|---:|---:|---:|
| Linhas executáveis | 11066/11435 (96,77%) | 11319/11435 (98,99%) | 116 |
| Ramificações | 1683/1850 (90,97%) | 1787/1850 (96,59%) | 63 |
| Total combinado | 12749/13285 (95,97%) | 13106/13285 (98,65%) | 179 |

## Cenários acrescentados

| Fluxo | Cenários exercitados |
|---|---|
| [Seleção de finalistas](test_finalistas.py) | Exigência da homologação, posições oficiais, validações da agenda e das trilhas, repetição com ordenação e fuso equivalentes, permissões por equipe e organização, visibilidade da posição, vínculos no banco e rollback da seleção. |
| [Dados pessoais](test_dados_pessoais.py) | Exportação do próprio titular, acesso de conta pendente, vínculos por edição, protocolo idempotente em concorrência, paginação, histórico imutável e rollback. Os testes também verificam o cabeçalho de cache no login, no perfil e nas rotas de dados pessoais. |
| [Mentoria, designações e propostas](test_lacunas_fluxos.py) | Prazos e elegibilidade de entregas, substituição de avaliador antes de iniciar a avaliação, preservação de designação já avaliada, rollback de substituição, colisão no número de versão de proposta e consultas com listas vazias. |
| [Rollback de operações](test_rollback_fluxos.py) | Distribuição científica e técnica, publicação de rubrica, aprovação de comprovante e colisão de comprovante no reenvio. |

## Falhas reproduzidas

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

- Exercitar o caminho de sucesso de finalistas e LGPD assim que os dois erros de fuso
  forem corrigidos. Validar notificações e concorrência entre decisões inéditas.
- Ampliar os testes de rollback em redistribuição, edição de hackathon, inscrição,
  autodeclaração e reenvio de proposta após uma falha inesperada.
- Completar os cenários de restrições concorrentes da mentoria e de feedbacks.
- Verificar a alcançabilidade de guardas duplicadas. Por exemplo, o controlador de
  resultados já filtra projetos classificados, e o enum de recomendação da avaliação
  científica contém apenas aprovação e reprovação.

### Linhas e ramificações pendentes por arquivo

As linhas correspondem ao backend de `d4765a9`. Cada par indica a transição de uma
ramificação ainda sem execução. Um destino negativo representa a saída de uma função.

| Arquivo | Linhas pendentes | Ramificações pendentes | Linhas | Transições |
|---|---:|---:|---|---|
| `app/services/mentoria.py` | 12 | 12 | 105–106, 115, 117, 121, 123, 239, 242, 245, 352, 442, 549 | 104→105, 114→115, 116→117, 120→121, 122→123, 209→214, 238→239, 241→242, 244→245, 351→352, 441→442, 548→549 |
| `app/services/designacao_projeto_final.py` | 14 | 6 | 91, 131–132, 161, 261–262, 279, 324–325, 367, 401–402, 412, 452 | 90→91, 160→161, 278→279, 366→367, 411→412, 451→452 |
| `app/services/finalista.py` | 13 | 5 | 167, 221–224, 236–237, 253–258 | 166→167, 222→223, 222→253, 236→222, 236→237 |
| `app/services/rubrica.py` | 9 | 4 | 70–72, 104, 137–138, 154, 171–172 | 70→71, 70→72, 103→104, 153→154 |
| `app/services/hackathon.py` | 10 | 2 | 85, 106–111, 126, 146–147 | 83→85, 125→126 |
| `app/services/tema.py` | 8 | 3 | 40–42, 56–58, 119–120 | 38→40, 40→41, 40→42 |
| `app/services/avaliacao_tecnica.py` | 6 | 4 | 67, 146, 155, 179, 237–238 | 66→67, 145→146, 154→155, 178→179 |
| `app/services/submissao.py` | 6 | 4 | 120, 183, 226, 258–259, 319 | 118→120, 182→183, 224→226, 318→319 |
| `app/services/avaliacao.py` | 5 | 3 | 61, 145, 149, 181–182 | 60→61, 144→145, 148→149 |
| `app/services/feedback_mentoria.py` | 4 | 3 | 72–73, 222, 231 | 221→222, 226→231, 229→231 |
| `app/services/inscricao.py` | 4 | 2 | 52, 77, 187–188 | 51→52, 76→77 |
| `app/schemas/comprovante_vinculo.py` | 3 | 2 | 34–36 | 34→35, 34→36 |
| `app/services/comprovante_vinculo.py` | 4 | 1 | 135–137, 197 | 195→197 |
| `app/services/designacao_avaliacao.py` | 5 | 0 | 79–81, 198–199 | — |
| `app/services/mentor.py` | 2 | 3 | 105, 165 | 103→115, 104→105, 164→165 |
| `app/services/organizacao.py` | 2 | 2 | 29, 31 | 28→29, 30→31 |
| `app/controllers/usuario.py` | 1 | 2 | 32 | 30→32, 85→87 |
| `app/services/autodeclaracao.py` | 3 | 0 | 68–70 | — |
| `app/services/dados_pessoais.py` | 3 | 0 | 266–268 | — |
| `app/controllers/comprovante_vinculo.py` | 0 | 2 | — | 25→27, 81→83 |
| `app/scripts/criar_usuario.py` | 1 | 1 | 76 | 75→76 |
| `app/schemas/tema.py` | 1 | 0 | 50 | — |
| `app/services/chat_mentoria.py` | 0 | 1 | — | 126→128 |
| `app/services/resultado.py` | 0 | 1 | — | 151→138 |

## Como reproduzir a medição local

Com as dependências do projeto e um PostgreSQL exclusivo para testes, configure as
variáveis de teste da mesma forma que o CI, use UTC na sessão do banco e aplique as
migrations a uma base com sufixo `_test`.

```powershell
poetry run coverage run -m pytest
poetry run coverage report -m
```
