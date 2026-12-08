# Análise e documentação da suíte de testes do Hackathon Backend

**Versão:** 1.0  
**Data do registro:** 26 de novembro de 2026  
**Escopo:** testes automatizados existentes no repositório e os novos testes de submissão final.

## Atualização de 4 de dezembro de 2026

O catálogo abaixo preserva o registro de 26 de novembro. A revisão atual já inclui testes de chat,
versionamento da submissão final, avaliações técnicas e resultado final. A proteção de projetos com
avaliação técnica iniciada já está implementada. A suíte cobre o bloqueio de redistribuição e a
preservação de designações vigentes.

| Área | Cenários acrescentados |
|---|---|
| Submissão final | Consulta e PDF para integrantes, gestores, DEV e mentor vigente. Bloqueio para antigo mentor e avaliador técnico sem designação. Consulta antes do primeiro envio e reenvio prematuro. Rollback após a gravação da primeira versão ou de uma nova versão, com repetição segura da requisição. |
| Proposta | Rollback de uma edição do rascunho depois do `flush`, com falha de integridade ou exceção inesperada. |
| Chat | Concorrência entre equipes pela mesma chave de idempotência, rollback de envio e recuperação após violação da chave. Revogação do acesso do mentor substituído durante o envio, privacidade de edição em rascunho e envio sem outros destinatários. |
| Calendário e entregas | Ordem dos marcos, unicidade e posição final, paginação, acesso por elegibilidade ou atribuição e preservação do prazo original após prorrogação. |
| Avaliação técnica | Consulta e download da submissão final após redistribuição, com acesso para o novo avaliador e revogação para o anterior. |
| Operação | Escoamento de lotes cheios, retorno após erro, desligamento e cancelamento do worker, resposta do `/health` com banco indisponível e tratamento de erros do CLI de cadastro. |

### Comparação nos fluxos priorizados

A medição inicial executou 138 casos existentes de chat, submissão final, versionamento e saúde.
A segunda medição combina esses resultados com os 27 novos casos. A cobertura abaixo compara
os mesmos módulos do backend nas duas medições.

| Módulo | Linhas antes | Linhas depois | Ramificações antes | Ramificações depois |
|---|---:|---:|---:|---:|
| Serviço de chat | 92,75% | 100,00% | 86,36% | 97,73% |
| Serviço de mentoria e submissão final | 59,49% | 92,28% | 40,00% | 80,00% |
| Rotas de mentoria e submissão final | 87,01% | 100,00% | 100,00% | 100,00% |
| Worker de e-mail | 35,00% | 100,00% | 0,00% | 100,00% |
| Ciclo de vida do aplicativo | 77,27% | 100,00% | 50,00% | 100,00% |

### Resultado da suíte completa

Todos os **2.914 casos coletados** passaram nas execuções locais consolidadas. Foi usado
PostgreSQL 18.1 em bancos isolados. Quatro testes que consultam o histórico de migrations passaram
em uma execução separada, após o Flyway aplicar e validar as 38 migrations em um banco vazio.
As verificações `ruff check .` e `ruff format --check .` passaram.

| Métrica de `app` | Exercitadas | Total | Cobertura |
|---|---:|---:|---:|
| Linhas executáveis | 10.625 | 10.842 | **98,00%** |
| Ramificações | 1.641 | 1.762 | **93,13%** |

Nessa rodada, o percentual combinado exibido pelo Coverage.py foi **97,32%**. Ficaram 217 linhas
e 121 ramificações por exercitar. Os módulos com mais linhas descobertas eram
`app/services/designacao_projeto_final.py` (22), `app/services/mentoria.py` (18) e
`app/schemas/artefato.py` (17).

### Segunda rodada de testes de equipes, convites e mentoria

O commit `eeeeff3` acrescentou **23 cenários** aos testes de equipes, convites e atribuição de
mentores. Os **531 casos das suítes relacionadas** passaram com PostgreSQL isolado. O lint e a
verificação de formatação do Ruff também passaram.

| Área | Cenários acrescentados |
|---|---|
| Equipes e membros | Recuperação de criação concorrente pela chave de idempotência, rollback de edição e de substituição da composição, preservação de membros legados e resposta quando a edição da equipe não é encontrada. |
| Convites | Colisão de token sem gravação parcial, rollback de aceite junto com vínculo, termos e notificação, cancelamento de convite inexistente e consulta sem trava quando outra transação bloqueia a linha. |
| Atribuição de mentores | Rollback de substituição com preservação da atribuição anterior, histórico de vínculos encerrados e isolamento de falhas ao marcar avisos da mentoria como lidos. |

Os nove módulos medidos nesses fluxos chegaram a **100% de linhas e ramificações**. A cobertura
abaixo combina a rodada de 531 casos com os dados da execução da suíte completa registrada acima.

| Métrica de `app` | Exercitadas | Total | Antes | Depois |
|---|---:|---:|---:|---:|
| Linhas executáveis | 10.668 | 10.842 | 98,00% | **98,40%** |
| Ramificações | 1.668 | 1.762 | 93,13% | **94,67%** |

O percentual combinado é **97,87%**. Restam 174 linhas e 94 ramificações por exercitar.

### Como medir a cobertura

Com o PostgreSQL exclusivo de testes criado e migrado, rode a suíte com a dependência de
desenvolvimento `coverage` instalada. O `pyproject.toml` limita a medição a `app` e coleta linhas
e ramificações. A análise de restrições das migrations SQL é feita pelos testes de integração.

```powershell
poetry run coverage run -m pytest
poetry run coverage report -m
poetry run coverage html
```

No Docker, os comandos equivalentes começam com `docker compose exec app coverage`. O CI combina
os dados do job unitário e dos oito grupos de integração. O resumo fica no job **Cobertura de
linhas e ramificações** e o HTML fica no artefato `coverage-report`.

## Mapa de cobertura da main no commit `71761b9`

O CI de 4 de dezembro de 2026 aprovou **2.937 casos**, sendo 622 unitários e 2.315 de integração
em oito grupos. A coleta local encontrou **78 arquivos** `test_*.py` e os mesmos 2.937 casos.
Os **622 casos unitários** também passaram na execução local.
A medição combina os nove conjuntos de dados do CI e segue o escopo `app` definido no
`pyproject.toml`. [Execução do CI](https://github.com/Hackathon-UFPA/hackathon_backend/actions/runs/47411736540).

| Métrica | Exercitadas | Total | Cobertura | Faltam |
|---|---:|---:|---:|---:|
| Linhas executáveis | 10.668 | 10.842 | 98,40% | **174** |
| Ramificações | 1.668 | 1.762 | 94,67% | **94** |
| Total combinado | 12.336 | 12.604 | 97,87% | **268** |

Há lacunas em **42 dos 255 arquivos medidos**. Os serviços de designação técnica e mentoria,
juntos, concentram **32 das 94 ramificações** que faltam. Os testes de integração continuam
verificando as migrations SQL, que ficam fora do percentual de `app`.

### Cobertura após os novos testes

A branch `test/lacunas-cobertura` acrescentou 30 casos unitários. Os **652 unitários** passaram
localmente. A medição abaixo combina essa execução com os oito grupos de integração do CI
da `main` no commit `71761b9`.

| Área | Arquivos | Linhas | Ramificações |
|---|---:|---:|---:|
| Termos, regulamento, FAQ e tokens | 17 | 876/876 | 112/112 |
| Notas e resultados | 20 | 1.026/1.026 | 157/158 |
| E-mails e notificações | 19 | 801/801 | 144/144 |
| Artefatos e tratamento de erros | 5 | 58/58 | 6/6 |

Termos, e-mails e artefatos atingiram **100% de linhas e ramificações**. Notas e resultados
atingiu **100% de linhas e 99,37% de ramificações**. A transição restante é a saída do `elif`
quando a recomendação difere de aprovação e reprovação. O enum do banco só admite essas
duas opções, ambas exercitadas pelos testes. No conjunto de `app`, a cobertura combinada
ficou em **98,32%**, com 133 linhas e 79 ramificações pendentes.

### Complemento ao catálogo de testes

Estes 11 arquivos da suíte atual ainda não aparecem no índice nominal histórico.

| Arquivos em `tests/` | Fluxo exercitado |
|---|---|
| `test_avaliacao_tecnica.py`, `test_consolidacao_classificacao_tecnica.py` | Avaliação do projeto final, designação vigente, notas e consolidação da classificação. |
| `test_calendario_mentoria.py`, `test_chat_mentoria.py`, `test_notificacoes_mentoria.py` | Marcos, acesso ao calendário, chat, histórico e notificações da mentoria. |
| `test_versoes_submissao_final.py`, `test_migration_versoes_submissao_final.py` | Versionamento, acesso ao PDF, rollback e migração das submissões finais. |
| `test_nota_final.py`, `test_nota_final_calculo.py`, `test_resultado_final.py` | Pesos, cálculo, visibilidade e homologação do resultado final. |
| `test_worker_email.py` | Processamento em lotes, recuperação após falha e encerramento do worker. |

### Cenários prioritários para novos testes

| Área | Onde ampliar | Cenários a exercitar |
|---|---|---|
| Designações e avaliações | `test_designacao_projetos_finais.py`, `test_avaliacao_tecnica.py`, `test_avaliacao_designacoes.py`, `test_avaliacao_cientifica.py` | Exercitar uma designação cujo avaliador perdeu a elegibilidade antes do início da avaliação e outra cuja avaliação já começou. Confirmar a substituição da primeira e a preservação da segunda. Cobrir substituto inelegível ou impedido, projeto ou designação inexistente e critérios repetidos. Exercitar rollback de distribuir, redistribuir e substituir. |
| Mentoria, entregas e chat | `test_calendario_mentoria.py`, `test_submissao_final.py`, `test_versoes_submissao_final.py`, `test_chat_mentoria.py`, `test_feedbacks_mentoria.py` | Testar prazo posterior ao fim da edição, alteração válida do prazo final antes da avaliação, calendário para participante sem equipe e envio parcial antes do início, sem treinamento concluído, por equipe inelegível ou para marco final. Exercitar a recuperação de colisões no feedback e o envio de mensagem de participante quando ainda não há mentor atribuído. |
| Propostas, rubricas, temas e resultados | `test_submissoes.py`, `test_versionamento_proposta.py`, `test_rubrica.py`, `test_temas.py`, `test_resultado.py`, `test_nota_final.py`, `test_resultado_final.py` | Simular falha após o `flush` ou no `commit` durante envio, reenvio, publicação de rubrica e homologação. Verificar rollback e preservação de versões e notas anteriores. Cobrir colisão no número da versão, exclusão de tema referenciado e o caso de designação para proposta fora da lista de propostas enviadas, se admitido pelos dados legados. |
| Comprovantes, inscrições e edição | `test_comprovantes.py`, `test_autodeclaracao.py`, `test_inscricao_service.py`, `test_hackathons_admin.py` | Cobrir colisão de comprovante ativo no reenvio, falhas ao aprovar ou recusar, rollback da autodeclaração e da inscrição, e bloqueio ao alterar a quantidade de avaliadores de edição encerrada. Usar o banco de testes para confirmar a ausência de gravações parciais. |
| E-mail, termos e utilitários | `test_email_api.py`, `test_email_envio.py`, `test_email_provedores.py`, `test_token_usuario.py`, `test_conteudo_institucional.py`, `test_criar_usuario.py` | Exercitar acesso do DEV à administração de e-mails, falha inesperada no envio de convite de mentor sem persistir o conteúdo no erro nem no log, erro SMTP com código e sem texto, reordenação de FAQ sem mudança e consultas sem trava onde esse contrato for útil. Rodar `python -m app.scripts.criar_usuario --help` em subprocesso para verificar o ponto de entrada do CLI. |
| Consultas com entrada vazia e validações pequenas | Testes unitários dos controladores e schemas correspondentes | Passar lista vazia às consultas de avaliações, designações e notificações e conferir que retornam vazio ou zero sem consultar o banco. Exercitar deduplicação de ODS na edição de tema, termo sem conteúdo e URL, e atualização de organização com site preenchido ou campos obrigatórios nulos. |

Há trechos que pedem revisão de alcançabilidade antes de escrever testes. No commit medido,
`app/schemas/artefato.py` e `app/exceptions/genericos.py` somam 22 linhas sem referências no
repositório. `ComprovanteVinculoUpdate` e `instancia_nao_encontrada` também aparecem apenas nas
respectivas definições. Vale confirmar se fazem parte de algum contrato mantido antes de adicionar
cobertura direta ou remover código. Em `app/services/resultado.py:151`, a transição `151→138`
pressupõe uma recomendação diferente de aprovação e reprovação, embora a validação descarte
`None` e o enum só tenha esses dois valores. A condição explícita evita contar uma eventual
nova opção do enum como reprovação. Guardas de registros ausentes exigem a mesma conferência quando
a consulta anterior ou uma chave estrangeira já garante o registro.

### Linhas e ramificações pendentes por arquivo

Os números de linha se referem ao commit `71761b9`. Cada `A→B` indica uma transição
da linha A para a linha B que a suíte não percorreu. Um teste pode cobrir várias linhas
e ramificações da lista. Para verificar a meta, execute a suíte com a configuração de cobertura
do projeto e confira `coverage report --fail-under=100` depois de consolidar os resultados.

| Arquivo | Linhas | Ramificações | Linhas pendentes | Transições pendentes |
|---|---:|---:|---|---|
| `app/controllers/avaliacao_tecnica.py` | 1 | 1 | 26 | 25→26 |
| `app/controllers/comprovante_vinculo.py` | 0 | 2 | — | 25→27, 81→83 |
| `app/controllers/designacao_avaliacao.py` | 2 | 2 | 97, 104 | 96→97, 103→104 |
| `app/controllers/designacao_projeto_final.py` | 2 | 2 | 105, 160 | 104→105, 159→160 |
| `app/controllers/nota_final.py` | 1 | 1 | 167 | 166→167 |
| `app/controllers/notificacao.py` | 1 | 1 | 33 | 32→33 |
| `app/controllers/termo.py` | 0 | 1 | — | 46→48 |
| `app/controllers/token_usuario.py` | 0 | 1 | — | 30→32 |
| `app/controllers/usuario.py` | 1 | 2 | 32 | 30→32, 85→87 |
| `app/exceptions/db.py` | 2 | 1 | 9, 30 | 25→30 |
| `app/exceptions/genericos.py` | 5 | 0 | 1, 4-5, 8-9 | — |
| `app/exceptions/projeto_final.py` | 1 | 0 | 41 | — |
| `app/integrations/email.py` | 0 | 1 | — | 95→97 |
| `app/schemas/artefato.py` | 17 | 0 | 1-2, 4, 6, 9-13, 16-19, 22-24, 26 | — |
| `app/schemas/comprovante_vinculo.py` | 3 | 2 | 34-36 | 34→35, 34→36 |
| `app/schemas/tema.py` | 1 | 0 | 50 | — |
| `app/schemas/termo.py` | 1 | 1 | 21 | 20→21 |
| `app/scripts/criar_usuario.py` | 1 | 1 | 76 | 75→76 |
| `app/services/autodeclaracao.py` | 3 | 0 | 68-70 | — |
| `app/services/avaliacao.py` | 5 | 3 | 61, 145, 149, 181-182 | 60→61, 144→145, 148→149 |
| `app/services/avaliacao_tecnica.py` | 6 | 4 | 67, 146, 155, 179, 237-238 | 66→67, 145→146, 154→155, 178→179 |
| `app/services/chat_mentoria.py` | 0 | 1 | — | 126→128 |
| `app/services/comprovante_vinculo.py` | 11 | 2 | 113-115, 135-137, 192-193, 195-197 | 195→196, 195→197 |
| `app/services/conteudo.py` | 0 | 1 | — | 212→216 |
| `app/services/designacao_avaliacao.py` | 7 | 0 | 79-81, 141-142, 198-199 | — |
| `app/services/designacao_projeto_final.py` | 22 | 13 | 91, 131-132, 161, 166-167, 200, 205-206, 261-262, 279, 284, 301, 303, 324-325, 367, 401-402, 412, 452 | 90→91, 160→161, 163→166, 166→158, 166→167, 199→200, 278→279, 283→284, 300→301, 302→303, 366→367, 411→412, 451→452 |
| `app/services/email.py` | 1 | 1 | 111 | 110→111 |
| `app/services/email_envio.py` | 0 | 1 | — | 106→109 |
| `app/services/feedback_mentoria.py` | 4 | 3 | 72-73, 222, 231 | 221→222, 226→231, 229→231 |
| `app/services/hackathon.py` | 10 | 2 | 85, 106-111, 126, 146-147 | 83→85, 125→126 |
| `app/services/inscricao.py` | 4 | 2 | 52, 77, 187-188 | 51→52, 76→77 |
| `app/services/mentor.py` | 2 | 3 | 105, 165 | 103→115, 104→105, 164→165 |
| `app/services/mentoria.py` | 18 | 19 | 76, 105-106, 115, 117, 121, 123, 214, 239, 242, 245, 256, 264, 275, 279, 352, 442, 549 | 75→76, 104→105, 114→115, 116→117, 120→121, 122→123, 164→166, 209→214, 211→214, 238→239, 241→242, 244→245, 251→256, 263→264, 274→275, 278→279, 351→352, 441→442, 548→549 |
| `app/services/nota_final.py` | 5 | 1 | 301-302, 362, 376-377 | 361→362 |
| `app/services/organizacao.py` | 2 | 2 | 29, 31 | 28→29, 30→31 |
| `app/services/regulamento.py` | 1 | 1 | 35 | 31→35 |
| `app/services/resultado.py` | 3 | 2 | 141, 353-354 | 140→141, 151→138 |
| `app/services/resultado_final.py` | 3 | 1 | 260, 293-294 | 259→260 |
| `app/services/rubrica.py` | 9 | 4 | 70-72, 104, 137-138, 154, 171-172 | 70→71, 70→72, 103→104, 153→154 |
| `app/services/submissao.py` | 10 | 5 | 120, 183, 224-226, 258-259, 302-303, 319 | 118→120, 182→183, 224→225, 224→226, 318→319 |
| `app/services/tema.py` | 8 | 3 | 40-42, 56-58, 119-120 | 38→40, 40→41, 40→42 |
| `app/services/termo.py` | 1 | 1 | 45 | 44→45 |

## 1. Objetivo e escopo

Este documento registra a organização e a finalidade dos testes automatizados do backend, identifica os testes adicionados para submissão final, registra a execução completa informada pela equipe e recomenda ações de qualidade para o time de desenvolvimento.

A documentação dos arquivos originais foi elaborada por inspeção dos módulos `tests/test_*.py`, seus nomes de funções, fixtures e assertions. O catálogo descreve o escopo por arquivo; não equivale a uma auditoria formal de cobertura de linhas/branches nem garante que toda regra de negócio esteja coberta.

## 2. Resumo quantitativo

| Indicador | Antes | Depois |
|---|---:|---:|
| Arquivos `test_*.py` | 66 | 67 |
| Funções definidas com prefixo `test_` | 1,332 | 1,359 |
| Funções acrescentadas | — | 27 |
| Funções unitárias novas (`@pytest.mark.unit`) | — | 16 |
| Funções de integração novas (sem marca `unit`) | — | 11 |

> **Importante:** o número de funções `test_*` não é o mesmo que a quantidade de casos coletados pelo Pytest. Testes parametrizados executam múltiplas variações de uma única função. A execução completa reportada pela equipe coletou e aprovou 2.615 casos.

## 3. Arquitetura e estratégia de teste

O backend usa FastAPI e SQLModel assíncrono, PostgreSQL 17, migrations Flyway, Python 3.13, Poetry, Docker Compose, pytest e Ruff. Os testes ficam em `tests/`; a configuração do Pytest usa `testpaths = ["tests"]` e define a marca `unit` para testes isolados, sem PostgreSQL ou serviços externos.

| Área do sistema | Foco de validação recomendado |
|---|---|
| `views/` | Contrato HTTP, parâmetros, status codes, dependências e respostas da API.
| `schemas/` | Tipos, formatos, campos obrigatórios, limites e rejeição de entradas inválidas.
| `services/` | Regras de negócio, autorização contextual, transações, concorrência e rollback.
| `controllers/` | Consultas, filtros, bloqueios, ordenação e persistência.
| `models/` e `migrations/` | Constraints, relacionamentos, enums, índices e compatibilidade do schema.
| `security/` | Autenticação, autorização e isolamento entre usuários, equipes, edições e organizações.
| `validations/` | Dados externos, URLs, arquivos e limites de tamanho/formato.
| `jobs/` e `utils/lifespan.py` | Worker assíncrono, retentativas, parada e encerramento ordenado.

### Convenções observadas

- `pytest -m unit`: executa funções marcadas como unitárias.
- `pytest -m "not unit"`: executa os testes não marcados como unitários; o CI os agrupa como integração e os executa com PostgreSQL.
- `pytest`: executa toda a suíte, conforme o alvo `make test` do `Makefile`.
- `make lint`: executa `ruff check .` e `ruff format --check .`.

O workflow `.github/workflows/ci.yml` prevê jobs separados para lint, testes unitários e testes não unitários distribuídos em oito grupos com PostgreSQL 17. Ele é disparado em `push` para `main`/`dev` e em pull requests.

## 4. Catálogo de todos os arquivos de teste

A tabela abaixo cataloga os 66 arquivos originais. A quantidade ao lado do nome corresponde a definições de funções `test_*` encontradas no arquivo, não a casos parametrizados coletados.

### 1. Banco, configuração e conteúdo da plataforma

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_banco_de_teste.py` | 2 | Confirma que a aplicação e os testes usam o banco de testes próprio e apontam para a mesma base de teste. |
| `test_migrations.py` | 38 | Confere migrations aplicadas, enums, modelos ORM, padrões do banco e constraints/relacionamentos. |
| `test_health.py` | 1 | Verifica o endpoint de saúde da API. |
| `test_conteudo_institucional.py` | 73 | Testa permissões e operações do conteúdo institucional: regulamento, versões, FAQ, cronograma, apoiadores e agenda/treinamento. |
| `test_edital_schemas.py` | 13 | Valida campos e regras dos schemas de hackathon/edital, limites positivos, atualizações parciais e normalização de temas/ODS. |
| `test_hackathon.py` | 3 | Testa seleção de edição, compatibilidade temporal/fuso e tratamento de seleção ambígua. |
| `test_hackathons_admin.py` | 18 | Testa cadastro e edição administrativa de hackathons, datas, períodos, permissões e validações. |
| `test_edicao_participante.py` | 3 | Verifica seleção/consulta de edição pelo participante, autorização e respostas que não revelem informações indevidas. |
| `test_organizacao_security.py` | 4 | Testa validação de organização proprietária da edição/recurso e isolamento de mentores entre organizações. |
| `test_organizacoes.py` | 15 | Verifica vínculo entre hackathons e organizações, painéis/vitrines filtrados e permissões de organizadores/DEV. |

### 2. Identidade, autenticação, sessão e gestão de usuários

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_auth.py` | 26 | Testa cadastro de participantes/organizações, login, normalização de e-mail, estados da conta, respostas genéricas e bloqueio por tentativas. |
| `test_auth_schemas.py` | 14 | Valida schemas de cadastro/login: campos obrigatórios, limites de texto/senha, perfis e links de comprovantes. |
| `test_auth_service.py` | 12 | Verifica regras de serviço para cadastro/login, persistência transacional, bloqueios, histórico de tentativas e confirmação de senha. |
| `test_criar_usuario.py` | 5 | Testa criação administrativa de usuários, senha, e-mail duplicado e limites para ativação de mentor. |
| `test_dependencias.py` | 12 | Testa dependências de autenticação e usuário atual: token ausente/inválido, conta pendente/inativa e consulta ao banco. |
| `test_gestao_usuarios.py` | 37 | Testa rotas e permissões de gestão de contas por perfil, incluindo separação entre organizador, comitês, mentor e DEV. |
| `test_perfil_senha.py` | 51 | Testa consulta/edição de perfil, campos permitidos, alteração/validação de senha e controle de sessão. |
| `test_perfil_service.py` | 12 | Testa regras de serviço de edição de perfil, campos reservados, papel de mentor e revalidação de conta/sessão. |
| `test_permissoes.py` | 28 | Testa identidade do usuário autenticado, login/consulta e respostas para token ausente/inválido ou conta não autorizada. |
| `test_recuperacao_senha_service.py` | 4 | Testa solicitação e redefinição de senha, emissão/consumo de token, e-mail, rollback e revogação de sessões. |
| `test_senha.py` | 7 | Testa força de senha e armazenamento seguro por hash, incluindo verificação de senha correta/incorreta. |
| `test_token.py` | 12 | Testa conteúdo, assinatura, expiração, adulteração, versão de sessão e tempo restante de tokens. |
| `test_token_usuario.py` | 4 | Testa tokens de uso único do usuário, finalidade, invalidação anterior, concorrência/trava e falhas sem persistência. |

### 3. Equipes, integrantes, convites e composição

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_cadastro_equipe_integrantes.py` | 27 | Testa cadastro de equipe com integrantes com/sem conta, convites, cadastro via link, comprovantes e idempotência. |
| `test_cadastro_por_hackathon.py` | 22 | Testa cadastro explicitamente vinculado a uma edição, evitando fallback ambíguo e validando status/períodos. |
| `test_cadastro_profissional.py` | 4 | Testa cadastro de participante profissional, compatibilidade com estudante, campos específicos e falha transacional. |
| `test_categoria_equipe.py` | 12 | Testa categorias de equipe, tipos de integrantes, política padrão/restrita e composição normalizada. |
| `test_convites.py` | 46 | Testa criação, aceite, recusa e cancelamento de convites, termos, prazos, limites e permissões. |
| `test_convite_service.py` | 9 | Testa regras de serviço de convite: normalização de e-mail, capacidade da equipe, líder, privacidade e estados. |
| `test_equipes.py` | 28 | Testa criação de equipes, líder, permissões, limites, unicidade de vínculo e regras de composição. |
| `test_equipes_categoria.py` | 34 | Testa composição por categoria (estudantes/profissionais/mista), limites, substituições, categorias permitidas e validações. |
| `test_equipes_publicas.py` | 2 | Verifica que listagens públicas exibem apenas equipes homologadas e não expõem dados pessoais. |
| `test_membros_equipe.py` | 28 | Testa listagem e alteração de membros/funções, regras do líder, prazos e isolamento de equipes. |
| `test_reenvio_convite.py` | 32 | Testa renovação de links/tokens de convite, invalidação do anterior, validade, fila de e-mail e concorrência. |

### 4. Inscrição, autodeclaração, comprovantes e homologação

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_autodeclaracao.py` | 27 | Testa declaração de vínculo pelo próprio participante, comprovação por tipo, política da edição, homologação e privacidade documental. |
| `test_comprovantes.py` | 25 | Testa fila de comprovantes, filtros/paginação, conferência, decisões e acesso restrito aos documentos. |
| `test_homologacao_service.py` | 9 | Testa regras de homologação, requisitos individuais, comprovantes, termos e preparação sem gravação indevida. |
| `test_inscricao.py` | 33 | Testa conclusão de inscrição pelo líder, quantidade de integrantes, homologação, exceções de DEV e restrições de fluxo. |
| `test_inscricao_service.py` | 4 | Testa protocolo e conclusão da inscrição, impedimentos e rollback em falhas transacionais. |

### 5. Propostas, temas, links e rubricas

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_submissoes.py` | 26 | Testa criação/edição de rascunhos, autorização por vínculo, temas/ODS, concorrência, unicidade e imutabilidade após envio. |
| `test_envio_proposta.py` | 18 | Testa envio definitivo de proposta, protocolo, elegibilidade, prazo, homologação e consulta por integrantes. |
| `test_validacao_links.py` | 8 | Testa validação de links: HTTPS/host, credenciais, tamanho, caracteres de controle e links de imagem. |
| `test_validacao_submissao.py` | 6 | Testa campos obrigatórios, prazos, ODS, documentos opcionais e consolidação/ordenação das pendências. |
| `test_versionamento_proposta.py` | 24 | Testa reenvio e histórico de versões, protocolo, sequenciamento, e-mails, concorrência, prazos e bloqueios após avaliação/resultado. |
| `test_temas.py` | 21 | Testa cadastro, edição, ativação/desativação, exclusão, listagem e permissões de temas. |
| `test_temas_rubricas_comite.py` | 22 | Testa catálogo de temas, permissões do Comitê Científico, rubricas por fase e regras de publicação do projeto final. |
| `test_rubrica.py` | 24 | Testa normalização de critérios, critérios mínimos, pesos, prazos, publicação, imutabilidade e constraints da rubrica. |

### 6. Avaliação científica/técnica, designações e resultados

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_avaliacao_designacoes.py` | 45 | Testa quantidade de avaliadores, distribuição balanceada, redistribuição, elegibilidade, acesso e concorrência. |
| `test_avaliacao_cientifica.py` | 21 | Testa rascunho/envio de avaliação, notas, cálculo/arredondamento, autorização, imutabilidade, concorrência e rollback. |
| `test_designacao_projetos_finais.py` | 32 | Testa configuração e distribuição de avaliadores técnicos, impedimentos/conflitos, redistribuição, histórico e permissões. |
| `test_resultado.py` | 16 | Testa consolidação de notas, desempates, requisitos para homologação, auditoria, bloqueios e divulgação pública do resultado. |
| `test_resultado_service.py` | 5 | Testa regras de classificação e desempate, precisão/arredondamento e posição de propostas sem nota. |
| `test_somente_leitura.py` | 9 | Testa bloqueio de escrita após reprovação, manutenção da consulta e acesso ao próprio resultado/parecer. |

### 7. Mentores, atribuições e acompanhamento

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_mentores.py` | 44 | Testa cadastro, convite, ativação, termos, elegibilidade, desativação e permissões de mentores. |
| `test_atribuicoes_mentor.py` | 37 | Testa atribuição/substituição, capacidade, regras de equipe, histórico, notificações, isolamento e concorrência. |
| `test_feedbacks_mentoria.py` | 54 | Testa criação/consulta de feedbacks de mentoria, autoria, papéis, atribuição vigente e privacidade. |
| `test_painel_mentor.py` | 21 | Testa painel do mentor, agregação de progresso/pendências, filtros, paginação e estados sem calendário/equipe. |

### 8. E-mails e notificações

| Arquivo | Funções `test_*` | Escopo documentado |
|---|---:|---|
| `test_confirmacao_email_service.py` | 2 | Testa emissão de confirmação de e-mail e comportamento quando o enfileiramento falha. |
| `test_email_api.py` | 24 | Testa endpoints de gestão/consulta de e-mails, autenticação, perfis, filtros, paginação e reenvio/ações administrativas. |
| `test_email_envio.py` | 20 | Testa envio da outbox, retentativas/backoff, erros permanentes/temporários, reservas, expiração e processamento por lote. |
| `test_email_eventos.py` | 16 | Testa geração de e-mails em eventos do negócio (convites, inscrição, proposta, mentoria e mudanças de estado). |
| `test_email_fila.py` | 16 | Testa gravação na fila, idempotência por chave, destinatários, corpo preparado e estados pendentes. |
| `test_email_provedores.py` | 18 | Testa composição e envio SMTP, STARTTLS/SSL, validação de cabeçalhos e conteúdo da mensagem. |
| `test_email_templates.py` | 13 | Testa existência e renderização de templates texto/HTML, contexto, assunto, protocolo e escape de conteúdo. |
| `test_notificacao_service.py` | 5 | Testa composição/listagem de notificações, reutilização de pareceres e atomicidade em falhas de lote. |
| `test_notificacoes.py` | 49 | Testa criação, idempotência, leitura, contagem, privacidade e autorização das notificações in-app. |

## 5. Novos testes: submissão final

Foi adicionado `tests/test_submissao_final.py` com 27 funções: 16 unitárias e 11 de integração. As 16 funções unitárias possuem parametrizações que resultam em 49 cenários unitários segundo a coleta isolada anteriormente realizada. Os testes unitários simulam a comunicação com o GitHub; não dependem de chamadas reais à internet.

### 5.1 Testes unitários adicionados

| Função | Cenário verificado |
|---|---|
| `test_normaliza_url_de_repositorio` | Normalização de URL de repositório, espaços, barra final e sufixo `.git`.
| `test_recusa_url_que_nao_identifica_diretamente_um_repositorio` | Recusa protocolos/hosts/caminhos/fragmentos/query strings e credenciais inválidos ou que não identifiquem diretamente o repositório.
| `test_limites_de_tamanho_do_dono_e_repositorio` | Valida limites de tamanho dos componentes dono e repositório.
| `test_repositorio_publico_e_exato_e_aceito_sem_seguir_redirecionamentos` | Aceita repositório público exato e não segue redirecionamentos.
| `test_repositorio_inexistente_ou_redirecionado_e_recusado` | Recusa repositório inexistente e respostas de redirecionamento.
| `test_repositorio_privado_desabilitado_ou_com_nome_diferente_e_recusado` | Recusa repositório privado, desabilitado, com nome divergente ou resposta incompleta.
| `test_resposta_invalida_do_github_e_tratada_como_falha_temporaria` | Trata JSON/resposta inválida da API externa como falha temporária.
| `test_resposta_excessiva_do_github_e_interrompida` | Interrompe resposta do GitHub que excede o limite configurado.
| `test_falha_http_do_github_retorna_503` | Converte erros HTTP externos simulados em resposta temporária 503.
| `test_timeout_na_conexao_com_github_retorna_503` | Trata timeout na consulta ao GitHub como indisponibilidade temporária.
| `test_relatorio_exige_content_type_pdf` | Exige `Content-Type` PDF.
| `test_relatorio_pdf_valido_e_preservado_byte_a_byte` | Lê PDF por blocos e preserva os bytes recebidos.
| `test_relatorio_ilegivel_e_recusado` | Recusa arquivo vazio, conteúdo que não é PDF ou PDF estruturalmente inválido.
| `test_relatorio_pdf_criptografado_e_recusado` | Recusa PDF protegido por senha.
| `test_relatorio_pdf_sem_paginas_e_recusado` | Recusa PDF sem páginas.
| `test_limite_de_bytes_e_cumulativo_e_inclusivo` | Aceita arquivo exatamente no limite e recusa quando a soma dos blocos excede o limite.

### 5.2 Testes de integração adicionados

| Função | Cenário verificado |
|---|---|
| `test_api_registra_submissao_final_e_persiste_artefatos` | Envia submissão e verifica resposta, metadados e persistência de PDF/URL.
| `test_api_impede_uma_segunda_submissao_final` | Impede segunda submissão para a mesma equipe e verifica que não duplica o registro.
| `test_envios_concorrentes_nao_criam_duas_submissoes_finais` | Dispara duas requisições concorrentes e espera uma criação e um conflito.
| `test_api_nao_persiste_pdf_ilegivel_nem_consulta_github` | Garante que PDF ilegível não persiste dados nem aciona a validação externa.
| `test_api_recusa_content_type_incorreto_sem_gravar` | Recusa upload com tipo de conteúdo incorreto sem gravar.
| `test_api_recusa_url_que_nao_e_de_repositorio_direto` | Recusa URL que aponta para subcaminho/página e não para o repositório diretamente.
| `test_api_exige_marco_final_configurado` | Exige marco final configurado antes da submissão.
| `test_api_recusa_envio_apos_o_prazo_do_marco` | Recusa submissão após o prazo do marco.
| `test_api_exige_que_o_autor_seja_lider_da_equipe` | Exige que o usuário autenticado seja líder da equipe.
| `test_api_nao_aceita_equipe_com_proposta_reprovada` | Recusa submissão final de equipe cuja proposta foi reprovada.
| `test_api_download_de_relatorio_exige_acesso_e_retorna_cabecalhos_privados` | Permite download ao líder, bloqueia visitante não autorizado e verifica cabeçalhos de privacidade/segurança.

## 6. Resultado da execução reportada pela equipe

A equipe compartilhou a saída de uma execução completa no container da aplicação. O resumo exibido pelo Pytest foi:

| Métrica | Resultado |
|---|---:|
| Casos aprovados | **2.615 passed** |
| Falhas reportadas | **0** |
| Avisos (warnings) | **89** |
| Tempo | **784,12 s (13 min 04 s)** |

A equipe também executou `docker compose exec app ruff check .`, cujo resultado foi `All checks passed!`. Isso confirma o sucesso dessa verificação Ruff. O comando `ruff format --check .` não aparece no resultado compartilhado e, portanto, não é declarado como executado.

### 6.1 Interpretação dos resultados

- Os 2.615 casos coletados nessa execução passaram.
- Não houve falhas reportadas no resumo apresentado.
- Os 89 warnings não foram falhas de teste; indicam APIs/estilos de uso que merecem manutenção.
- O resultado não prova ausência total de defeitos: cobre os comportamentos representados pelos testes existentes.
- Não foi fornecido relatório de cobertura de linhas/branches; não se deve atribuir percentual de cobertura.

### 6.2 Avisos observados

| Tipo de aviso | Origem/contexto | Ação recomendada |
|---|---|---|
| `StarletteDeprecationWarning` sobre uso de `httpx` com `starlette.testclient` | Dependência de testes/Starlette | Avaliar migração recomendada para `httpx2`, validando compatibilidade das versões fixadas no Poetry antes da alteração.
| `StarletteDeprecationWarning` sobre `HTTP_422_UNPROCESSABLE_ENTITY` | Serviços e validações que constroem respostas HTTP 422 | Substituir pelo nome recomendado `HTTP_422_UNPROCESSABLE_CONTENT` após confirmar a versão mínima do Starlette/FastAPI suportada.
| `SADeprecationWarning` sobre expressão em `distinct()` | Consulta em `app/controllers/feedback_mentoria.py` | Atualizar a consulta para a API recomendada `postgresql.distinct_on` e validar equivalência da consulta no PostgreSQL.

## 7. Recomendações para o time de desenvolvimento

As recomendações desta seção registram o diagnóstico de 26 de novembro. Veja a atualização no início do documento para os itens já tratados.

| Prioridade | Ação recomendada | Motivação / critério de conclusão |
|---|---|---|
| Alta | Completar a matriz de autorização do download da submissão final. | O teste novo cobre líder autorizado e um visitante não autorizado. Ampliar para outros integrantes, mentor atual/anterior, gestor, comitês, usuário de outra equipe, edição ou organização, conforme a regra de negócio definida. Verificar também consulta de metadados, não apenas download do PDF.
| Alta | Testar atomicidade/rollback da submissão final sob falha no meio da operação. | Induzir falha depois de uma gravação/flush e antes da conclusão; confirmar que não sobra `EntregaMentoria`, `SubmissaoFinal` ou artefato parcialmente persistido. O teste atual cobre rejeição antes da persistência, não toda falha intermediária.
| Alta | Implementar e testar a consulta de avaliações técnicas iniciadas (BE-S6-10). | `app/services/designacao_projeto_final.py` contém `_projetos_com_avaliacao_iniciada()` retornando `set()` provisoriamente; `distribuir()`/`redistribuir()` dependem dessa consulta para preservar projetos cuja avaliação já começou. Implementar a consulta e criar testes de bloqueio de redistribuição, inclusive concorrentes, antes de liberar a avaliação técnica.
| Média | Cobrir o loop do worker de e-mail e o encerramento do lifespan. | Os testes de envio/outbox verificam `processar_lote`, retentativas, reservas e concorrência no processamento; não foi encontrado teste direto para `worker_de_email()` nem para o ciclo de criação/parada em `app/utils/lifespan.py`. Incluir lote cheio, espera, exceção, sinal de parada, timeout e shutdown.
| Média | Rodar e registrar também `ruff format --check .`. | O resultado compartilhado confirma `ruff check .`, mas não a verificação de formatação. O alvo `make lint` executa ambas; guardar o resultado dos dois comandos.
| Média | Adicionar relatório de cobertura de linhas e branches. | Configurar ferramenta de cobertura em ambiente de CI, definir metas graduais e priorizar branches de autorização, transações e validação de arquivos. Cobertura percentual não substitui revisão da qualidade dos asserts.
| Média | Manter testes de migrations e constraints para mudanças de schema. | Para cada migration, validar banco vazio e atualizado, integridade de dados existentes, unicidade, FKs e comportamento de rollback quando aplicável.
| Contínua | Preservar execução automática no GitHub Actions em PRs e pushes. | O workflow existente já prevê lint, unitários e integração em PostgreSQL 17; confirmar que todos os jobs estão verdes após o commit e que a nova bateria entra no CI.

## 8. Como reproduzir a execução

No diretório raiz do repositório, com Docker Desktop iniciado:

```powershell
Copy-Item .env.example .env
docker compose up -d --build

# Nova bateria de submissão final
docker compose exec app pytest tests/test_submissao_final.py -v

# Todos os testes
docker compose exec app pytest -v

# Somente unitários
docker compose exec app pytest -m unit

# Testes não marcados como unitários (integração no pipeline atual)
docker compose exec app pytest -m "not unit"

# Ruff: lint e formatação
docker compose exec app ruff check .
docker compose exec app ruff format --check .
```

O `Makefile` também oferece `make test` e `make lint`. Não use `docker compose down -v` em um ambiente com dados que precisem ser preservados, pois o `-v` remove volumes.

## 9. Arquivos a versionar no GitHub

Para incorporar as alterações desenvolvidas nesta atividade, os arquivos funcionais/documentais a versionar são:

- `tests/test_submissao_final.py` — novo código de teste.
- `docs/analise-de-testes.md` — documentação detalhada da suíte, do resultado e das recomendações.
- `README.md` — atualização do índice de documentação para apontar para este documento.

O relatório Word pode ser compartilhado com a equipe ou armazenado em `docs/` se o repositório adotar documentos binários. Ele não é necessário para que o Pytest execute; o arquivo Markdown é a documentação versionável recomendada.

## 10. Conclusão

A suíte atual demonstra uma base de testes ampla, distribuída por 67 arquivos e cobrindo as principais jornadas do backend. Na execução completa compartilhada, os 2.615 casos passaram, e `ruff check .` não encontrou problemas. Os próximos passos de maior valor são fechar a matriz de autorização e rollback da submissão final, implementar a proteção de avaliações técnicas iniciadas, exercitar o worker/lifespan e registrar a verificação de formatação e cobertura de branches.

## 11. Anexo — índice nominal completo das funções de teste

Para rastreabilidade, este anexo enumera todas as funções `test_*` localizadas nos 67 arquivos. A etiqueta indica se a função possui a marca `@pytest.mark.unit`; as demais são executadas no grupo `not unit` do pipeline atual. Os nomes são identificadores técnicos, portanto permanecem iguais aos do código.

### `test_atribuicoes_mentor.py` — 37 funções

- `test_atribuir_autorizados_e_marcos` — não marcado como unitário
- `test_regras_da_equipe` — não marcado como unitário
- `test_mentor_inelegivel` — não marcado como unitário
- `test_mentor_de_outra_edicao_e_termos_desatualizados` — não marcado como unitário
- `test_capacidade_global_e_reducao` — não marcado como unitário
- `test_capacidade_entre_edicoes` — não marcado como unitário
- `test_reducao_abaixo_do_uso_recusada` — não marcado como unitário
- `test_substituicao_preserva_historico_e_libera_vaga` — não marcado como unitário
- `test_substituicao_falha_preserva_vinculo` — não marcado como unitário
- `test_encerramento_e_reinicio_da_cadeia` — não marcado como unitário
- `test_isolamento_das_equipes_e_dos_mentores` — não marcado como unitário
- `test_listagem_filtros_e_mentor_desativado` — não marcado como unitário
- `test_permissoes_administrativas` — não marcado como unitário
- `test_sem_token_e_gestor_pendente` — não marcado como unitário
- `test_validacao_e_mass_assignment` — não marcado como unitário
- `test_treinamento_auditado_idempotente_e_permissoes` — não marcado como unitário
- `test_treinamento_exige_homologacao` — não marcado como unitário
- `test_notifica_todos_atomicamente_e_entrega` — não marcado como unitário
- `test_substituicao_notifica_anterior_novo_e_equipe` — não marcado como unitário
- `test_falha_de_notificacao_desfaz_atribuicao` — não marcado como unitário
- `test_falha_enfileiramento_preserva_evento_e_atribuicao` — não marcado como unitário
- `test_concorrencia_mesma_equipe` — não marcado como unitário
- `test_concorrencia_ultima_vaga` — não marcado como unitário
- `test_substituicoes_simultaneas` — não marcado como unitário
- `test_indice_postgres_barra_dois_vigentes` — não marcado como unitário
- `test_fk_postgres_barra_edicao_incorreta` — não marcado como unitário
- `test_swagger` — não marcado como unitário
- `test_be_s5_10_ativacao_real_antes_da_atribuicao` — não marcado como unitário
- `test_trocas_cruzadas_nao_causam_deadlock` — não marcado como unitário
- `test_rollback_de_substituicao_preserva_anterior_e_avisos` — não marcado como unitário
- `test_eventos_pendentes_para_a_central_so_quando_a_publicacao_falha` — não marcado como unitário
- `test_equipes_aprovadas_para_comite_e_organizador` — não marcado como unitário
- `test_equipes_aprovadas_antes_da_homologacao_vem_vazia` — não marcado como unitário
- `test_equipes_aprovadas_negadas_a_participante_e_mentor` — não marcado como unitário
- `test_equipes_aprovadas_de_hackathon_inexistente` — não marcado como unitário
- `test_comite_de_outra_organizacao_nao_ve_as_aprovadas` — não marcado como unitário
- `test_comite_atribui_mentor_a_equipe_da_lista` — não marcado como unitário

### `test_auth.py` — 26 funções

- `test_cadastro_cria_participante_com_conta_pendente` — não marcado como unitário
- `test_cadastro_registra_comprovante_pendente_no_hackathon_aberto` — não marcado como unitário
- `test_cadastro_ignora_edicoes_mais_recentes_fora_do_periodo` — não marcado como unitário
- `test_cadastro_guarda_email_em_minusculas` — não marcado como unitário
- `test_cadastro_ignora_o_perfil_enviado_pelo_cliente` — não marcado como unitário
- `test_cadastro_com_email_repetido` — não marcado como unitário
- `test_cadastro_com_email_repetido_em_outras_maiusculas` — não marcado como unitário
- `test_cadastro_com_senha_fraca` — não marcado como unitário
- `test_cadastro_sem_campo_obrigatorio` — não marcado como unitário
- `test_cadastro_com_comprovante_invalido` — não marcado como unitário
- `test_cadastro_aceita_pdf_e_imagens` — não marcado como unitário
- `test_cadastro_sem_hackathon_com_inscricoes` — não marcado como unitário
- `test_cadastro_de_organizacao_cria_organizador_e_entra` — não marcado como unitário
- `test_cadastro_de_organizacao_com_email_repetido_nao_cria_organizacao` — não marcado como unitário
- `test_cadastro_de_organizacao_com_dados_invalidos` — não marcado como unitário
- `test_login_devolve_token_do_usuario` — não marcado como unitário
- `test_login_sem_diferenciar_maiusculas_no_email` — não marcado como unitário
- `test_conta_pendente_consegue_entrar` — não marcado como unitário
- `test_senha_errada_e_email_inexistente_dao_a_mesma_resposta` — não marcado como unitário
- `test_login_de_conta_desativada` — não marcado como unitário
- `test_login_de_conta_sem_senha` — não marcado como unitário
- `test_login_com_email_invalido` — não marcado como unitário
- `test_conta_bloqueia_depois_de_varias_falhas_seguidas` — não marcado como unitário
- `test_bloqueio_acaba_com_o_tempo` — não marcado como unitário
- `test_login_correto_zera_as_falhas` — não marcado como unitário
- `test_login_devolve_os_dados_do_usuario` — não marcado como unitário

### `test_auth_schemas.py` — 14 funções

- `test_textos_do_cadastro_removem_espacos_nas_extremidades` — não marcado como unitário
- `test_textos_do_cadastro_rejeitam_vazios_e_excesso_de_caracteres` — não marcado como unitário
- `test_profissional_informa_empresa_e_cargo_no_lugar_de_dados_academicos` — não marcado como unitário
- `test_profissional_precisa_dos_dois_dados_de_vinculo` — não marcado como unitário
- `test_profissional_recusa_dados_academicos` — não marcado como unitário
- `test_cadastro_legado_e_estudante_e_recusa_cargo` — não marcado como unitário
- `test_periodo_precisa_ser_positivo` — não marcado como unitário
- `test_senha_aceita_limites_de_oito_e_128_caracteres` — não marcado como unitário
- `test_cadastro_rejeita_senha_fora_do_tamanho_ou_sem_letra_e_numero` — não marcado como unitário
- `test_comprovante_aceita_extensoes_permitidas_com_query_e_fragmento` — não marcado como unitário
- `test_comprovante_rejeita_protocolo_e_caminho_invalidos` — não marcado como unitário
- `test_cadastro_nao_aceita_perfil_privilegiado_enviado_pelo_cliente` — não marcado como unitário
- `test_login_aceita_senha_antiga_sem_aplicar_regra_de_forca` — não marcado como unitário
- `test_login_rejeita_senha_vazia_ou_acima_do_limite` — não marcado como unitário

### `test_auth_service.py` — 12 funções

- `test_cadastro_cria_conta_pendente_e_comprovante_na_mesma_sessao` — não marcado como unitário
- `test_cadastro_sem_edicao_aberta_nao_cria_conta` — não marcado como unitário
- `test_cadastro_nao_confirma_transacao_se_a_persistencia_falhar` — não marcado como unitário
- `test_cadastro_profissional_vincula_comprovante_a_declaracao_da_edicao` — não marcado como unitário
- `test_cadastro_de_organizacao_cria_responsavel_ativo_na_mesma_transacao` — não marcado como unitário
- `test_credenciais_indisponiveis_tem_resposta_generica_sem_alterar_conta` — não marcado como unitário
- `test_conta_bloqueada_informa_espera_sem_verificar_senha` — não marcado como unitário
- `test_senha_errada_registra_falha_antes_de_devolver_401` — não marcado como unitário
- `test_login_correto_sem_falhas_retorna_usuario_sem_gravacao` — não marcado como unitário
- `test_login_correto_limpa_historico_e_aceita_fim_do_bloqueio` — não marcado como unitário
- `test_confirmacao_de_senha_aplica_bloqueio_e_preserva_sessao` — não marcado como unitário
- `test_confirmacao_de_senha_correta_delega_commit_a_operacao` — não marcado como unitário

### `test_autodeclaracao.py` — 27 funções

- `test_participante_declara_estudante_e_profissional` — não marcado como unitário
- `test_declaracao_invalida_da_422_e_nao_grava` — não marcado como unitário
- `test_mudar_a_declaracao_grava_linha_nova_e_repetir_nao_grava` — não marcado como unitário
- `test_banco_barra_alterar_declaracao_gravada_e_declaracao_incompleta` — não marcado como unitário
- `test_so_o_proprio_usuario_declara_e_a_declaracao_do_lider_nao_vale_para_outro` — não marcado como unitário
- `test_so_participante_declara` — não marcado como unitário
- `test_sem_token_conta_pendente_e_dev` — não marcado como unitário
- `test_sem_edicao_aberta_nao_declara` — não marcado como unitário
- `test_declaracao_e_comprovacao_ficam_separadas` — não marcado como unitário
- `test_comprovante_de_outro_tipo_nao_comprova_o_vinculo_declarado` — não marcado como unitário
- `test_equipe_de_estudantes_homologa_como_antes` — não marcado como unitário
- `test_equipe_de_profissionais_so_homologa_com_comprovante_profissional` — não marcado como unitário
- `test_equipe_mista_exige_cada_comprovante_do_tipo_de_cada_pessoa` — não marcado como unitário
- `test_politica_da_edicao_dispensa_o_comprovante_do_tipo` — não marcado como unitário
- `test_politica_da_edicao_dispensa_o_comprovante_do_estudante` — não marcado como unitário
- `test_edicao_que_exige_autodeclaracao_so_homologa_com_a_de_todos` — não marcado como unitário
- `test_declarar_tipo_diferente_do_indicado_tira_a_equipe_da_homologacao` — não marcado como unitário
- `test_lider_corrige_o_tipo_indicado_e_resolve_a_divergencia` — não marcado como unitário
- `test_recusa_e_reenvio_do_comprovante_profissional` — não marcado como unitário
- `test_reenvio_simultaneo_gera_um_so_comprovante` — não marcado como unitário
- `test_conferente_ve_o_tipo_e_a_declaracao_ao_lado_do_documento` — não marcado como unitário
- `test_so_conferente_ve_a_fila_de_comprovantes` — não marcado como unitário
- `test_o_link_do_documento_so_chega_ao_dono_e_ao_conferente` — não marcado como unitário
- `test_organizador_configura_a_politica_de_verificacao` — não marcado como unitário
- `test_declaracoes_simultaneas_iguais_viram_uma_e_diferentes_viram_duas` — não marcado como unitário
- `test_migration_comprovante_por_tipo_e_defaults_legados` — não marcado como unitário
- `test_swagger_documenta_a_autodeclaracao` — não marcado como unitário

### `test_avaliacao_cientifica.py` — 21 funções

- `test_salva_rascunho_incompleto_e_edita_substituindo_conteudo` — não marcado como unitário
- `test_nao_designado_recebe_404` — não marcado como unitário
- `test_perfis_nao_cientificos_nao_avaliam` — não marcado como unitário
- `test_dev_precisa_de_designacao_e_pode_avaliar_quando_designado` — não marcado como unitário
- `test_exige_rubrica_publicada_da_mesma_edicao` — não marcado como unitário
- `test_proposta_rascunho_nao_pode_ser_avaliada` — não marcado como unitário
- `test_rejeita_notas_e_campos_invalidos` — não marcado como unitário
- `test_exige_completude_no_envio_preservando_rascunho` — não marcado como unitário
- `test_envio_calcula_nota_e_registra_data` — não marcado como unitário
- `test_normalizacao_limites_e_arredondamento_final` — não marcado como unitário
- `test_calculo_usa_decimal_com_escalas_diferentes` — unitário
- `test_avaliacao_enviada_e_imutavel_e_reenvio_da_409` — não marcado como unitário
- `test_envios_simultaneos_geram_uma_unica_avaliacao` — não marcado como unitário
- `test_salvamento_simultaneo_ao_envio_nao_altera_avaliacao_final` — não marcado como unitário
- `test_falha_banco_desfaz_avaliacao_e_notas` — não marcado como unitário
- `test_avaliadores_nao_consultam_nem_alteram_avaliacao_alheia` — não marcado como unitário
- `test_painel_e_proposta_da_equipe_nao_expoem_resultados` — não marcado como unitário
- `test_rascunho_iniciado_bloqueia_redistribuicao_e_complemento` — não marcado como unitário
- `test_redistribuicao_concorrente_revoga_acesso_antes_de_salvar` — não marcado como unitário
- `test_unicidade_no_banco` — não marcado como unitário
- `test_migration_em_banco_vazio_e_atualizado` — não marcado como unitário

### `test_avaliacao_designacoes.py` — 45 funções

- `test_quantidade_nasce_sem_valor_padrao` — não marcado como unitário
- `test_organizador_configura_a_quantidade` — não marcado como unitário
- `test_quantidade_fora_de_2_a_3_e_recusada` — não marcado como unitário
- `test_configurar_hackathon_inexistente` — não marcado como unitário
- `test_banco_recusa_quantidade_fora_de_2_a_3` — não marcado como unitário
- `test_banco_recusa_designacao_duplicada` — não marcado como unitário
- `test_alterar_quantidade_nao_mexe_nas_designacoes_existentes` — não marcado como unitário
- `test_distribui_a_quantidade_configurada_de_forma_balanceada` — não marcado como unitário
- `test_distribuir_de_novo_nao_altera_o_que_ja_esta_completo` — não marcado como unitário
- `test_nova_proposta_enviada_e_incluida_na_proxima_distribuicao` — não marcado como unitário
- `test_rascunho_nao_e_distribuido` — não marcado como unitário
- `test_rascunho_nao_pode_ser_redistribuido` — não marcado como unitário
- `test_distribuir_sem_quantidade_configurada_responde_409` — não marcado como unitário
- `test_avaliadores_insuficientes_nao_gravam_nada` — não marcado como unitário
- `test_insuficiencia_so_numa_proposta_tambem_desfaz_tudo` — não marcado como unitário
- `test_avaliador_inativo_ou_pendente_nao_e_elegivel` — não marcado como unitário
- `test_outros_papeis_e_dev_nao_sao_avaliadores` — não marcado como unitário
- `test_distribuir_bloqueado_apos_inicio_da_avaliacao` — não marcado como unitário
- `test_distribuir_permitido_antes_da_avaliacao` — não marcado como unitário
- `test_distribuir_ignora_proposta_que_ja_tem_nota` — não marcado como unitário
- `test_distribuir_hackathon_inexistente` — não marcado como unitário
- `test_distribuicoes_simultaneas_nao_duplicam_designacoes` — não marcado como unitário
- `test_redistribui_antes_de_a_avaliacao_comecar` — não marcado como unitário
- `test_redistribui_proposta_ainda_sem_designacao` — não marcado como unitário
- `test_redistribuir_so_afeta_a_proposta_indicada` — não marcado como unitário
- `test_redistribuir_bloqueado_depois_do_inicio_da_avaliacao` — não marcado como unitário
- `test_redistribuir_bloqueado_se_a_proposta_ja_tem_nota` — não marcado como unitário
- `test_redistribuir_sem_quantidade_configurada` — não marcado como unitário
- `test_redistribuir_exige_exatamente_a_quantidade_configurada` — não marcado como unitário
- `test_redistribuir_recusa_avaliador_repetido` — não marcado como unitário
- `test_redistribuir_recusa_quem_nao_e_avaliador_elegivel` — não marcado como unitário
- `test_redistribuir_proposta_inexistente` — não marcado como unitário
- `test_organizador_lista_designacoes_com_propostas_ainda_sem_avaliador` — não marcado como unitário
- `test_listar_designacoes_de_hackathon_inexistente` — não marcado como unitário
- `test_avaliador_ve_somente_as_propostas_designadas_a_ele` — não marcado como unitário
- `test_avaliador_consulta_proposta_designada_sem_ver_a_equipe` — não marcado como unitário
- `test_proposta_de_outro_avaliador_ou_inexistente_responde_404` — não marcado como unitário
- `test_avaliador_sem_designacao_recebe_lista_vazia` — não marcado como unitário
- `test_redistribuir_tira_o_acesso_de_quem_saiu` — não marcado como unitário
- `test_dev_nas_rotas_do_avaliador_ve_so_o_que_foi_designado_a_ele` — não marcado como unitário
- `test_perfis_sem_permissao_nas_rotas_do_organizador` — não marcado como unitário
- `test_perfis_sem_permissao_nas_rotas_do_avaliador` — não marcado como unitário
- `test_dev_organiza_a_distribuicao` — não marcado como unitário
- `test_autenticacao_e_conta_ativa` — não marcado como unitário
- `test_distribuicao_usa_so_o_comite_da_organizacao_do_hackathon` — não marcado como unitário

### `test_banco_de_teste.py` — 2 funções

- `test_testes_usam_um_banco_proprio` — não marcado como unitário
- `test_a_api_e_os_testes_falam_com_o_mesmo_banco` — não marcado como unitário

### `test_cadastro_equipe_integrantes.py` — 27 funções

- `test_equipe_com_conta_existente_e_pessoa_sem_conta` — não marcado como unitário
- `test_email_de_quem_tem_conta_vai_para_convites_e_de_quem_nao_tem_traz_o_link` — não marcado como unitário
- `test_convite_avulso_e_composicao_substituida_tambem_geram_o_link` — não marcado como unitário
- `test_cadastro_pelo_link_cria_conta_pendente_com_a_propria_senha` — não marcado como unitário
- `test_conta_pendente_aceita_o_convite_e_a_equipe_segue_nao_homologada` — não marcado como unitário
- `test_cadastro_associa_o_convite_a_conta_e_mostra_na_central` — não marcado como unitário
- `test_cadastro_com_comprovante_opcional_registra_o_documento` — não marcado como unitário
- `test_comprovante_do_cadastro_por_convite_vale_para_o_tipo_indicado_pelo_lider` — não marcado como unitário
- `test_o_link_serve_uma_vez_so` — não marcado como unitário
- `test_link_que_nao_vale_mais_da_a_mesma_resposta_400` — não marcado como unitário
- `test_se_ja_existe_conta_com_o_email_do_convite_responde_409` — não marcado como unitário
- `test_cadastro_por_convite_invalido_da_422_e_nao_gasta_o_link` — não marcado como unitário
- `test_token_curto_demais_da_422` — não marcado como unitário
- `test_dois_cadastros_simultaneos_com_o_mesmo_link_criam_uma_conta` — não marcado como unitário
- `test_cadastro_publico_associa_convites_pendentes` — não marcado como unitário
- `test_conta_pendente_nao_cria_equipe_nem_convida_mas_mentor_sem_ativacao_segue_barrado` — não marcado como unitário
- `test_o_token_nao_aparece_em_nenhuma_resposta_da_api` — não marcado como unitário
- `test_repetir_o_pedido_com_a_mesma_chave_devolve_a_equipe_sem_duplicar` — não marcado como unitário
- `test_chave_reutilizada_com_outro_conteudo_da_409` — não marcado como unitário
- `test_o_hash_ignora_maiusculas_nos_emails` — não marcado como unitário
- `test_sem_a_chave_o_comportamento_e_o_de_antes` — não marcado como unitário
- `test_a_chave_vale_por_lider` — não marcado como unitário
- `test_chave_vazia_ou_longa_demais_da_422` — não marcado como unitário
- `test_pedidos_simultaneos_com_a_mesma_chave_geram_uma_equipe` — não marcado como unitário
- `test_falha_na_validacao_nao_consome_a_chave` — não marcado como unitário
- `test_swagger_documenta_o_cadastro_por_convite_e_a_chave` — não marcado como unitário
- `test_migration_token_do_convite_e_idempotencia_da_equipe` — não marcado como unitário

### `test_cadastro_por_hackathon.py` — 22 funções

- `test_aprovacao_nao_comprova_nem_homologa_outra_edicao` — não marcado como unitário
- `test_declaracao_divergente_so_retira_homologacao_da_edicao_escolhida` — não marcado como unitário
- `test_cadastro_explicito_usa_edicao_escolhida` — não marcado como unitário
- `test_fluxos_sem_id_recusam_ambiguidade_sem_gravar` — não marcado como unitário
- `test_escritas_validam_id_status_e_periodo_sem_fallback` — não marcado como unitário
- `test_declaracoes_historico_e_comprovantes_ficam_na_edicao` — não marcado como unitário
- `test_consulta_historica_explicita_nao_reabre_prazo` — não marcado como unitário
- `test_consulta_id_inexistente_e_rascunho` — não marcado como unitário
- `test_privacidade_do_rascunho_reutiliza_autorizacao_publica` — não marcado como unitário
- `test_id_da_edicao_nao_da_acesso_a_dados_de_terceiros` — não marcado como unitário
- `test_organizacao_so_valida_sua_edicao_e_dev_preserva_excecao` — não marcado como unitário
- `test_cliente_legado_com_uma_edicao_usa_a_unica_e_nao_a_mais_recente` — não marcado como unitário
- `test_falha_no_cadastro_reverte_conta_comprovante_e_registros` — não marcado como unitário
- `test_sem_edicoes_abertas_preserva_409_nos_quatro_contratos` — não marcado como unitário
- `test_email_existente_nao_cria_conta_nem_comprovante_em_outra_edicao` — não marcado como unitário
- `test_consulta_historica_respeita_prazo_encerrado_mesmo_com_status_inscricoes` — não marcado como unitário
- `test_cadastros_concorrentes_em_edicoes_diferentes_nao_duplicam_conta` — não marcado como unitário
- `test_comprovantes_concorrentes_respeitam_unicidade_por_edicao` — não marcado como unitário
- `test_declaracoes_concorrentes_nao_deduplicam_entre_edicoes` — não marcado como unitário
- `test_cadastro_por_convite_ignora_outras_edicoes_abertas` — não marcado como unitário
- `test_uuid_invalido_retorna_422` — não marcado como unitário
- `test_openapi_documenta_contratos_por_edicao` — não marcado como unitário

### `test_cadastro_profissional.py` — 4 funções

- `test_profissional_se_cadastra_com_organizacao_e_cargo` — não marcado como unitário
- `test_estudante_continua_como_antes` — não marcado como unitário
- `test_campos_do_tipo_errados_dao_422` — não marcado como unitário
- `test_falha_no_cadastro_do_profissional_nao_deixa_declaracao` — não marcado como unitário

### `test_categoria_equipe.py` — 12 funções

- `test_coerencia_entre_categoria_e_tipos` — não marcado como unitário
- `test_tipo_padrao_e_compatibilidade` — não marcado como unitário
- `test_resolver_tipo` — não marcado como unitário
- `test_politica_padrao_libera_as_tres_categorias_e_pode_restringir` — não marcado como unitário
- `test_composicao_valida_devolve_tipos_normalizados` — não marcado como unitário
- `test_composicao_invalida_da_422` — não marcado como unitário
- `test_email_repetido_e_lider_na_lista_dao_422` — não marcado como unitário
- `test_categoria_que_a_edicao_nao_aceita_da_422_com_as_aceitas` — não marcado como unitário
- `test_limites_seguem_a_configuracao_da_edicao` — não marcado como unitário
- `test_lider_nao_envia_termos_nem_comprovante_de_terceiros` — não marcado como unitário
- `test_teto_de_integrantes_por_pedido` — não marcado como unitário
- `test_hackathon_precisa_aceitar_ao_menos_uma_categoria` — não marcado como unitário

### `test_comprovantes.py` — 25 funções

- `test_fila_traz_so_os_pendentes_com_o_arquivo_e_quem_enviou` — não marcado como unitário
- `test_fila_ordena_do_mais_antigo_e_pagina` — não marcado como unitário
- `test_fila_filtra_por_situacao` — não marcado como unitário
- `test_fila_filtra_por_hackathon` — não marcado como unitário
- `test_quem_confere_comprovantes` — não marcado como unitário
- `test_outros_perfis_nao_conferem` — não marcado como unitário
- `test_fila_exige_login` — não marcado como unitário
- `test_aprovar_registra_quem_validou_e_ativa_a_conta` — não marcado como unitário
- `test_aprovar_duas_vezes_ou_decidir_o_decidido` — não marcado como unitário
- `test_comprovante_inexistente` — não marcado como unitário
- `test_recusar_exige_o_motivo` — não marcado como unitário
- `test_recusar_guarda_o_motivo_e_mantem_a_conta_pendente` — não marcado como unitário
- `test_recusado_ve_o_motivo_com_a_conta_pendente_e_reenvia` — não marcado como unitário
- `test_reenvio_aprovado_ativa_a_conta` — não marcado como unitário
- `test_envio_para_hackathon_fora_do_periodo_preserva_historico` — não marcado como unitário
- `test_envio_para_hackathon_inexistente` — não marcado como unitário
- `test_comprovantes_de_hackathons_diferentes_sao_independentes` — não marcado como unitário
- `test_aprovacao_de_comprovante_continua_permitida_apos_prazo` — não marcado como unitário
- `test_nao_reenvia_com_comprovante_pendente_ou_aprovado` — não marcado como unitário
- `test_quem_nunca_enviou_comprovante_pode_enviar` — não marcado como unitário
- `test_reenvio_valida_o_link_como_no_cadastro` — não marcado como unitário
- `test_rotas_do_proprio_comprovante_exigem_login` — não marcado como unitário
- `test_cada_um_ve_so_os_seus_comprovantes` — não marcado como unitário
- `test_reenvio_ignora_edicoes_mais_recentes_fora_do_periodo` — não marcado como unitário
- `test_reenvio_sem_edicao_aberta_preserva_erro_e_historico` — não marcado como unitário

### `test_confirmacao_email_service.py` — 2 funções

- `test_confirmacao_envia_para_o_endereco_a_confirmar` — não marcado como unitário
- `test_falha_ao_emitir_confirmacao_nao_enfileira_email` — não marcado como unitário

### `test_conteudo_institucional.py` — 73 funções

- `test_sem_token_recebe_401` — não marcado como unitário
- `test_perfis_sem_gestao_recebem_403` — não marcado como unitário
- `test_conta_pendente_recebe_403` — não marcado como unitário
- `test_organizador_e_dev_gerenciam` — não marcado como unitário
- `test_edicao_inexistente_recebe_404` — não marcado como unitário
- `test_pagina_publica_abre_sem_login` — não marcado como unitário
- `test_inscricoes_abertas_segue_a_rn06` — não marcado como unitário
- `test_edicao_em_rascunho_nao_aparece_para_o_publico` — não marcado como unitário
- `test_edicao_inexistente_e_404_no_publico` — não marcado como unitário
- `test_lista_publica_traz_so_divulgadas_e_pagina` — não marcado como unitário
- `test_crud_de_hackathon_aceita_descricao_sem_quebrar_o_contrato` — não marcado como unitário
- `test_apoiador_nasce_nao_publicado_e_so_aparece_depois` — não marcado como unitário
- `test_apoiadores_agrupados_por_categoria_na_ordem` — não marcado como unitário
- `test_apoiadores_aparecem_na_pagina_publica` — não marcado como unitário
- `test_listar_apoiadores_filtra_e_pagina` — não marcado como unitário
- `test_editar_apoiador_limpa_links_e_muda_a_ordem` — não marcado como unitário
- `test_editar_apoiador_recusa_nulo` — não marcado como unitário
- `test_excluir_apoiador` — não marcado como unitário
- `test_item_de_outra_edicao_nao_e_encontrado` — não marcado como unitário
- `test_logo_fora_da_politica` — não marcado como unitário
- `test_espacos_e_quebras_nas_pontas_do_link_sao_aparados` — não marcado como unitário
- `test_site_fora_da_politica` — não marcado como unitário
- `test_logo_aceita_imagens` — não marcado como unitário
- `test_a_api_nao_aceita_arquivo` — não marcado como unitário
- `test_faq_so_publicadas_e_na_ordem` — não marcado como unitário
- `test_reordenar_faq` — não marcado como unitário
- `test_reordenar_exige_todas_as_perguntas` — não marcado como unitário
- `test_editar_e_excluir_pergunta` — não marcado como unitário
- `test_pergunta_invalida` — não marcado como unitário
- `test_listar_faq_filtra_e_pagina` — não marcado como unitário
- `test_criacoes_simultaneas_recebem_posicoes_distintas` — não marcado como unitário
- `test_reordenacoes_simultaneas_deixam_uma_ordem_valida` — não marcado como unitário
- `test_cronograma_traz_as_datas_do_edital_em_ordem_e_destaca_a_atual` — não marcado como unitário
- `test_cronograma_segue_as_datas_do_hackathon` — não marcado como unitário
- `test_cronograma_sem_datas_do_edital_comeca_vazio` — não marcado como unitário
- `test_fases_publicadas_entram_em_ordem_cronologica` — não marcado como unitário
- `test_fase_atual_e_destacada` — não marcado como unitário
- `test_cronograma_aparece_na_pagina_publica` — não marcado como unitário
- `test_fase_com_fim_antes_do_inicio` — não marcado como unitário
- `test_editar_fase_valida_o_periodo_final` — não marcado como unitário
- `test_fase_sem_fuso_vale_como_utc_e_com_fuso_e_convertida` — não marcado como unitário
- `test_fase_invalida` — não marcado como unitário
- `test_excluir_fase` — não marcado como unitário
- `test_rascunho_nao_aparece_para_o_publico` — não marcado como unitário
- `test_publicar_torna_vigente_e_mostra_a_data` — não marcado como unitário
- `test_nova_versao_substitui_a_vigente` — não marcado como unitário
- `test_publicar_de_novo_a_vigente_nao_muda_nada` — não marcado como unitário
- `test_versao_substituida_nao_volta_a_vigorar` — não marcado como unitário
- `test_versao_publicada_e_imutavel` — não marcado como unitário
- `test_editar_e_excluir_rascunho` — não marcado como unitário
- `test_versao_repetida_e_documento_obrigatorio` — não marcado como unitário
- `test_o_mesmo_numero_vale_em_tipos_e_edicoes_diferentes` — não marcado como unitário
- `test_publicar_um_tipo_nao_mexe_no_outro` — não marcado como unitário
- `test_aceite_antigo_continua_ligado_a_versao_aceita` — não marcado como unitário
- `test_listar_versoes_filtra_e_pagina` — não marcado como unitário
- `test_versao_de_outra_edicao_nao_e_encontrada` — não marcado como unitário
- `test_publicacoes_simultaneas_deixam_uma_unica_vigente` — não marcado como unitário
- `test_sessao_exige_data_e_local_ou_link` — não marcado como unitário
- `test_materiais_sao_so_links` — não marcado como unitário
- `test_materiais_na_ordem_e_remocao` — não marcado como unitário
- `test_materiais_simultaneos_recebem_posicoes_distintas` — não marcado como unitário
- `test_editar_sessao_valida_o_resultado_final` — não marcado como unitário
- `test_excluir_sessao_leva_os_materiais` — não marcado como unitário
- `test_listar_sessoes_filtra_e_pagina` — não marcado como unitário
- `test_equipe_aprovada_ve_so_o_publicado` — não marcado como unitário
- `test_equipe_nao_aprovada_nao_ve` — não marcado como unitário
- `test_quem_nao_tem_equipe_nao_ve` — não marcado como unitário
- `test_aprovada_em_outra_edicao_nao_vale` — não marcado como unitário
- `test_organizacao_ve_o_treinamento` — não marcado como unitário
- `test_treinamento_sem_login_conta_pendente_e_edicao_inexistente` — não marcado como unitário
- `test_sessoes_em_ordem_cronologica` — não marcado como unitário
- `test_edicao_com_conteudo_nao_pode_ser_excluida` — não marcado como unitário
- `test_swagger_documenta_todas_as_rotas_novas` — não marcado como unitário

### `test_convite_service.py` — 9 funções

- `test_envio_normaliza_email_e_vincula_usuario_quando_existente` — não marcado como unitário
- `test_envio_conta_convites_pendentes_para_impedir_excesso_de_integrantes` — não marcado como unitário
- `test_envio_exige_funcao_de_lider` — não marcado como unitário
- `test_aceite_nao_revela_convite_ausente_ou_de_outra_pessoa` — não marcado como unitário
- `test_convite_respondido_nao_pode_ser_aceito` — não marcado como unitário
- `test_aceite_registra_termos_integrante_e_resposta_na_mesma_sessao` — não marcado como unitário
- `test_falha_nos_termos_nao_adiciona_integrante_nem_confirma_aceite` — não marcado como unitário
- `test_conflito_de_vinculo_no_commit_exige_rollback_e_retorna_409` — não marcado como unitário
- `test_falha_ao_criar_convite_nao_confirma_transacao` — não marcado como unitário

### `test_convites.py` — 46 funções

- `test_convites_respeitam_periodo_do_edital` — não marcado como unitário
- `test_cancelamento_continua_permitido_apos_prazo` — não marcado como unitário
- `test_aceite_de_termos_continua_permitido_apos_prazo` — não marcado como unitário
- `test_lider_convida_por_nome_e_email` — não marcado como unitário
- `test_convite_a_quem_ja_tem_conta_guarda_o_usuario` — não marcado como unitário
- `test_sem_token_nao_convida` — não marcado como unitário
- `test_quem_nao_e_da_equipe_nao_convida` — não marcado como unitário
- `test_integrante_que_nao_e_lider_nao_convida` — não marcado como unitário
- `test_conta_pendente_nao_convida` — não marcado como unitário
- `test_equipe_inexistente` — não marcado como unitário
- `test_email_invalido_e_nome_vazio` — não marcado como unitário
- `test_convite_repetido_para_o_mesmo_email` — não marcado como unitário
- `test_nao_convida_quem_ja_e_integrante` — não marcado como unitário
- `test_respeita_o_maximo_de_integrantes_contando_pendentes` — não marcado como unitário
- `test_nao_convida_fora_do_periodo_de_inscricoes` — não marcado como unitário
- `test_equipe_lista_os_convites_com_o_estado` — não marcado como unitário
- `test_quem_nao_e_da_equipe_nao_ve_os_convites` — não marcado como unitário
- `test_convidado_ve_o_convite_no_painel` — não marcado como unitário
- `test_convite_respondido_sai_do_painel` — não marcado como unitário
- `test_aceitar_entra_na_equipe_e_registra_os_termos` — não marcado como unitário
- `test_aceitar_mantem_a_versao_dos_termos_aceita` — não marcado como unitário
- `test_aceitar_duas_vezes` — não marcado como unitário
- `test_aceitar_exige_os_dois_termos` — não marcado como unitário
- `test_aceitar_sem_enviar_termos` — não marcado como unitário
- `test_aceitar_versao_que_deixou_de_ser_vigente` — não marcado como unitário
- `test_aceitar_sem_termos_publicados` — não marcado como unitário
- `test_nao_aceita_quem_ja_esta_em_outra_equipe` — não marcado como unitário
- `test_pode_aceitar_quem_esta_em_equipe_de_outro_hackathon` — não marcado como unitário
- `test_nao_aceita_com_a_equipe_cheia` — não marcado como unitário
- `test_nao_aceita_fora_do_periodo_de_inscricoes` — não marcado como unitário
- `test_so_o_destinatario_responde` — não marcado como unitário
- `test_convite_inexistente` — não marcado como unitário
- `test_responder_exige_login` — não marcado como unitário
- `test_recusar_libera_a_vaga_e_o_lider_ve` — não marcado como unitário
- `test_pode_convidar_de_novo_quem_recusou` — não marcado como unitário
- `test_recusar_duas_vezes` — não marcado como unitário
- `test_nao_recusa_fora_do_periodo_de_inscricoes` — não marcado como unitário
- `test_lider_cancela_convite_pendente` — não marcado como unitário
- `test_so_o_lider_cancela` — não marcado como unitário
- `test_nao_cancela_convite_ja_aceito` — não marcado como unitário
- `test_termos_vigentes_para_ler_antes_de_aceitar` — não marcado como unitário
- `test_termos_de_hackathon_inexistente` — não marcado como unitário
- `test_aceitar_termos_registra_data_e_versao` — não marcado como unitário
- `test_aceitar_termos_de_novo_nao_duplica` — não marcado como unitário
- `test_aceitar_termos_exige_os_dois` — não marcado como unitário
- `test_aceitar_termos_de_outro_hackathon` — não marcado como unitário

### `test_criar_usuario.py` — 5 funções

- `test_cria_usuario_ativo_que_consegue_entrar` — não marcado como unitário
- `test_guarda_o_email_em_minusculas` — não marcado como unitário
- `test_recusa_senha_fraca` — não marcado como unitário
- `test_script_nao_contorna_ativacao_de_mentor` — não marcado como unitário
- `test_recusa_email_ja_cadastrado` — não marcado como unitário

### `test_dependencias.py` — 12 funções

- `test_sem_credenciais_responde_401_sem_consultar_banco` — não marcado como unitário
- `test_token_invalido_responde_401_sem_consultar_banco` — não marcado como unitário
- `test_token_valido_de_conta_indisponivel_responde_401` — não marcado como unitário
- `test_usuario_atual_retorna_conta_do_banco_inclusive_pendente` — não marcado como unitário
- `test_usuario_ativo_rejeita_conta_pendente` — não marcado como unitário
- `test_usuario_ativo_aceita_conta_aprovada` — não marcado como unitário
- `test_visitante_pode_consultar_rota_publica_sem_consultar_banco` — não marcado como unitário
- `test_token_invalido_na_rota_publica_ainda_retorna_401` — não marcado como unitário
- `test_mentor_precisa_concluir_ativacao_nas_duas_dependencias` — não marcado como unitário
- `test_participante_pendente_pode_responder_convite` — não marcado como unitário
- `test_exigir_papeis_permite_somente_papel_configurado_e_dev` — não marcado como unitário
- `test_exigir_papeis_aceita_mais_de_um_perfil` — não marcado como unitário

### `test_designacao_projetos_finais.py` — 32 funções

- `test_organizador_configura_a_quantidade` — não marcado como unitário
- `test_quantidade_fora_de_2_a_3_e_recusada` — não marcado como unitário
- `test_banco_recusa_quantidade_fora_de_2_a_3` — não marcado como unitário
- `test_banco_recusa_duas_designacoes_vigentes_iguais` — não marcado como unitário
- `test_distribui_projetos_aprovados_de_forma_balanceada` — não marcado como unitário
- `test_proposta_reprovada_nao_e_projeto_final` — não marcado como unitário
- `test_distribuir_de_novo_so_completa` — não marcado como unitário
- `test_somente_comite_tecnico_ativo_e_elegivel` — não marcado como unitário
- `test_sem_homologacao_cientifica_responde_409` — não marcado como unitário
- `test_sem_quantidade_configurada_responde_409` — não marcado como unitário
- `test_hackathon_encerrado_bloqueia` — não marcado como unitário
- `test_falta_de_avaliadores_nao_grava_nada` — não marcado como unitário
- `test_mentor_da_equipe_nao_e_designado` — não marcado como unitário
- `test_mentoria_encerrada_tambem_impede` — não marcado como unitário
- `test_integrante_da_equipe_nao_e_designado` — não marcado como unitário
- `test_conflito_declarado_impede_e_fica_registrado` — não marcado como unitário
- `test_conflito_impede_quando_so_sobram_impedidos` — não marcado como unitário
- `test_conflito_repetido_ou_com_designacao_vigente_responde_409` — não marcado como unitário
- `test_conflito_sem_motivo_responde_422` — não marcado como unitário
- `test_conflito_com_quem_nao_e_tecnico_ou_equipe_de_outro_hackathon` — não marcado como unitário
- `test_redistribui_e_mantem_historico` — não marcado como unitário
- `test_redistribuir_para_impedido_responde_409` — não marcado como unitário
- `test_redistribuir_com_lista_invalida_responde_422` — não marcado como unitário
- `test_redistribuir_com_nao_tecnico_responde_409` — não marcado como unitário
- `test_redistribuir_proposta_reprovada_responde_404` — não marcado como unitário
- `test_distribuicoes_simultaneas_nao_duplicam` — não marcado como unitário
- `test_listagem_admin_traz_avaliadores_vigentes` — não marcado como unitário
- `test_avaliador_ve_so_os_proprios_projetos` — não marcado como unitário
- `test_designacao_removida_some_da_lista_do_avaliador` — não marcado como unitário
- `test_somente_organizador_distribui` — não marcado como unitário
- `test_somente_comite_tecnico_lista_os_proprios_projetos` — não marcado como unitário
- `test_sem_token_responde_401` — não marcado como unitário

### `test_edicao_participante.py` — 3 funções

- `test_sem_id_usa_a_selecao_legada` — não marcado como unitário
- `test_id_explicito_consulta_edicao_autorizada` — não marcado como unitário
- `test_edicao_inacessivel_preserva_404_sem_revelar_o_prazo` — não marcado como unitário

### `test_edital_schemas.py` — 13 funções

- `test_hackathon_aceita_limites_positivos_inclusive_iguais` — não marcado como unitário
- `test_hackathon_rejeita_limites_zero_ou_invertidos` — não marcado como unitário
- `test_atualizacao_de_hackathon_rejeita_null_em_campo_obrigatorio` — não marcado como unitário
- `test_patch_vazio_preserva_diferenca_entre_campo_omitido_e_null` — não marcado como unitário
- `test_tema_normaliza_textos_e_ordena_ods_sem_repeticao` — não marcado como unitário
- `test_tema_rejeita_ods_vazios_ou_fora_do_intervalo` — não marcado como unitário
- `test_atualizacao_de_tema_rejeita_null_em_campo_obrigatorio` — não marcado como unitário
- `test_peso_da_rubrica_e_decimal_com_duas_casas` — não marcado como unitário
- `test_peso_rejeita_valores_invalidos_ou_precisao_excessiva` — não marcado como unitário
- `test_escala_da_rubrica_precisa_ser_crescente_e_respeitar_limites` — não marcado como unitário
- `test_rubrica_rejeita_nomes_repetidos_apos_normalizacao` — não marcado como unitário
- `test_rascunho_de_rubrica_aceita_lista_vazia` — não marcado como unitário
- `test_rubrica_aceita_no_maximo_50_criterios` — não marcado como unitário

### `test_email_api.py` — 24 funções

- `test_sem_token_responde_401` — não marcado como unitário
- `test_perfis_sem_permissao_respondem_403` — não marcado como unitário
- `test_organizador_com_conta_pendente_responde_403` — não marcado como unitário
- `test_organizador_e_dev_acessam` — não marcado como unitário
- `test_lista_os_mais_recentes_primeiro` — não marcado como unitário
- `test_lista_vazia_devolve_lista_vazia` — não marcado como unitário
- `test_resposta_nunca_traz_o_conteudo_da_mensagem_nem_a_chave` — não marcado como unitário
- `test_filtra_por_status` — não marcado como unitário
- `test_filtra_por_tipo` — não marcado como unitário
- `test_filtra_por_destinatario_sem_diferenciar_maiusculas` — não marcado como unitário
- `test_filtros_combinados` — não marcado como unitário
- `test_paginacao_por_limite_e_deslocamento` — não marcado como unitário
- `test_parametros_invalidos_respondem_422` — não marcado como unitário
- `test_aceita_o_limite_maximo_de_100` — não marcado como unitário
- `test_consulta_mostra_a_situacao_do_envio` — não marcado como unitário
- `test_consulta_de_id_inexistente_responde_404` — não marcado como unitário
- `test_id_que_nao_e_uuid_responde_422` — não marcado como unitário
- `test_reenviar_devolve_o_email_que_falhou_para_a_fila` — não marcado como unitário
- `test_o_worker_envia_o_email_reenviado` — não marcado como unitário
- `test_so_reenvia_o_que_falhou` — não marcado como unitário
- `test_reenviar_duas_vezes_seguidas_na_segunda_responde_409` — não marcado como unitário
- `test_dois_reenvios_simultaneos_resultam_em_um_sucesso_e_um_conflito` — não marcado como unitário
- `test_swagger_documenta_as_rotas_de_email` — não marcado como unitário
- `test_swagger_nao_expoe_o_conteudo_da_mensagem_no_schema` — não marcado como unitário

### `test_email_envio.py` — 20 funções

- `test_espera_dobra_a_cada_tentativa_e_para_no_teto` — unitário
- `test_envio_com_sucesso_marca_enviado_e_apaga_o_corpo` — não marcado como unitário
- `test_email_enviado_nao_e_enviado_de_novo` — não marcado como unitário
- `test_fila_vazia_nao_chama_o_provedor` — não marcado como unitário
- `test_falha_temporaria_reagenda_com_espera_e_guarda_o_motivo` — não marcado como unitário
- `test_nao_tenta_de_novo_antes_da_hora` — não marcado como unitário
- `test_a_espera_dobra_na_segunda_falha` — não marcado como unitário
- `test_depois_da_espera_envia_e_nao_perde_o_aviso` — não marcado como unitário
- `test_esgotadas_as_tentativas_o_email_vai_para_falha` — não marcado como unitário
- `test_erro_permanente_vai_direto_para_falha_sem_gastar_as_tentativas` — não marcado como unitário
- `test_erro_inesperado_do_provedor_e_tratado_como_temporario` — não marcado como unitário
- `test_falha_de_um_email_nao_impede_os_demais_do_lote` — não marcado como unitário
- `test_so_pega_pendentes_com_a_hora_vencida` — não marcado como unitário
- `test_lote_respeita_o_limite_e_comeca_pelos_mais_antigos` — não marcado como unitário
- `test_reserva_respeita_limite_com_plano_nested_loop` — não marcado como unitário
- `test_reserva_vencida_volta_para_a_fila_e_conta_outra_tentativa` — não marcado como unitário
- `test_reserva_ainda_valida_nao_e_tocada` — não marcado como unitário
- `test_reserva_vencida_sem_tentativas_restantes_vai_para_falha` — não marcado como unitário
- `test_o_envio_reserva_o_email_enquanto_o_provedor_trabalha` — não marcado como unitário
- `test_workers_simultaneos_nunca_enviam_o_mesmo_email_duas_vezes` — não marcado como unitário

### `test_email_eventos.py` — 16 funções

- `test_convite_enfileira_o_aviso_para_quem_tem_conta` — não marcado como unitário
- `test_convite_para_quem_ainda_nao_tem_conta_tambem_gera_o_aviso` — não marcado como unitário
- `test_convite_recusado_pelas_regras_nao_gera_aviso` — não marcado como unitário
- `test_convidar_de_novo_depois_de_cancelar_gera_um_aviso_novo` — não marcado como unitário
- `test_concluir_a_inscricao_avisa_cada_integrante_com_o_protocolo` — não marcado como unitário
- `test_concluir_ja_homologada_avisa_a_inscricao_e_a_homologacao` — não marcado como unitário
- `test_conclusao_recusada_nao_gera_aviso` — não marcado como unitário
- `test_homologa_so_quando_o_ultimo_comprovante_e_aprovado_e_avisa_uma_unica_vez` — não marcado como unitário
- `test_envio_da_proposta_avisa_so_o_lider_com_o_protocolo` — não marcado como unitário
- `test_envio_recusado_ou_repetido_nao_gera_aviso_a_mais` — não marcado como unitário
- `test_aviso_so_vale_se_a_acao_for_confirmada` — não marcado como unitário
- `test_resultado_avisa_todos_os_integrantes_aprovados_ou_nao` — não marcado como unitário
- `test_email_do_resultado_nao_traz_parecer_nem_nota` — não marcado como unitário
- `test_homologar_de_novo_ou_sem_permissao_nao_gera_aviso_a_mais` — não marcado como unitário
- `test_o_worker_entrega_os_avisos_do_convite` — não marcado como unitário
- `test_falha_do_provedor_nao_desfaz_a_acao_principal` — não marcado como unitário

### `test_email_fila.py` — 16 funções

- `test_enfileirar_grava_o_email_pendente_com_o_conteudo_pronto` — não marcado como unitário
- `test_destinatario_com_espacos_nas_pontas_e_aparado` — não marcado como unitário
- `test_mesma_chave_nao_enfileira_o_aviso_duas_vezes` — não marcado como unitário
- `test_sem_chave_cada_chamada_gera_um_email` — não marcado como unitário
- `test_chaves_diferentes_para_o_mesmo_destinatario_geram_dois_emails` — não marcado como unitário
- `test_so_existe_se_a_transacao_da_acao_for_confirmada` — não marcado como unitário
- `test_email_da_transacao_e_confirmado_junto_com_o_resto` — não marcado como unitário
- `test_destinatario_invalido_nao_entra_na_fila_e_a_acao_segue` — não marcado como unitário
- `test_template_com_contexto_incompleto_nao_entra_na_fila` — não marcado como unitário
- `test_erro_do_banco_ao_gravar_o_email_nao_perde_o_resto_da_transacao` — não marcado como unitário
- `test_link_do_front_nao_duplica_barras` — unitário
- `test_banco_recusa_email_invalido` — não marcado como unitário
- `test_banco_recusa_enviado_sem_data_de_envio` — não marcado como unitário
- `test_banco_recusa_chave_repetida` — não marcado como unitário
- `test_enviado_pode_ficar_sem_corpo` — não marcado como unitário
- `test_apagar_o_usuario_preserva_o_historico_do_email` — não marcado como unitário

### `test_email_provedores.py` — 18 funções

- `test_mensagem_tem_remetente_unico_texto_e_alternativa_html` — não marcado como unitário
- `test_nome_e_assunto_com_acento_sao_aceitos` — não marcado como unitário
- `test_quebra_de_linha_em_cabecalho_e_recusada_sem_chegar_ao_servidor` — não marcado como unitário
- `test_starttls_autentica_e_envia_uma_vez` — não marcado como unitário
- `test_ssl_usa_conexao_segura_desde_o_inicio_sem_starttls` — não marcado como unitário
- `test_sem_seguranca_e_sem_usuario_so_conecta_e_envia` — não marcado como unitário
- `test_classifica_o_erro_como_temporario_ou_permanente` — não marcado como unitário
- `test_mensagem_de_erro_traz_o_codigo_do_servidor_e_nunca_a_senha` — não marcado como unitário
- `test_erro_longo_do_servidor_e_cortado_em_500_caracteres` — não marcado como unitário
- `test_console_registra_so_destinatario_e_assunto_e_nao_o_corpo` — não marcado como unitário
- `test_provedor_falso_guarda_as_mensagens_e_falha_na_ordem_programada` — não marcado como unitário
- `test_provedor_padrao_e_o_console` — não marcado como unitário
- `test_provedor_smtp_sai_das_variaveis_de_ambiente` — não marcado como unitário
- `test_provedor_definido_a_mao_tem_prioridade` — não marcado como unitário
- `test_smtp_sem_servidor_impede_a_api_de_subir` — não marcado como unitário
- `test_smtp_com_servidor_e_remetente_e_aceito` — não marcado como unitário
- `test_provedor_desconhecido_e_recusado` — não marcado como unitário
- `test_senha_do_smtp_nao_aparece_na_representacao_da_configuracao` — não marcado como unitário

### `test_email_templates.py` — 13 funções

- `test_todo_tipo_tem_template_de_texto_e_html` — não marcado como unitário
- `test_renderiza_assunto_texto_e_html_com_o_link` — não marcado como unitário
- `test_falta_de_valor_no_contexto_e_erro_e_nao_e_mail_incompleto` — não marcado como unitário
- `test_assuntos_com_protocolo_trazem_o_numero` — não marcado como unitário
- `test_html_escapa_valores_e_o_texto_simples_nao` — não marcado como unitário
- `test_assunto_continua_em_uma_linha_mesmo_com_quebra_no_valor` — não marcado como unitário
- `test_sem_link_o_email_sai_sem_botao` — não marcado como unitário
- `test_convite_sem_nome_de_equipe_ou_de_lider_usa_texto_generico` — não marcado como unitário
- `test_resultado_diz_so_se_a_proposta_foi_aprovada` — não marcado como unitário
- `test_resultado_nunca_expoe_parecer_nem_nota_mesmo_que_venham_no_contexto` — não marcado como unitário
- `test_data_e_hora_saem_no_horario_de_brasilia` — não marcado como unitário
- `test_protocolo_da_proposta_mostra_o_horario_de_brasilia` — não marcado como unitário
- `test_confirmacao_e_recuperacao_orientam_quem_nao_fez_o_pedido` — não marcado como unitário

### `test_envio_proposta.py` — 18 funções

- `test_lider_envia_e_integrante_consulta_protocolo_persistido` — não marcado como unitário
- `test_autorizacao_por_vinculo` — não marcado como unitário
- `test_autenticacao_e_conta_ativa` — não marcado como unitário
- `test_apenas_homologada_envia_inclusive_dev` — não marcado como unitário
- `test_prazo_de_propostas` — não marcado como unitário
- `test_prazo_normaliza_fusos_e_inclui_limites` — unitário
- `test_periodo_invertido_nao_abre_envio` — unitário
- `test_revalida_tema_no_envio` — não marcado como unitário
- `test_campos_obrigatorios_incompletos_bloqueiam` — não marcado como unitário
- `test_get_nao_expoe_rascunho_ou_proposta_ausente` — não marcado como unitário
- `test_equipe_inexistente` — não marcado como unitário
- `test_reenvio_retorna_409_e_envio_e_imutavel` — não marcado como unitário
- `test_dois_envios_simultaneos_geram_apenas_um_protocolo` — não marcado como unitário
- `test_envio_trava_equipe_antes_da_proposta` — não marcado como unitário
- `test_falha_no_protocolo_reverte_envio_e_permite_nova_tentativa` — não marcado como unitário
- `test_banco_impede_repetir_versao_e_alterar_versao_enviada` — não marcado como unitário
- `test_painel_preserva_protocolo_de_inscricao_e_adiciona_o_de_proposta` — não marcado como unitário
- `test_swagger_documenta_envio_e_consulta` — não marcado como unitário

### `test_equipes.py` — 28 funções

- `test_criar_equipe_com_lider_automatico_sem_minimo_ou_termos` — não marcado como unitário
- `test_perfis_sem_permissao_nao_criam_equipe` — não marcado como unitário
- `test_perfis_permitidos_criam_equipe_respeitando_regras` — não marcado como unitário
- `test_criar_sem_nome_e_com_maximo_configurado_em_um` — não marcado como unitário
- `test_impedir_segundo_vinculo_na_mesma_edicao` — não marcado como unitário
- `test_participar_em_edicoes_diferentes_e_listar_apenas_minhas` — não marcado como unitário
- `test_minhas_inclui_integrante_sem_funcao_de_lider` — não marcado como unitário
- `test_minhas_sem_vinculo_retorna_lista_vazia` — não marcado como unitário
- `test_consultar_equipe_por_lider` — não marcado como unitário
- `test_intruso_nao_consulta_dados_da_equipe` — não marcado como unitário
- `test_dev_consulta_e_edita_sem_ser_integrante` — não marcado como unitário
- `test_equipe_inexistente` — não marcado como unitário
- `test_criar_com_hackathon_inexistente` — não marcado como unitário
- `test_lider_edita_somente_nome_sem_exigir_minimo` — não marcado como unitário
- `test_patch_vazio_preserva_equipe_e_nome_nulo_e_permitido` — não marcado como unitário
- `test_apenas_lider_edita` — não marcado como unitário
- `test_exigir_login_e_conta_ativa` — não marcado como unitário
- `test_criar_fora_das_inscricoes` — não marcado como unitário
- `test_equipes_respeitam_periodo_do_edital` — não marcado como unitário
- `test_editar_fora_das_inscricoes` — não marcado como unitário
- `test_editar_apenas_em_formacao` — não marcado como unitário
- `test_criacao_rejeita_campos_controlados_pelo_sistema` — não marcado como unitário
- `test_patch_rejeita_campos_controlados_pelo_sistema` — não marcado como unitário
- `test_rejeitar_nome_acima_do_limite` — não marcado como unitário
- `test_rollback_sem_equipe_orfa_quando_unicidade_e_decidida_pelo_banco` — não marcado como unitário
- `test_rollback_em_falha_apos_persistir_equipe` — não marcado como unitário
- `test_equipe_criada_permite_enviar_e_listar_convites` — não marcado como unitário
- `test_swagger_documenta_endpoints_e_rejeicao_de_campos` — não marcado como unitário

### `test_equipes_categoria.py` — 34 funções

- `test_estudantes_em_uma_operacao_com_pendencias_individuais` — não marcado como unitário
- `test_profissionais_sem_tipo_usam_o_da_categoria` — não marcado como unitário
- `test_equipe_mista_com_estudantes_e_profissionais` — não marcado como unitário
- `test_limites_incluem_o_lider` — não marcado como unitário
- `test_categoria_incoerente_com_os_tipos` — não marcado como unitário
- `test_total_fora_do_minimo_e_maximo_da_edicao` — não marcado como unitário
- `test_limites_acompanham_a_configuracao_da_edicao` — não marcado como unitário
- `test_email_repetido_ou_do_proprio_lider_nao_vale` — não marcado como unitário
- `test_lider_nao_aceita_termos_nem_comprovante_em_nome_de_terceiros` — não marcado como unitário
- `test_valores_invalidos_do_corpo` — não marcado como unitário
- `test_edicao_que_nao_aceita_a_categoria_responde_422_com_as_aceitas` — não marcado como unitário
- `test_categoria_omitida_vale_estudantes_e_respeita_a_politica` — não marcado como unitário
- `test_organizador_configura_a_politica_e_nao_a_zera` — não marcado como unitário
- `test_categoria_nao_aceita_vira_pendencia_que_bloqueia_a_conclusao` — não marcado como unitário
- `test_lider_que_ja_esta_em_equipe_da_edicao_nao_cria_outra` — não marcado como unitário
- `test_convidado_que_ja_esta_em_outra_equipe_da_edicao_nao_entra` — não marcado como unitário
- `test_aceite_copia_o_tipo_indicado_e_ignora_escolha_do_convidado` — não marcado como unitário
- `test_termos_e_comprovantes_continuam_individuais` — não marcado como unitário
- `test_lider_nao_aceita_o_convite_nem_os_termos_de_outra_pessoa` — não marcado como unitário
- `test_equipe_criada_como_antes_continua_estudantes` — não marcado como unitário
- `test_equipe_legada_inserida_sem_categoria_funciona_como_estudantes` — não marcado como unitário
- `test_convite_avulso_segue_a_categoria` — não marcado como unitário
- `test_composicao_incoerente_barra_a_conclusao_e_aparece_no_painel` — não marcado como unitário
- `test_substituir_adiciona_cancela_e_mantem_quem_ja_entrou` — não marcado como unitário
- `test_substituir_remove_avisa_e_nao_deixa_reconvidar_a_mesma_equipe` — não marcado como unitário
- `test_substituir_muda_categoria_e_tipos_na_mesma_operacao` — não marcado como unitário
- `test_substituir_invalido_nao_altera_nada` — não marcado como unitário
- `test_substituir_exige_lider_equipe_em_formacao_e_inscricoes_abertas` — não marcado como unitário
- `test_dev_substitui_a_composicao_e_os_convites_saem_em_nome_do_lider` — não marcado como unitário
- `test_consultar_composicao_so_para_integrantes` — não marcado como unitário
- `test_substituir_e_aceitar_ao_mesmo_tempo_nao_se_atrapalham` — não marcado como unitário
- `test_duas_criacoes_simultaneas_do_mesmo_lider_geram_uma_equipe` — não marcado como unitário
- `test_swagger_documenta_a_composicao_e_rejeita_campos_extras` — não marcado como unitário
- `test_migration_preserva_dados_legados_e_barra_politica_vazia` — não marcado como unitário

### `test_equipes_publicas.py` — 2 funções

- `test_lista_so_as_homologadas_sem_dados_pessoais` — não marcado como unitário
- `test_rascunho_e_inexistente_dao_404` — não marcado como unitário

### `test_feedbacks_mentoria.py` — 54 funções

- `test_mentor_registra_feedback` — não marcado como unitário
- `test_autor_vem_do_jwt_e_campos_extras_sao_recusados` — não marcado como unitário
- `test_outros_perfis_nao_escrevem` — não marcado como unitário
- `test_integrante_e_gestor_nao_escrevem` — não marcado como unitário
- `test_dev_escreve_com_atribuicao_vigente` — não marcado como unitário
- `test_escrita_sem_autenticacao` — não marcado como unitário
- `test_404_igual_para_equipe_inexistente_e_de_outro_mentor` — não marcado como unitário
- `test_payload_invalido` — não marcado como unitário
- `test_texto_no_limite_e_aparado` — não marcado como unitário
- `test_todos_os_status` — não marcado como unitário
- `test_edicao_encerrada_bloqueia_escrita_e_mantem_leitura` — não marcado como unitário
- `test_equipe_inelegivel` — não marcado como unitário
- `test_equipe_sem_proposta_aprovada` — não marcado como unitário
- `test_feedback_com_marco_e_com_entrega` — não marcado como unitário
- `test_vinculos_inconsistentes` — não marcado como unitário
- `test_banco_recusa_vinculos_inconsistentes` — não marcado como unitário
- `test_trigger_bloqueia_update_e_delete` — não marcado como unitário
- `test_apagar_equipe_ou_usuario_com_feedback_e_recusado` — não marcado como unitário
- `test_correcao_cria_nova_linha_e_marca_o_original` — não marcado como unitário
- `test_segunda_correcao_do_mesmo_feedback_da_409` — não marcado como unitário
- `test_correcoes_simultaneas_so_uma_vence` — não marcado como unitário
- `test_correcao_de_outro_autor_ou_de_outra_equipe` — não marcado como unitário
- `test_banco_recusa_correcao_de_outra_equipe` — não marcado como unitário
- `test_leitura_por_perfil` — não marcado como unitário
- `test_leitura_sem_autenticacao` — não marcado como unitário
- `test_mentor_substituido_perde_acesso_e_o_novo_ve_o_historico` — não marcado como unitário
- `test_vinculo_encerrado_perde_acesso` — não marcado como unitário
- `test_duas_organizacoes` — não marcado como unitário
- `test_paginacao_e_ordem_estavel_com_empate` — não marcado como unitário
- `test_ordem_decrescente_por_data` — não marcado como unitário
- `test_paginacao_invalida` — não marcado como unitário
- `test_limites_validos` — não marcado como unitário
- `test_sem_chave_cada_pedido_cria_um_feedback` — não marcado como unitário
- `test_mesma_chave_e_mesmo_conteudo_devolve_o_mesmo` — não marcado como unitário
- `test_mesma_chave_com_conteudo_diferente_da_409` — não marcado como unitário
- `test_chaves_diferentes_criam_dois` — não marcado como unitário
- `test_chave_com_entrega_derivada_repete_com_200` — não marcado como unitário
- `test_chave_invalida` — não marcado como unitário
- `test_chaves_iguais_de_autores_diferentes_nao_colidem` — não marcado como unitário
- `test_pedidos_simultaneos_com_a_mesma_chave` — não marcado como unitário
- `test_integrantes_confirmados_recebem_uma_notificacao_sem_o_texto` — não marcado como unitário
- `test_repeticao_da_chave_nao_duplica_a_notificacao` — não marcado como unitário
- `test_falha_ao_notificar_nao_derruba_o_feedback` — não marcado como unitário
- `test_nenhum_email_e_enfileirado` — não marcado como unitário
- `test_equipe_sem_outros_integrantes_nao_notifica` — não marcado como unitário
- `test_painel_traz_campos_novos_e_mantem_os_antigos` — não marcado como unitário
- `test_painel_detalhe_com_feedbacks_recentes_sem_texto_completo` — não marcado como unitário
- `test_dias_sem_feedback_conta_dias_inteiros` — não marcado como unitário
- `test_painel_conta_feedback_de_mentor_anterior` — não marcado como unitário
- `test_historico_junta_entregas_e_feedbacks_na_ordem` — não marcado como unitário
- `test_historico_paginado_sem_repetir_nem_perder` — não marcado como unitário
- `test_historico_so_com_feedbacks_com_entregas_e_vazio` — não marcado como unitário
- `test_historico_ignora_a_submissao_final` — não marcado como unitário
- `test_marco_com_feedback_nao_pode_ser_excluido` — não marcado como unitário

### `test_gestao_usuarios.py` — 37 funções

- `test_perfis_sem_gestao_recebem_403_em_todas_as_rotas` — não marcado como unitário
- `test_conta_pendente_nao_gerencia` — não marcado como unitário
- `test_sem_token_recebe_401` — não marcado como unitário
- `test_comite_cientifico_so_alcanca_comite_tecnico_e_mentor` — não marcado como unitário
- `test_organizador_nao_alcanca_dev` — não marcado como unitário
- `test_dev_alcanca_todos` — não marcado como unitário
- `test_organizador_lista_menos_dev` — não marcado como unitário
- `test_comite_cientifico_lista_so_o_que_gerencia` — não marcado como unitário
- `test_filtrar_perfil_fora_do_alcance_devolve_lista_vazia` — não marcado como unitário
- `test_filtros_de_busca_e_situacao` — não marcado como unitário
- `test_paginacao_e_parametros_invalidos` — não marcado como unitário
- `test_resposta_nao_traz_senha_nem_versao_de_sessao` — não marcado como unitário
- `test_consultar_inexistente_e_id_invalido` — não marcado como unitário
- `test_editar_dados_pessoais` — não marcado como unitário
- `test_editar_recusa_campos_fora_da_lista` — não marcado como unitário
- `test_editar_recusa_nulos` — não marcado como unitário
- `test_editar_inexistente` — não marcado como unitário
- `test_organizador_troca_perfil_entre_os_de_gestao` — não marcado como unitário
- `test_troca_de_perfil_fora_do_conjunto_permitido` — não marcado como unitário
- `test_comite_cientifico_nao_promove_ninguem` — não marcado como unitário
- `test_ninguem_altera_o_proprio_perfil` — não marcado como unitário
- `test_editar_o_proprio_nome_pela_rota_admin_e_permitido` — não marcado como unitário
- `test_rebaixar_o_ultimo_organizador_e_recusado` — não marcado como unitário
- `test_mentor_nao_se_edita_por_aqui` — não marcado como unitário
- `test_desativar_bloqueia_o_acesso_na_hora` — não marcado como unitário
- `test_desativar_gasta_links_pendentes` — não marcado como unitário
- `test_desativar_duas_vezes_nao_muda_nada` — não marcado como unitário
- `test_desativar_a_propria_conta` — não marcado como unitário
- `test_desativar_inexistente` — não marcado como unitário
- `test_desativar_o_ultimo_organizador_ativo` — não marcado como unitário
- `test_desativar_organizador_havendo_outro_ativo` — não marcado como unitário
- `test_mentor_nao_se_desativa_nem_reativa_por_aqui` — não marcado como unitário
- `test_reativar_devolve_o_acesso` — não marcado como unitário
- `test_reativar_conta_ativa_nao_muda_nada` — não marcado como unitário
- `test_conta_desativada_nao_gerencia` — não marcado como unitário
- `test_desativacoes_cruzadas_dos_dois_ultimos_organizadores` — não marcado como unitário
- `test_ninguem_se_promove_pela_rota_do_proprio_perfil` — não marcado como unitário

### `test_hackathon.py` — 3 funções

- `test_periodo_compativel_com_utc_com_ou_sem_fuso` — unitário
- `test_selecao_respeita_periodo_do_edital` — não marcado como unitário
- `test_selecao_recusa_ambiguidade_e_ignora_edicoes_fora_do_periodo` — não marcado como unitário

### `test_hackathons_admin.py` — 18 funções

- `test_organizador_e_dev_cadastram_hackathon` — não marcado como unitário
- `test_datas_com_fuso_sao_gravadas_em_utc` — não marcado como unitário
- `test_cadastro_so_com_nome` — não marcado como unitário
- `test_outros_perfis_nao_cadastram_hackathon` — não marcado como unitário
- `test_cadastro_exige_token` — não marcado como unitário
- `test_cadastro_valida_campos` — não marcado como unitário
- `test_edicao_altera_apenas_os_campos_enviados` — não marcado como unitário
- `test_edicao_valida_com_os_valores_ja_gravados` — não marcado como unitário
- `test_edicao_nao_aceita_null_em_campo_obrigatorio` — não marcado como unitário
- `test_edicao_de_hackathon_inexistente` — não marcado como unitário
- `test_participante_nao_edita_nem_exclui` — não marcado como unitário
- `test_exclui_hackathon_sem_dados` — não marcado como unitário
- `test_nao_exclui_hackathon_com_dados_ligados` — não marcado como unitário
- `test_exclusao_de_hackathon_inexistente` — não marcado como unitário
- `test_qualquer_conta_ativa_lista_hackathons` — não marcado como unitário
- `test_consulta_hackathon_por_id` — não marcado como unitário
- `test_vitrine_e_publica_e_esconde_rascunhos` — não marcado como unitário
- `test_hackathon_guarda_descricao_e_local` — não marcado como unitário

### `test_health.py` — 1 funções

- `test_health` — não marcado como unitário

### `test_homologacao_service.py` — 9 funções

- `test_equipe_completa_e_homologavel_e_mostra_lider_primeiro_sem_gravar` — não marcado como unitário
- `test_comprovante_pendente_bloqueia_homologacao_mas_permite_conclusao` — não marcado como unitário
- `test_comprovante_profissional_segue_a_politica_da_edicao` — não marcado como unitário
- `test_requisito_do_integrante_bloqueia_conclusao` — não marcado como unitário
- `test_exige_publicacao_dos_dois_tipos_de_termo` — não marcado como unitário
- `test_tamanho_da_equipe_respeita_limites_do_hackathon` — não marcado como unitário
- `test_prazo_encerrado_bloqueia_somente_equipe_em_formacao` — não marcado como unitário
- `test_painel_considera_apenas_convite_mais_recente_por_email` — não marcado como unitário
- `test_reavaliacao_aplica_transicoes_e_preserva_estados_nao_elegiveis` — não marcado como unitário

### `test_inscricao.py` — 33 funções

- `test_lider_conclui_com_tres_integrantes_e_recebe_a_confirmacao` — não marcado como unitário
- `test_aceita_os_limites_de_tres_e_cinco_integrantes` — não marcado como unitário
- `test_conclusao_homologa_quando_todos_ja_tem_vinculo_aprovado` — não marcado como unitário
- `test_so_o_lider_conclui` — não marcado como unitário
- `test_dev_conclui_pela_excecao_tecnica` — não marcado como unitário
- `test_sem_token_e_equipe_inexistente` — não marcado como unitário
- `test_conta_pendente_do_lider_nao_conclui` — não marcado como unitário
- `test_exige_o_minimo_de_integrantes` — não marcado como unitário
- `test_exige_o_maximo_de_integrantes` — não marcado como unitário
- `test_o_tamanho_vem_do_hackathon` — não marcado como unitário
- `test_o_lider_tambem_precisa_ter_aceitado_os_termos` — não marcado como unitário
- `test_termos_desatualizados_de_um_integrante_bloqueiam` — não marcado como unitário
- `test_sem_termos_publicados_nao_conclui` — não marcado como unitário
- `test_conta_desativada_de_integrante_bloqueia` — não marcado como unitário
- `test_fora_do_prazo_pelo_status` — não marcado como unitário
- `test_fora_do_prazo_pelas_datas_do_edital` — não marcado como unitário
- `test_dentro_das_datas_do_edital` — não marcado como unitário
- `test_nao_conclui_duas_vezes` — não marcado como unitário
- `test_conclusao_fecha_a_composicao_e_cancela_convites_em_aberto` — não marcado como unitário
- `test_aprovar_o_ultimo_comprovante_homologa_a_equipe` — não marcado como unitário
- `test_recusar_um_comprovante_nao_homologa` — não marcado como unitário
- `test_homologacao_volta_a_pendente_e_retorna_quando_os_requisitos_voltam` — não marcado como unitário
- `test_reavaliacao_ignora_equipes_em_formacao_e_nao_homologadas` — não marcado como unitário
- `test_so_o_organizador_reavalia` — não marcado como unitário
- `test_reavaliar_hackathon_inexistente` — não marcado como unitário
- `test_painel_mostra_cada_integrante_e_o_que_falta` — não marcado como unitário
- `test_painel_lista_o_que_impede_a_conclusao` — não marcado como unitário
- `test_painel_depois_da_conclusao_traz_o_protocolo` — não marcado como unitário
- `test_painel_da_equipe_homologada_nao_tem_pendencias` — não marcado como unitário
- `test_so_o_lider_ve_a_acao_de_concluir` — não marcado como unitário
- `test_painel_restrito_a_integrantes` — não marcado como unitário
- `test_painel_nao_expoe_dados_alem_do_necessario` — não marcado como unitário
- `test_banco_barra_segundo_protocolo_de_inscricao_da_mesma_equipe` — não marcado como unitário

### `test_inscricao_service.py` — 4 funções

- `test_conclusao_emite_protocolo_e_informa_se_a_equipe_foi_homologada` — não marcado como unitário
- `test_impedimentos_da_inscricao_nao_geram_protocolo_nem_gravacao` — não marcado como unitário
- `test_falha_na_conclusao_solicita_rollback_e_preserva_erro_original` — não marcado como unitário
- `test_falha_na_reavaliacao_do_hackathon_solicita_rollback` — não marcado como unitário

### `test_membros_equipe.py` — 28 funções

- `test_alterar_membros_respeita_periodo_do_edital` — não marcado como unitário
- `test_listar_membros_restritos_a_equipe` — não marcado como unitário
- `test_estranho_nao_lista_membros` — não marcado como unitário
- `test_lider_altera_funcao_sem_mudar_identidade_ou_quantidade` — não marcado como unitário
- `test_patch_vazio_preserva_funcao_e_null_limpa_funcao` — não marcado como unitário
- `test_dev_altera_membro_sem_vinculo` — não marcado como unitário
- `test_remover_abaixo_do_minimo_preserva_lider_e_revoga_acesso` — não marcado como unitário
- `test_apenas_lider_da_propria_equipe_altera` — não marcado como unitário
- `test_exigir_token_e_conta_ativa` — não marcado como unitário
- `test_nao_rebaixar_lider` — não marcado como unitário
- `test_nao_remover_lider` — não marcado como unitário
- `test_nao_promover_outro_membro_a_lider` — não marcado como unitário
- `test_reenviar_funcao_lider_e_idempotente` — não marcado como unitário
- `test_nao_alterar_usuario_de_outra_equipe` — não marcado como unitário
- `test_alteracao_nao_afeta_vinculo_do_mesmo_usuario_em_outra_edicao` — não marcado como unitário
- `test_equipe_inexistente` — não marcado como unitário
- `test_usuario_sem_vinculo_nao_e_adicionado` — não marcado como unitário
- `test_composicao_fechada_fora_das_inscricoes` — não marcado como unitário
- `test_composicao_fechada_fora_de_formacao` — não marcado como unitário
- `test_dev_tambem_respeita_periodo_e_situacao` — não marcado como unitário
- `test_patch_rejeita_campos_indevidos` — não marcado como unitário
- `test_nao_existe_inclusao_direta` — não marcado como unitário
- `test_remocao_preserva_historico_e_reconvite_a_mesma_equipe_fica_bloqueado` — não marcado como unitário
- `test_remocao_libera_vaga_mantendo_maximo_configurado` — não marcado como unitário
- `test_remover_permite_corrigir_equipe_com_maximo_reduzido` — não marcado como unitário
- `test_removido_pode_aceitar_convite_de_outra_equipe_da_mesma_edicao` — não marcado como unitário
- `test_falha_depois_do_flush_reverte_alteracao` — não marcado como unitário
- `test_swagger_documenta_membros_e_restricoes` — não marcado como unitário

### `test_mentores.py` — 44 funções

- `test_cadastro_por_perfis_autorizados` — não marcado como unitário
- `test_campos_obrigatorios` — não marcado como unitário
- `test_campos_invalidos` — não marcado como unitário
- `test_email_duplicado_entre_perfis` — não marcado como unitário
- `test_perfis_proibidos` — não marcado como unitário
- `test_admin_sem_token` — não marcado como unitário
- `test_gestor_pendente_nao_cadastra` — não marcado como unitário
- `test_listar_consultar_editar` — não marcado como unitário
- `test_edicao_nao_contorna_validacoes` — não marcado como unitário
- `test_edicao_email_duplicado` — não marcado como unitário
- `test_consulta_nao_confunde_outro_perfil` — não marcado como unitário
- `test_convite_seguro_e_entrega_pela_fila` — não marcado como unitário
- `test_consulta_convite_exibe_perfil_e_termos` — não marcado como unitário
- `test_ativacao_completa_aceites_login_e_uso_unico` — não marcado como unitário
- `test_token_recusado` — não marcado como unitário
- `test_ativacao_incompleta_nao_consume_token` — não marcado como unitário
- `test_rejeita_aceite_repetido_ou_desatualizado` — não marcado como unitário
- `test_reenvio_revoga_token_antigo` — não marcado como unitário
- `test_desativacao_revoga_acesso_preserva_dados_e_reativacao` — não marcado como unitário
- `test_admin_nao_ativa_mentor_pendente_e_desativacao_revoga_convite` — não marcado como unitário
- `test_alterar_email_exige_nova_ativacao` — não marcado como unitário
- `test_ativacoes_simultaneas_consumem_token_uma_vez` — não marcado como unitário
- `test_elegibilidade_be_s5_11` — não marcado como unitário
- `test_falha_de_fila_mantem_cadastro_pendente` — não marcado como unitário
- `test_rollback_nao_deixa_cadastro_convite_ou_email` — não marcado como unitário
- `test_operacoes_administrativas_autorizadas` — não marcado como unitário
- `test_cadastro_generico_nao_contorna_rn33` — não marcado como unitário
- `test_cadastro_generico_envia_convite_sem_senha` — não marcado como unitário
- `test_cadastro_dos_demais_perfis_preserva_contrato` — não marcado como unitário
- `test_convite_nao_autentica_nem_acessa_rota_de_negocio` — não marcado como unitário
- `test_aceites_de_outra_edicao_nao_ativam` — não marcado como unitário
- `test_falha_apos_aceites_desfaz_ativacao` — não marcado como unitário
- `test_reativacao_exige_termos_e_convite_renovado_preserva_senha` — não marcado como unitário
- `test_desativacao_simultanea_a_ativacao_impede_acesso` — não marcado como unitário
- `test_edicao_do_convite_e_aceites_em_duas_edicoes_validas` — não marcado como unitário
- `test_reenvio_e_clientes_independentes_por_edicao` — não marcado como unitário
- `test_dois_convites_antes_do_worker_entregam_apenas_o_atual` — não marcado como unitário
- `test_worker_descarta_convite_revogado_depois_de_reservar` — não marcado como unitário
- `test_mensagem_ja_enviada_permanece_no_historico` — não marcado como unitário
- `test_envio_em_andamento_termina_antes_da_revogacao` — não marcado como unitário
- `test_falha_enfileiramento_visivel_e_recuperacao_sem_segredos` — não marcado como unitário
- `test_falha_entrega_visivel_e_novo_convite` — não marcado como unitário
- `test_rollback_do_reenvio_preserva_convite_e_outbox_anteriores` — não marcado como unitário
- `test_openapi_contrato_de_edicao_e_pendencia` — não marcado como unitário

### `test_migrations.py` — 38 funções

- `test_migration_aplicada` — não marcado como unitário
- `test_enums_batem_com_banco` — não marcado como unitário
- `test_models_batem_com_banco` — não marcado como unitário
- `test_orm_usa_padroes_do_banco` — não marcado como unitário
- `test_pessoa_em_duas_equipes_do_mesmo_hackathon` — não marcado como unitário
- `test_pessoa_em_equipes_de_hackathons_diferentes` — não marcado como unitário
- `test_membro_com_hackathon_diferente_do_da_equipe` — não marcado como unitário
- `test_um_lider_por_equipe` — não marcado como unitário
- `test_min_integrantes_maior_que_max` — não marcado como unitário
- `test_convite_pendente_repetido` — não marcado como unitário
- `test_novo_convite_depois_de_recusa` — não marcado como unitário
- `test_convite_aceito_sem_data_de_resposta` — não marcado como unitário
- `test_aceite_duplicado` — não marcado como unitário
- `test_duas_versoes_vigentes_do_mesmo_termo` — não marcado como unitário
- `test_termo_sem_conteudo_nem_url` — não marcado como unitário
- `test_comprovante_recusado_sem_motivo` — não marcado como unitário
- `test_reenvio_de_comprovante_depois_de_recusa` — não marcado como unitário
- `test_dois_comprovantes_pendentes` — não marcado como unitário
- `test_tema_com_ods_invalido` — não marcado como unitário
- `test_rascunho_incompleto_e_aceito` — não marcado como unitário
- `test_proposta_enviada_sem_tema` — não marcado como unitário
- `test_proposta_enviada_completa` — não marcado como unitário
- `test_duas_propostas_da_mesma_equipe` — não marcado como unitário
- `test_proposta_com_tema_de_outro_hackathon` — não marcado como unitário
- `test_protocolo_de_proposta_sem_submissao` — não marcado como unitário
- `test_usuario_novo_fica_ativo` — não marcado como unitário
- `test_papel_antigo_nao_existe_mais` — não marcado como unitário
- `test_mentor_com_max_equipes_zero` — não marcado como unitário
- `test_migration_de_autenticacao_aplicada` — não marcado como unitário
- `test_usuario_novo_nasce_ativo_sem_senha_nem_bloqueio` — não marcado como unitário
- `test_email_repetido_em_outras_maiusculas` — não marcado como unitário
- `test_tentativas_de_login_negativas` — não marcado como unitário
- `test_migration_de_rubricas_aplicada` — não marcado como unitário
- `test_duas_rubricas_na_mesma_edicao` — não marcado como unitário
- `test_criterio_de_rubrica_invalido` — não marcado como unitário
- `test_criterio_repetido_na_rubrica` — não marcado como unitário
- `test_rascunho_de_rubrica_pode_ser_alterado` — não marcado como unitário
- `test_criterio_de_rubrica_publicada_nao_muda` — não marcado como unitário

### `test_notificacao_service.py` — 5 funções

- `test_pagina_vazia_preserva_total_do_filtro_sem_buscar_pareceres` — não marcado como unitário
- `test_pareceres_sao_reutilizados_por_proposta_sem_misturar_resultados` — não marcado como unitário
- `test_nova_listagem_busca_parecer_atualizado` — não marcado como unitário
- `test_falha_ao_ler_segunda_equipe_nao_persiste_lote_parcial` — não marcado como unitário
- `test_avisos_da_central_sao_adicionados_depois_do_flush_dos_avisos_de_resultado` — não marcado como unitário

### `test_notificacoes.py` — 49 funções

- `test_notificar_grava_um_aviso_por_destinatario` — não marcado como unitário
- `test_repetir_o_mesmo_fato_nao_duplica` — não marcado como unitário
- `test_destinatario_repetido_na_lista_recebe_uma_vez` — não marcado como unitário
- `test_sem_destinatarios_nao_faz_nada` — não marcado como unitário
- `test_a_mesma_chave_vale_por_usuario` — não marcado como unitário
- `test_gravacoes_simultaneas_do_mesmo_fato_criam_um_so_aviso` — não marcado como unitário
- `test_resultado_nao_passa_pela_funcao_unica` — não marcado como unitário
- `test_referencia_exige_tipo_e_id_juntos` — não marcado como unitário
- `test_falha_ao_gravar_nao_derruba_a_acao_principal` — não marcado como unitário
- `test_erro_da_escrita_anterior_nao_e_engolido_como_falha_do_aviso` — não marcado como unitário
- `test_chat_nao_enfileira_email` — não marcado como unitário
- `test_o_servico_de_notificacao_nao_depende_do_modulo_de_email` — não marcado como unitário
- `test_todos_os_tipos_sao_aceitos` — não marcado como unitário
- `test_listagem_exige_login` — não marcado como unitário
- `test_conta_pendente_nao_acessa` — não marcado como unitário
- `test_item_generico_tem_os_campos_da_central` — não marcado como unitário
- `test_marcar_como_lida_e_idempotente` — não marcado como unitário
- `test_marcar_todas_como_lidas` — não marcado como unitário
- `test_filtro_por_tipo` — não marcado como unitário
- `test_paginacao_com_total_no_cabecalho` — não marcado como unitário
- `test_total_acompanha_o_filtro` — não marcado como unitário
- `test_parametros_invalidos` — não marcado como unitário
- `test_o_limite_padrao_e_100` — não marcado como unitário
- `test_cors_expoe_o_total_ao_navegador` — não marcado como unitário
- `test_ninguem_ve_notificacao_de_outro` — não marcado como unitário
- `test_dev_so_ve_as_proprias` — não marcado como unitário
- `test_marcar_a_de_outro_da_404_igual_a_inexistente_e_nao_altera` — não marcado como unitário
- `test_marcar_todas_nao_toca_nas_dos_outros` — não marcado como unitário
- `test_id_invalido_da_422` — não marcado como unitário
- `test_leituras_simultaneas_sao_consistentes` — não marcado como unitário
- `test_swagger_documenta_as_rotas_e_os_erros` — não marcado como unitário
- `test_resposta_do_rf33_continua_valida_e_ganha_so_campos_novos` — não marcado como unitário
- `test_marcar_resultado_como_lido_pelo_notificacao_id_mantem_o_formato` — não marcado como unitário
- `test_resultado_convive_com_os_demais_tipos_na_mesma_lista` — não marcado como unitário
- `test_convite_avisa_quem_ja_tem_conta_e_o_email_continua` — não marcado como unitário
- `test_convite_a_quem_nao_tem_conta_so_gera_email` — não marcado como unitário
- `test_resposta_ao_convite_avisa_o_lider` — não marcado como unitário
- `test_resposta_recusada_pelas_regras_nao_avisa` — não marcado como unitário
- `test_falha_ao_notificar_nao_derruba_o_convite_nem_o_email` — não marcado como unitário
- `test_falha_ao_notificar_a_resposta_nao_desfaz_o_aceite` — não marcado como unitário
- `test_inscricao_concluida_avisa_cada_integrante` — não marcado como unitário
- `test_equipe_homologada_avisa_uma_vez_cada_integrante` — não marcado como unitário
- `test_conclusao_recusada_nao_avisa` — não marcado como unitário
- `test_envio_da_proposta_avisa_so_o_lider` — não marcado como unitário
- `test_resultado_cria_a_central_junto_do_rf33_para_todos` — não marcado como unitário
- `test_atribuicao_de_mentor_notifica_equipe_e_mentor_na_central` — não marcado como unitário
- `test_substituicao_notifica_o_mentor_anterior` — não marcado como unitário
- `test_falha_ao_publicar_deixa_o_evento_pendente_e_mantem_a_atribuicao` — não marcado como unitário
- `test_backfill_traz_o_historico_como_lido` — não marcado como unitário

### `test_organizacao_security.py` — 4 funções

- `test_gestor_do_hackathon_valida_diretamente_a_edicao` — não marcado como unitário
- `test_dependencia_confere_a_organizacao_da_edicao_do_recurso` — não marcado como unitário
- `test_gestor_de_mentor_responde_404_para_mentor_de_outra_organizacao` — não marcado como unitário
- `test_atribuicao_consulta_mentor_quando_ha_id` — não marcado como unitário

### `test_organizacoes.py` — 15 funções

- `test_hackathon_criado_pertence_a_organizacao_de_quem_cria` — não marcado como unitário
- `test_painel_lista_so_os_hackathons_da_organizacao` — não marcado como unitário
- `test_vitrine_filtra_por_organizacao` — não marcado como unitário
- `test_organizador_de_outra_organizacao_recebe_403` — não marcado como unitário
- `test_dev_gerencia_hackathon_de_qualquer_organizacao` — não marcado como unitário
- `test_termos_publicados_pela_organizacao_viram_os_vigentes` — não marcado como unitário
- `test_comprovantes_ficam_na_fila_da_organizacao_dona` — não marcado como unitário
- `test_usuario_cadastrado_por_gestor_entra_na_organizacao_dele` — não marcado como unitário
- `test_minha_organizacao` — não marcado como unitário
- `test_rotas_do_hackathon_e_da_equipe_ficam_na_organizacao` — não marcado como unitário
- `test_mentor_pertence_a_organizacao_e_some_para_as_outras` — não marcado como unitário
- `test_outra_organizacao_nao_convida_mentor_para_o_hackathon_dela` — não marcado como unitário
- `test_fila_de_emails_mostra_so_a_organizacao` — não marcado como unitário
- `test_gestao_de_usuarios_fica_na_organizacao` — não marcado como unitário
- `test_ultimo_organizador_conta_por_organizacao` — não marcado como unitário

### `test_painel_mentor.py` — 21 funções

- `test_painel_agrega_progresso_e_pendencias` — não marcado como unitário
- `test_edicao_sem_calendario` — não marcado como unitário
- `test_mentor_sem_equipes` — não marcado como unitário
- `test_paginacao_mantem_resumo_de_todas_as_equipes` — não marcado como unitário
- `test_parametros_invalidos` — não marcado como unitário
- `test_filtros_por_edicao_e_equipe` — não marcado como unitário
- `test_detalhe_traz_integrantes_calendario_e_entregas` — não marcado como unitário
- `test_edicao_encerrada_nao_tem_pendencias_em_aberto` — não marcado como unitário
- `test_nao_vaza_dados_sensiveis` — não marcado como unitário
- `test_equipe_nao_designada_e_de_outro_mentor` — não marcado como unitário
- `test_mentor_substituido_perde_o_acesso_e_o_novo_ve_o_historico` — não marcado como unitário
- `test_atribuicao_encerrada` — não marcado como unitário
- `test_equipe_que_deixou_de_ser_elegivel` — não marcado como unitário
- `test_equipe_reprovada_nao_aparece_mesmo_com_vinculo_no_banco` — não marcado como unitário
- `test_isolamento_entre_organizacoes` — não marcado como unitário
- `test_exige_autenticacao` — não marcado como unitário
- `test_perfis_sem_acesso` — não marcado como unitário
- `test_mentor_pendente_ou_desativado` — não marcado como unitário
- `test_dev_ve_apenas_os_proprios_vinculos` — não marcado como unitário
- `test_situacao_do_marco_sem_entrega` — não marcado como unitário
- `test_situacao_do_marco_com_entrega` — não marcado como unitário

### `test_perfil_senha.py` — 51 funções

- `test_me_devolve_os_dados_e_o_alias_antigo` — não marcado como unitário
- `test_me_sem_token_ou_com_conta_desativada` — não marcado como unitário
- `test_patch_me_altera_so_o_que_foi_enviado` — não marcado como unitário
- `test_patch_me_recusa_campos_que_a_pessoa_nao_controla` — não marcado como unitário
- `test_patch_me_recusa_nulo_e_nome_vazio` — não marcado como unitário
- `test_dados_de_mentor_so_para_mentor` — não marcado como unitário
- `test_conta_pendente_consulta_e_edita_o_proprio_perfil` — não marcado como unitário
- `test_pedido_responde_igual_com_ou_sem_conta` — não marcado como unitário
- `test_pedido_ignora_maiusculas_no_email` — não marcado como unitário
- `test_email_de_recuperacao_traz_so_o_link` — não marcado como unitário
- `test_token_guardado_so_como_hash` — não marcado como unitário
- `test_sem_email_para_conta_que_nao_pode_entrar` — não marcado como unitário
- `test_conta_pendente_pode_recuperar_a_senha` — não marcado como unitário
- `test_pedidos_em_sequencia_nao_geram_outro_email` — não marcado como unitário
- `test_novo_pedido_gasta_o_link_anterior` — não marcado como unitário
- `test_redefinir_troca_a_senha_e_encerra_as_sessoes` — não marcado como unitário
- `test_redefinir_libera_conta_bloqueada_e_confirma_o_email` — não marcado como unitário
- `test_link_so_funciona_uma_vez` — não marcado como unitário
- `test_link_vencido_e_recusado` — não marcado como unitário
- `test_token_inventado_tem_a_mesma_resposta_do_vencido` — não marcado como unitário
- `test_token_com_tamanho_invalido` — não marcado como unitário
- `test_senha_fraca_nao_gasta_o_link` — não marcado como unitário
- `test_link_de_conta_desativada_depois_do_pedido_e_recusado` — não marcado como unitário
- `test_dois_usos_simultaneos_do_mesmo_link` — não marcado como unitário
- `test_trocar_senha_devolve_novo_token_e_derruba_os_antigos` — não marcado como unitário
- `test_trocar_senha_com_senha_atual_errada` — não marcado como unitário
- `test_senha_atual_errada_repetida_bloqueia_a_conta` — não marcado como unitário
- `test_trocar_senha_recusa_senha_nova_ruim` — não marcado como unitário
- `test_trocar_senha_gasta_pedido_de_redefinicao_aberto` — não marcado como unitário
- `test_logout_invalida_todos_os_tokens_da_conta` — não marcado como unitário
- `test_logout_sem_token_e_com_token_ja_encerrado` — não marcado como unitário
- `test_conta_pendente_pode_encerrar_a_sessao` — não marcado como unitário
- `test_sessao_informa_quando_vence` — não marcado como unitário
- `test_token_com_versao_de_sessao_diferente_e_recusado` — não marcado como unitário
- `test_token_antigo_sem_versao_vale_como_zero` — não marcado como unitário
- `test_versao_de_sessao_invalida_no_token` — não marcado como unitário
- `test_cadastro_envia_o_link_de_confirmacao` — não marcado como unitário
- `test_confirmar_email_marca_o_endereco_e_nao_exige_login` — não marcado como unitário
- `test_confirmacao_nao_bloqueia_o_login` — não marcado como unitário
- `test_confirmar_com_token_de_outra_finalidade` — não marcado como unitário
- `test_reenviar_confirmacao` — não marcado como unitário
- `test_reenviar_confirmacao_em_sequencia_nao_duplica` — não marcado como unitário
- `test_reenviar_confirmacao_de_email_ja_confirmado` — não marcado como unitário
- `test_troca_de_email_so_vale_depois_de_confirmar` — não marcado como unitário
- `test_troca_de_email_exige_a_senha` — não marcado como unitário
- `test_troca_para_email_de_outra_conta` — não marcado como unitário
- `test_troca_para_o_mesmo_email` — não marcado como unitário
- `test_troca_com_email_invalido` — não marcado como unitário
- `test_outro_pedido_de_troca_gasta_o_anterior` — não marcado como unitário
- `test_endereco_tomado_antes_da_confirmacao` — não marcado como unitário
- `test_confirmacao_de_conta_desativada_e_recusada` — não marcado como unitário

### `test_perfil_service.py` — 12 funções

- `test_dados_reservados_nao_fazem_parte_do_contrato_de_edicao` — não marcado como unitário
- `test_edicao_rejeita_nulo_mas_aceita_ausencia` — não marcado como unitário
- `test_edicao_altera_somente_os_campos_enviados` — não marcado como unitário
- `test_campos_de_mentoria_exigem_o_papel_de_mentor` — não marcado como unitário
- `test_conta_e_sessao_sao_revalidadas_apos_a_trava` — não marcado como unitário
- `test_reenvio_de_confirmacao_respeita_situacao_e_intervalo` — não marcado como unitário
- `test_troca_de_email_so_enfileira_confirmacao_para_endereco_novo` — não marcado como unitário
- `test_confirmacao_desfaz_uso_do_link_quando_nao_pode_atualizar` — não marcado como unitário
- `test_confirmacao_grava_endereco_normalizado_e_revoga_links_anteriores` — não marcado como unitário
- `test_troca_de_senha_rejeita_senha_igual` — não marcado como unitário
- `test_troca_de_senha_revoga_sessoes_e_links_de_redefinicao` — não marcado como unitário
- `test_logout_em_todos_os_dispositivos_confirma_revogacao` — não marcado como unitário

### `test_permissoes.py` — 28 funções

- `test_me_devolve_os_dados_de_quem_esta_logado` — não marcado como unitário
- `test_conta_pendente_consulta_os_proprios_dados` — não marcado como unitário
- `test_fluxo_completo_login_e_consulta` — não marcado como unitário
- `test_sem_token` — não marcado como unitário
- `test_token_invalido` — não marcado como unitário
- `test_token_vencido` — não marcado como unitário
- `test_token_adulterado` — não marcado como unitário
- `test_token_de_usuario_que_nao_existe` — não marcado como unitário
- `test_token_de_conta_desativada_deixa_de_valer` — não marcado como unitário
- `test_troca_de_perfil_vale_no_pedido_seguinte` — não marcado como unitário
- `test_cadastro_de_usuario_sem_token` — não marcado como unitário
- `test_perfil_sem_permissao_nao_cadastra_usuarios` — não marcado como unitário
- `test_conta_pendente_nao_cadastra_usuarios` — não marcado como unitário
- `test_organizador_cadastra_qualquer_perfil_de_negocio` — não marcado como unitário
- `test_organizador_nao_cadastra_dev` — não marcado como unitário
- `test_comite_cientifico_cadastra_comite_tecnico_e_mentor` — não marcado como unitário
- `test_comite_cientifico_nao_cadastra_os_demais_perfis` — não marcado como unitário
- `test_dev_acessa_a_rota_e_cadastra_qualquer_perfil` — não marcado como unitário
- `test_usuario_cadastrado_consegue_entrar` — não marcado como unitário
- `test_cadastro_de_mentor_guarda_os_dados_do_perfil` — não marcado como unitário
- `test_cadastro_de_usuario_com_email_repetido` — não marcado como unitário
- `test_cadastro_de_usuario_com_senha_fraca` — não marcado como unitário
- `test_hierarquia_de_cadastro` — unitário
- `test_lista_os_perfis_que_o_usuario_pode_cadastrar` — não marcado como unitário
- `test_perfil_sem_permissao_nao_lista_perfis` — não marcado como unitário
- `test_lista_de_perfis_sem_token` — não marcado como unitário
- `test_todo_perfil_listado_pode_ser_cadastrado` — unitário
- `test_gestor_precisa_poder_gerenciar_a_origem_e_o_destino_da_troca` — unitário

### `test_recuperacao_senha_service.py` — 4 funções

- `test_solicitacao_inelegivel_nao_emite_token_ou_email` — não marcado como unitário
- `test_solicitacao_valida_emite_e_enfileira_o_link_na_mesma_transacao` — não marcado como unitário
- `test_redefinicao_desfaz_consumo_quando_a_conta_nao_pode_ser_alterada` — não marcado como unitário
- `test_redefinicao_revoga_sessoes_e_links_e_desbloqueia_a_conta` — não marcado como unitário

### `test_reenvio_convite.py` — 32 funções

- `test_reenvio_gera_token_novo_e_invalida_o_anterior` — não marcado como unitário
- `test_reenvio_renova_a_validade_de_um_link_vencido` — não marcado como unitário
- `test_o_aviso_novo_usa_a_chave_do_envio_e_retira_o_antigo_da_fila` — não marcado como unitário
- `test_aviso_que_o_worker_ja_pegou_nao_e_cancelado_e_nao_da_erro` — não marcado como unitário
- `test_dois_links_diferentes_nunca_valem_ao_mesmo_tempo_e_o_400_e_identico` — não marcado como unitário
- `test_reenvio_para_quem_ja_tem_conta_usa_a_central_e_o_email_de_convites` — não marcado como unitário
- `test_convite_pos_cadastro_reenviado_vira_aviso_de_conta_e_mata_o_link` — não marcado como unitário
- `test_so_o_lider_reenvia` — não marcado como unitário
- `test_dev_tambem_reenvia` — não marcado como unitário
- `test_conta_pendente_nao_reenvia` — não marcado como unitário
- `test_convite_que_nao_pode_mais_ser_renovado_da_409` — não marcado como unitário
- `test_reenvio_antes_do_intervalo_da_429_com_retry_after` — não marcado como unitário
- `test_limite_de_reenvios_da_409_e_zera_o_proximo_reenvio` — não marcado como unitário
- `test_proximo_reenvio_considera_so_o_intervalo` — não marcado como unitário
- `test_corrigir_so_o_nome_nao_envia_nada_nem_conta_nos_limites` — não marcado como unitário
- `test_trocar_o_email_invalida_o_link_antigo_e_avisa_o_endereco_novo` — não marcado como unitário
- `test_trocar_o_email_para_quem_ja_tem_conta_liga_o_convite_a_ela` — não marcado como unitário
- `test_trocar_o_email_de_quem_tem_conta_marca_o_aviso_antigo_como_lido` — não marcado como unitário
- `test_a_troca_de_email_conta_no_limite_sem_esperar_o_intervalo` — não marcado como unitário
- `test_o_reenvio_simples_conta_o_que_a_troca_de_email_ja_gastou` — não marcado como unitário
- `test_correcao_nao_aceita_email_repetido_integrante_nem_lider` — não marcado como unitário
- `test_correcao_respeita_o_maximo_de_integrantes` — não marcado como unitário
- `test_corpo_invalido_da_422` — não marcado como unitário
- `test_so_o_lider_corrige` — não marcado como unitário
- `test_dois_reenvios_simultaneos_geram_um_unico_token_valido` — não marcado como unitário
- `test_troca_de_email_e_reenvio_simultaneos_deixam_um_so_token_valido` — não marcado como unitário
- `test_duas_trocas_de_email_simultaneas_deixam_um_so_token_valido` — não marcado como unitário
- `test_resposta_e_log_nao_vazam_token_nem_email_de_terceiros` — não marcado como unitário
- `test_swagger_documenta_reenvio_e_correcao` — não marcado como unitário
- `test_convite_posterior_nao_da_acesso_antecipado_a_equipe_em_formacao` — não marcado como unitário
- `test_o_convidado_define_a_propria_senha_e_ninguem_recebe_credenciais` — não marcado como unitário
- `test_migration_do_reenvio_de_convites` — não marcado como unitário

### `test_resultado.py` — 16 funções

- `test_media_arredonda_so_no_fim_com_half_up` — unitário
- `test_consolida_notas_e_classifica` — não marcado como unitário
- `test_empate_na_media_desempata_por_recomendacoes_de_aprovacao` — não marcado como unitário
- `test_avaliacao_faltando_ou_em_rascunho_impede_homologar` — não marcado como unitário
- `test_avaliadores_insuficientes_e_quantidade_nao_configurada` — não marcado como unitário
- `test_sem_propostas_nao_homologa` — não marcado como unitário
- `test_homologa_grava_auditoria_e_bloqueia_resultado` — não marcado como unitário
- `test_depois_de_homologado_avaliacao_e_distribuicao_ficam_bloqueadas` — não marcado como unitário
- `test_banco_impede_alterar_resultado_homologado` — não marcado como unitário
- `test_lista_de_aprovadas_invalida_responde_422` — não marcado como unitário
- `test_corpo_com_campo_extra_responde_422` — não marcado como unitário
- `test_so_organizador_consulta_e_homologa` — não marcado como unitário
- `test_sem_token_responde_401_e_dev_pode_homologar` — não marcado como unitário
- `test_hackathon_inexistente_responde_404` — não marcado como unitário
- `test_lista_publica_so_aparece_depois_da_homologacao` — não marcado como unitário
- `test_lista_publica_mostra_equipe_tema_e_titulo_sem_login` — não marcado como unitário

### `test_resultado_service.py` — 5 funções

- `test_empate_em_media_e_recomendacoes_prioriza_envio_mais_antigo` — não marcado como unitário
- `test_empate_completo_desempata_por_identificador` — não marcado como unitário
- `test_empate_sem_data_fica_depois_de_proposta_com_data` — não marcado como unitário
- `test_nota_zero_entra_na_classificacao_e_proposta_sem_nota_fica_sem_posicao` — não marcado como unitário
- `test_media_preserva_arredondamento_e_precisao_do_chamador` — não marcado como unitário

### `test_rubrica.py` — 24 funções

- `test_normalizar_nome_ignora_acentos_maiusculas_e_espacos` — unitário
- `test_criterios_minimos_faltantes` — unitário
- `test_pendencias_para_publicar` — unitário
- `test_rubrica_lista_criterios_obrigatorios_ausentes_mesmo_com_peso_total_correto` — unitário
- `test_prazo_de_publicacao` — unitário
- `test_organizador_salva_rascunho_incompleto_com_pendencias` — não marcado como unitário
- `test_salvar_substitui_a_lista_e_mantem_a_ordem` — não marcado como unitário
- `test_criterio_invalido` — não marcado como unitário
- `test_nomes_repetidos_na_rubrica` — não marcado como unitário
- `test_outros_perfis_nao_editam_rubrica` — não marcado como unitário
- `test_dev_edita_e_publica` — não marcado como unitário
- `test_rubrica_de_hackathon_inexistente` — não marcado como unitário
- `test_rascunho_inexistente` — não marcado como unitário
- `test_publica_e_consulta_sem_login` — não marcado como unitário
- `test_rubrica_nao_publicada_nao_aparece_para_o_publico` — não marcado como unitário
- `test_publicar_exige_soma_100` — não marcado como unitário
- `test_publicar_exige_criterios_minimos_da_rn10` — não marcado como unitário
- `test_criterios_minimos_aceitam_variacao_de_escrita` — não marcado como unitário
- `test_publicar_sem_criterios` — não marcado como unitário
- `test_publicar_antes_das_inscricoes` — não marcado como unitário
- `test_rubrica_publicada_nao_muda` — não marcado como unitário
- `test_publicacoes_simultaneas_geram_um_sucesso` — não marcado como unitário
- `test_banco_impede_alterar_rubrica_publicada` — não marcado como unitário
- `test_banco_permite_remover_a_rubrica_inteira` — não marcado como unitário

### `test_senha.py` — 7 funções

- `test_senha_valida` — não marcado como unitário
- `test_senha_fraca` — não marcado como unitário
- `test_hash_nao_guarda_a_senha_e_confere` — não marcado como unitário
- `test_senha_errada_nao_confere` — não marcado como unitário
- `test_hash_invalido_nao_confere` — não marcado como unitário
- `test_mesma_senha_gera_hashes_diferentes` — não marcado como unitário
- `test_verificacao_falsa_nao_levanta_erro` — não marcado como unitário

### `test_somente_leitura.py` — 9 funções

- `test_equipe_reprovada_recebe_409_em_cada_rota_de_escrita` — não marcado como unitário
- `test_dev_tambem_e_bloqueado_nas_rotas_de_escrita` — não marcado como unitário
- `test_equipe_reprovada_continua_consultando` — não marcado como unitário
- `test_equipe_aprovada_e_hackathon_sem_homologacao_nao_sao_bloqueados` — não marcado como unitário
- `test_equipe_sem_proposta_enviada_nao_e_bloqueada` — não marcado como unitário
- `test_homologacao_cria_notificacao_para_todos_os_integrantes` — não marcado como unitário
- `test_falha_ao_notificar_desfaz_a_homologacao` — não marcado como unitário
- `test_integrante_le_o_proprio_resultado_e_parecer` — não marcado como unitário
- `test_outra_equipe_nao_acessa_o_resultado` — não marcado como unitário

### `test_submissao_final.py` — 27 funções

- `test_normaliza_url_de_repositorio` — unitário
- `test_recusa_url_que_nao_identifica_diretamente_um_repositorio` — unitário
- `test_limites_de_tamanho_do_dono_e_repositorio` — unitário
- `test_repositorio_publico_e_exato_e_aceito_sem_seguir_redirecionamentos` — unitário
- `test_repositorio_inexistente_ou_redirecionado_e_recusado` — unitário
- `test_repositorio_privado_desabilitado_ou_com_nome_diferente_e_recusado` — unitário
- `test_resposta_invalida_do_github_e_tratada_como_falha_temporaria` — unitário
- `test_resposta_excessiva_do_github_e_interrompida` — unitário
- `test_falha_http_do_github_retorna_503` — unitário
- `test_timeout_na_conexao_com_github_retorna_503` — unitário
- `test_relatorio_exige_content_type_pdf` — unitário
- `test_relatorio_pdf_valido_e_preservado_byte_a_byte` — unitário
- `test_relatorio_ilegivel_e_recusado` — unitário
- `test_relatorio_pdf_criptografado_e_recusado` — unitário
- `test_relatorio_pdf_sem_paginas_e_recusado` — unitário
- `test_limite_de_bytes_e_cumulativo_e_inclusivo` — unitário
- `test_api_registra_submissao_final_e_persiste_artefatos` — não marcado como unitário
- `test_api_impede_uma_segunda_submissao_final` — não marcado como unitário
- `test_envios_concorrentes_nao_criam_duas_submissoes_finais` — não marcado como unitário
- `test_api_nao_persiste_pdf_ilegivel_nem_consulta_github` — não marcado como unitário
- `test_api_recusa_content_type_incorreto_sem_gravar` — não marcado como unitário
- `test_api_recusa_url_que_nao_e_de_repositorio_direto` — não marcado como unitário
- `test_api_exige_marco_final_configurado` — não marcado como unitário
- `test_api_recusa_envio_apos_o_prazo_do_marco` — não marcado como unitário
- `test_api_exige_que_o_autor_seja_lider_da_equipe` — não marcado como unitário
- `test_api_nao_aceita_equipe_com_proposta_reprovada` — não marcado como unitário
- `test_api_download_de_relatorio_exige_acesso_e_retorna_cabecalhos_privados` — não marcado como unitário

### `test_submissoes.py` — 26 funções

- `test_lider_cria_rascunho_incompleto_e_persistido` — não marcado como unitário
- `test_lider_salva_todos_os_campos_com_tema_valido` — não marcado como unitário
- `test_integrante_consulta_conteudo_e_ultimo_salvamento` — não marcado como unitário
- `test_permissoes_por_vinculo` — não marcado como unitário
- `test_papeis_sem_vinculo_nao_acessam_rascunhos` — não marcado como unitário
- `test_dev_cria_consulta_e_edita_sem_vinculo` — não marcado como unitário
- `test_autenticacao_e_conta_ativa` — não marcado como unitário
- `test_equipe_inexistente` — não marcado como unitário
- `test_rascunho_inexistente` — não marcado como unitário
- `test_uma_proposta_por_equipe` — não marcado como unitário
- `test_duas_criacoes_simultaneas_nao_duplicam` — não marcado como unitário
- `test_constraint_existente_trata_corrida_com_409` — não marcado como unitário
- `test_falha_apos_flush_nao_deixa_rascunho_parcial` — não marcado como unitário
- `test_patch_preserva_campos_omitidos_e_atualiza_ultimo_salvamento` — não marcado como unitário
- `test_patch_limpa_campo_opcional_com_null` — não marcado como unitário
- `test_patch_vazio_registra_salvamento_sem_perder_conteudo` — não marcado como unitário
- `test_tema_selecionado_precisa_existir_estar_ativo_e_ser_da_edicao` — não marcado como unitário
- `test_patch_permite_selecionar_outro_tema_valido` — não marcado como unitário
- `test_tema_antigo_inativo_nao_impede_editar_outros_campos_ou_limpar` — não marcado como unitário
- `test_ods_fora_do_intervalo_sao_recusados` — não marcado como unitário
- `test_corpo_rejeita_campos_controlados_pelo_servidor` — não marcado como unitário
- `test_proposta_enviada_nao_e_rascunho_nem_editavel` — não marcado como unitário
- `test_equipe_nao_homologada_fica_em_somente_leitura` — não marcado como unitário
- `test_rascunho_nao_exige_homologacao_nem_prazo_de_envio` — não marcado como unitário
- `test_swagger_documenta_contrato_e_nao_expoe_rotas_de_avaliacao` — não marcado como unitário
- `test_salvar_rascunho_nao_cria_avaliacao_ou_protocolo` — não marcado como unitário

### `test_temas.py` — 21 funções

- `test_comite_organizador_e_dev_cadastram_tema` — não marcado como unitário
- `test_outros_perfis_nao_cadastram_tema` — não marcado como unitário
- `test_cadastro_exige_token` — não marcado como unitário
- `test_tema_exige_titulo_descricao_e_ods` — não marcado como unitário
- `test_titulo_repetido_na_mesma_edicao` — não marcado como unitário
- `test_cadastro_em_hackathon_inexistente` — não marcado como unitário
- `test_edicao_altera_apenas_os_campos_enviados` — não marcado como unitário
- `test_edicao_nao_aceita_null_em_campo_obrigatorio` — não marcado como unitário
- `test_edicao_com_titulo_de_outro_tema` — não marcado como unitário
- `test_participante_nao_edita_tema` — não marcado como unitário
- `test_editar_tema_inexistente` — não marcado como unitário
- `test_tema_desativado_some_da_listagem_de_participantes` — não marcado como unitário
- `test_organizador_lista_inativos_quando_pede` — não marcado como unitário
- `test_participante_nao_pede_inativos` — não marcado como unitário
- `test_listagem_de_outra_edicao_nao_mistura` — não marcado como unitário
- `test_reativar_tema` — não marcado como unitário
- `test_tema_desativado_nao_pode_ser_escolhido_na_proposta` — não marcado como unitário
- `test_excluir_tema_sem_propostas` — não marcado como unitário
- `test_nao_exclui_tema_com_propostas` — não marcado como unitário
- `test_participante_nao_exclui_tema` — não marcado como unitário
- `test_temas_ativos_sao_publicos` — não marcado como unitário

### `test_temas_rubricas_comite.py` — 22 funções

- `test_catalogo_de_temas_ativos_e_publico` — não marcado como unitário
- `test_tema_desativado_nao_aparece_para_visitante` — não marcado como unitário
- `test_catalogo_de_edicao_inexistente` — não marcado como unitário
- `test_inativos_exigem_token` — não marcado como unitário
- `test_token_invalido_no_catalogo_retorna_401` — não marcado como unitário
- `test_outros_perfis_nao_pedem_inativos` — não marcado como unitário
- `test_comite_pendente_nao_pede_inativos` — não marcado como unitário
- `test_comite_gerencia_temas` — não marcado como unitário
- `test_escrita_de_tema_exige_token` — não marcado como unitário
- `test_comite_monta_e_publica_rubrica` — não marcado como unitário
- `test_rubrica_exige_token` — não marcado como unitário
- `test_outros_perfis_nao_editam_rubrica_do_projeto_final` — não marcado como unitário
- `test_fases_tem_criterios_e_pesos_independentes` — não marcado como unitário
- `test_rubrica_sem_fase_e_a_da_proposta` — não marcado como unitário
- `test_publicar_uma_fase_nao_publica_nem_trava_a_outra` — não marcado como unitário
- `test_fase_invalida` — não marcado como unitário
- `test_projeto_final_exige_minimos_da_rn10` — não marcado como unitário
- `test_projeto_final_pode_ser_publicado_depois_das_inscricoes` — não marcado como unitário
- `test_projeto_final_nao_publica_depois_do_resultado_homologado` — não marcado como unitário
- `test_rubrica_criada_sem_fase_fica_na_proposta` — não marcado como unitário
- `test_banco_permite_uma_rubrica_por_fase` — não marcado como unitário
- `test_avaliacao_cientifica_nao_usa_rubrica_do_projeto_final` — não marcado como unitário

### `test_token.py` — 12 funções

- `test_token_devolve_o_id_do_usuario` — não marcado como unitário
- `test_token_expira_no_prazo_configurado` — não marcado como unitário
- `test_token_vencido` — não marcado como unitário
- `test_token_assinado_com_outra_chave` — não marcado como unitário
- `test_token_adulterado` — não marcado como unitário
- `test_token_sem_expiracao` — não marcado como unitário
- `test_token_com_id_invalido` — não marcado como unitário
- `test_texto_qualquer_nao_e_token` — não marcado como unitário
- `test_token_carrega_a_versao_da_sessao` — não marcado como unitário
- `test_token_sem_versao_vale_como_zero` — não marcado como unitário
- `test_versao_de_sessao_que_nao_e_inteiro` — não marcado como unitário
- `test_segundos_restantes` — não marcado como unitário

### `test_token_usuario.py` — 4 funções

- `test_emitir_invalida_tokens_anteriores_antes_de_salvar_o_hash` — não marcado como unitário
- `test_consumir_busca_por_hash_e_finalidade_com_trava` — não marcado como unitário
- `test_tokens_indisponiveis_falham_sem_gravar` — não marcado como unitário
- `test_consumir_reavalia_o_uso_apos_atualizar_o_registro` — não marcado como unitário

### `test_validacao_links.py` — 8 funções

- `test_link_exige_https_e_host` — não marcado como unitário
- `test_link_rejeita_credenciais_embutidas` — não marcado como unitário
- `test_limite_de_tamanho_conta_o_link_apos_aparar_as_pontas` — não marcado como unitário
- `test_primeiro_tamanho_acima_do_limite_e_recusado` — não marcado como unitário
- `test_caracteres_de_controle_e_espacos_unicode_sao_recusados_no_meio_do_link` — não marcado como unitário
- `test_porta_invalida_da_erro_de_validacao` — não marcado como unitário
- `test_extensao_fora_do_caminho_nao_qualifica_link_como_imagem` — não marcado como unitário
- `test_link_de_imagem_preserva_espaco_codificado_e_parametros` — não marcado como unitário

### `test_validacao_submissao.py` — 6 funções

- `test_envio_exige_os_dois_limites_do_prazo` — não marcado como unitário
- `test_espacos_unicode_nao_preenchem_texto_obrigatorio` — não marcado como unitário
- `test_ods_validos_na_mesma_lista_nao_compensam_item_invalido` — não marcado como unitário
- `test_todas_as_pendencias_sao_informadas_juntas_na_ordem_do_formulario` — não marcado como unitário
- `test_documento_opcional_e_limites_de_ods_nao_bloqueiam_proposta_completa` — não marcado como unitário
- `test_prazo_de_propostas_independe_das_datas_de_inscricao` — não marcado como unitário

### `test_versionamento_proposta.py` — 24 funções

- `test_reenvio_cria_nova_versao_com_protocolo_proprio_e_preserva_a_anterior` — não marcado como unitário
- `test_cada_versao_avisa_o_protocolo_por_email` — não marcado como unitário
- `test_varios_reenvios_numeram_em_sequencia` — não marcado como unitário
- `test_reenvios_simultaneos_nao_repetem_numero_de_versao` — não marcado como unitário
- `test_dev_reenvia` — não marcado como unitário
- `test_reenvio_exige_token` — não marcado como unitário
- `test_so_o_lider_reenvia` — não marcado como unitário
- `test_historico_so_para_integrantes` — não marcado como unitário
- `test_rascunho_nao_pode_ser_reenviado` — não marcado como unitário
- `test_reenvio_depois_do_prazo` — não marcado como unitário
- `test_reenvio_depois_da_distribuicao` — não marcado como unitário
- `test_reenvio_com_avaliacao_registrada` — não marcado como unitário
- `test_reenvio_e_envio_depois_do_resultado_homologado` — não marcado como unitário
- `test_envio_original_depois_do_resultado_homologado` — não marcado como unitário
- `test_reenvio_de_equipe_nao_homologada` — não marcado como unitário
- `test_tema_inativo_ou_de_outra_edicao` — não marcado como unitário
- `test_nova_versao_precisa_estar_completa` — não marcado como unitário
- `test_proposta_legada_sem_historico_continua_consultavel` — não marcado como unitário
- `test_envio_espera_a_homologacao_em_andamento_e_respeita_o_resultado` — não marcado como unitário
- `test_nao_homologa_antes_do_fim_do_prazo_de_propostas` — não marcado como unitário
- `test_avaliacao_legada_incompleta_impede_homologar` — não marcado como unitário
- `test_avaliacao_enviada_sem_tudo_da_rf30_e_incompleta` — não marcado como unitário
- `test_homologa_todas_as_propostas_enviadas` — não marcado como unitário
- `test_migration_transforma_envios_existentes_na_versao_1` — não marcado como unitário
