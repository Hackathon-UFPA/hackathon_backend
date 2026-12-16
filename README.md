Hackathon Backend
=================

API de uma plataforma multi-organização de hackathons, construída com **FastAPI**: empresas e instituições de ensino cadastram a organização e conduzem os próprios hackathons, e participantes se inscrevem nos de qualquer organização. Cuida do cadastro e login, das equipes e convites, da inscrição e homologação, das propostas, dos temas e rubricas, da distribuição de propostas, do registro da avaliação científica e da homologação e divulgação do resultado.

## Stack

- **FastAPI** + **SQLModel** (async)
- **PostgreSQL 17** com migrations em **Flyway**
- **Poetry** para dependências (Python 3.13)
- **Docker Compose** para rodar tudo localmente
- **Ruff** (lint e formatação) e **pytest** (testes)
- **GitHub Actions** para CI e deploy

## Documentação

- [Contratos da API](docs/api-contratos.md): Swagger, autenticação e formato dos erros
- [Autenticação e permissões](docs/autenticacao.md): cadastro, login, perfil, recuperação de senha, sessão, gestão de contas e guia para o front (BE-S5-07)
- [Convites e termos](docs/convites-e-termos.md)
- [Conteúdo institucional e treinamento](docs/conteudo-institucional.md): página pública, regulamento com versões, FAQ, cronograma, apoiadores e agenda do treinamento (BE-S5-12)
- [Cadastro da equipe e dos integrantes em um fluxo](docs/cadastro-equipe-integrantes.md): cadastro próprio de quem é convidado sem conta, idempotência do `POST /equipes` e conta pendente respondendo ao convite (BE-S5-02)
- [Equipes e membros](docs/equipes-e-membros.md): inclui categorias e composição informada pelo líder (BE-S5-01)
- [Inscrição e homologação](docs/inscricao-e-homologacao.md)
- [Autodeclaração e comprovantes por tipo](docs/autodeclaracao-e-comprovantes.md): declaração do próprio vínculo, comprovante por tipo e homologação por categoria (BE-S5-03)
- [Cadastro por hackathon](docs/cadastro-por-hackathon.md): seleção explícita de edição, compatibilidade legada segura e ajustes do frontend (BE-S6-14)
- [Propostas](docs/propostas.md): envio definitivo, protocolo, reenvio e histórico de versões (BE-S5-09)
- [Temas e rubrica](docs/temas-e-rubrica.md): catálogo público, Comitê Científico e uma rubrica por fase (BE-S5-08)
- [Avaliação](docs/avaliacao.md): distribuição e registro da avaliação científica pela rubrica
- [Avaliação técnica](docs/avaliacao-tecnica.md): designação dos projetos finais ao Comitê Técnico, conflitos de interesse (BE-S6-09) e avaliação pela rubrica técnica (BE-S6-10)
- [Resultado](docs/resultado.md): homologação do resultado e propostas aprovadas públicas
- [Nota final](docs/nota-final.md): pesos por comitê, composição da nota e ranking por trilha (BE-S6-11)
- [Resultado final](docs/resultado-final.md): homologação do resultado técnico definitivo, painel privado da equipe, lista pública e aviso na central (BE-S6-12)
- [Premiação por trilha](docs/premiacoes.md): catálogo de prêmios, atribuição a finalistas, decisão do Organizador e auditoria (BE-S7-02)
- [Publicação dos resultados](docs/publicacao-resultados.md): página pública com vencedores, prêmios, finalistas e cronograma, prévia e retrato imutável (BE-S7-03)
- [Notificações e somente leitura](docs/notificacoes-e-somente-leitura.md): aviso do resultado às equipes e bloqueio de escrita das não aprovadas
- [E-mails](docs/emails.md): fila de envio, provedor SMTP, templates em português e acompanhamento
- [Exportação em CSV](docs/exportacao-csv.md): inscritos, avaliações e resultados em CSV seguro para planilhas, em fluxo contínuo e com registro de cada exportação (BE-S7-08)
- [Mentores](docs/mentores.md): cadastro, convite seguro, ativação com perfil e termos, desativação (BE-S5-10)
- [Central de notificações](docs/central-de-notificacoes.md): notificações in-app com leitura, contagem, idempotência e privacidade (BE-S5-04)
- [Lembretes de prazo](docs/lembretes-de-prazo.md): agendador, janelas, deduplicação, fuso e execuções verificáveis (BE-S7-06)
- [Comunicados](docs/comunicados.md): comunicados do Organizador por perfil, etapa, tema ou equipe, com agendamento, destinatários fixados, histórico e privacidade (BE-S7-07)
- [Atribuição de mentores](docs/atribuicao-mentores.md): equipes aprovadas, capacidade, histórico e notificações (BE-S5-11)
- [Fases do edital](docs/fases-do-edital.md): situação das fases, fluxo de status, reabertura das inscrições, prorrogação de prazos e histórico (BE-S7-05)
- [Painel administrativo](docs/painel-administrativo.md): indicadores da edição e listas filtráveis de equipes, propostas e avaliações para o Organizador (BE-S7-04)
- [Auditoria](docs/auditoria.md): trilha única e imutável dos fluxos críticos, consulta administrativa e como registrar em um fluxo novo (BE-S7-10)
- [Banco de dados](docs/banco-de-dados.md): tabelas, enums e migrations
- [Matriz de requisitos](docs/matriz-de-requisitos.md): situação de cada RF, RN, RNF e questão, com rotas, código, migrations, testes e PRs (BE-S7-14)
- [Contratos finais, QA e homologação](docs/qa-contratos-finais.md): revisão do OpenAPI, smoke tests por perfil, erros 4xx e checklists de segurança e acessibilidade (BE-S7-12)
- [Divergências e decisões](docs/divergencias-e-decisoes.md): o que difere do requisito ou aguarda aprovação, e proposta de critérios de aceite (BE-S7-14)
- [Guia de desenvolvimento](docs/desenvolvimento.md): como criar rotas, comandos e CI/CD
- [Documentação da suíte de testes](docs/analise-de-testes.md): inventário dos testes existentes e novos, resultados da execução e recomendações de qualidade

Com a API no ar, a documentação interativa das rotas fica em `http://localhost:8000/docs`.

## Situação atual

Resumo por módulo. A situação de cada requisito está na [matriz de requisitos](docs/matriz-de-requisitos.md), e o que ainda espera aprovação, em [divergências e decisões](docs/divergencias-e-decisoes.md).

| Módulo                                  | Requisitos         | Situação  |
|-----------------------------------------|--------------------|-----------|
| Estrutura do projeto, Docker e CI       | —                  | Concluído |
| Autenticação, perfis e cadastro de usuários | RF01, RF02, RF06 a RF08 | Concluído |
| Perfil, recuperação de senha, confirmação de e-mail e gestão de contas | RF01, RF04, RF05, RF07 a RF09, RN24, BE-S5-07 | Concluído, exceto login social, que depende da Q17 (ver [Autenticação](docs/autenticacao.md)) |
| Conteúdo institucional, regulamento, FAQ, cronograma e treinamento | RF10 a RF14, RF35, RF59, RN05, RNF20, BE-S5-12 | Concluído, exceto o aviso de mudança do treinamento (Q09); a transição de fases está em [Fases do edital](docs/fases-do-edital.md); ver [Conteúdo institucional](docs/conteudo-institucional.md) |
| Organizações (multi-organização), vitrine pública e publicação de termos | — | Concluído |
| Convites, aceite de participação e termos | RF18 a RF20      | Concluído |
| Equipes e membros                       | RF18, RF24         | Concluído |
| Comprovantes, inscrição e homologação   | RF21 a RF23, RF25  | Concluído |
| Cadastro da equipe e dos integrantes em um fluxo | RF01, RF18, RF19, RF22, RF23, RN01 a RN06, BE-S5-02 | Concluído (ver [Cadastro da equipe e dos integrantes](docs/cadastro-equipe-integrantes.md)) |
| Autodeclaração e comprovantes individuais por categoria | RF01, RF18, RF20 a RF23, RN01, RN05, RN25, BE-S5-03 | Concluído, com a regra de comprovantes por tipo provisória até a validação do Squad 1 (ver [Autodeclaração e comprovantes](docs/autodeclaracao-e-comprovantes.md)) |
| Equipes por categoria e composição informada pelo líder | RF01, RF18, RF21 a RF24, RN01 a RN03, RN05, RN25, BE-S5-01 | Concluído, com a elegibilidade de profissionais e mistos provisória até a validação do Squad 1 (ver [Equipes e membros](docs/equipes-e-membros.md#categorias-e-composição-informada-pelo-líder-be-s5-01)) |
| Rascunho e envio da proposta            | RF26 a RF28        | Concluído |
| Reenvio/versionamento da proposta e travas de homologação | RF26 a RF28, RF31, RN07, RN08, BE-S5-09 | Concluído (ver [Propostas](docs/propostas.md) e [Resultado](docs/resultado.md)) |
| Temas e rubrica de avaliação            | RF15 a RF17        | Concluído |
| Catálogo público, Comitê Científico e rubrica por fase | RF15 a RF17, RN09, RN10, BE-S5-08 | Concluído (ver [Temas e rubrica](docs/temas-e-rubrica.md)) |
| Distribuição de propostas aos avaliadores | RF29             | Concluído |
| Avaliação científica pela rubrica       | RF30, BE-S4-10     | Concluído |
| Avaliação técnica dos projetos finais   | RF16, RF48, RF49, RN10 a RN13, RN20, BE-S6-10 | Concluído (ver [Avaliação técnica](docs/avaliacao-tecnica.md#avaliação-técnica-pela-rubrica--be-s6-10)) |
| Homologação do resultado e aprovadas    | RF31, RF32, BE-S4-11 | Concluído |
| Notificação do resultado e somente leitura | RF33, RF34, BE-S4-12 | Concluído (canal plataforma) |
| E-mails transacionais (fila, worker e templates) | RNF28, RF60, BE-S5-05 | Concluído (ver [E-mails](docs/emails.md)) |
| Exportação de inscritos, avaliações e resultados em CSV | RF63, RNF15 a RNF18, BE-S7-08 | Concluído, com avaliações agregadas e o e-mail dos inscritos pendentes de validação; cada exportação entra também na [auditoria](docs/auditoria.md) (ver [Exportação em CSV](docs/exportacao-csv.md)) |
| Central de notificações in-app | RF19, RF22, RF28, RF33, RF38, RF53, RF60, RF61, BE-S5-04 | Concluído (produtores de chat e prazo: BE-S6-06 e BE-S7-06/07) |
| Atribuição de mentores | RF38, RN16, RN24, RN33, BE-S5-11 | Concluído (publicado na central in-app) |
| Feedbacks do mentor e histórico da mentoria | RF40, RF42, RN16, RN17, BE-S6-03 | Concluído, com lista de status e Q24 pendentes (ver [Feedbacks do mentor](docs/feedbacks-mentoria.md)) |
| Chat privado equipe–mentor | RF43, RF38, RF60, RN16, BE-S6-05 | Concluído, com Q30, acesso do gestor, tamanho e ritmo pendentes do grupo (ver [Chat da mentoria](docs/chat-mentoria.md)) |
| Ranking por trilha e composição da nota final | RF50, RF51, RN20, RN26, BE-S6-11 | Concluído, com fórmula e consolidação provisórias até as respostas da Q07 e da Q23 (ver [Nota final](docs/nota-final.md)) |
| Homologação e divulgação do resultado final | RF52, RF53, RN14, RN20, RN22, RN26, BE-S6-12 | Concluído na central in-app; posição divulgada só com autorização do Organizador e e-mail fora do escopo (ver [Resultado final](docs/resultado-final.md)) |
| Premiação por trilha | RF55, RN21, Q15, BE-S7-02 | Concluído para o Organizador, divulgação pela BE-S7-03; regras de Q15 provisórias até a validação do Squad 1 (ver [Premiação](docs/premiacoes.md)) |
| Publicação dos vencedores e resultados finais | RF56, RF10, RF14, RN21, RN22, BE-S7-03 | Concluído; publicação única, sem link de apresentação online e sem aviso às equipes (ver [Publicação dos resultados](docs/publicacao-resultados.md)) |
| Painel do mentor | RF41, RF39, RF42, RN16, BE-S6-04 | Concluído, com visibilidade restrita até a Q24 e sem sessões individuais, ainda não modeladas (ver [Painel do mentor](docs/painel-mentor.md)) |
| Controle de fases do edital: transições, reabertura e prorrogações | RF59, RN07, RN09, RN14, RN15, RNF13, BE-S7-05 | Concluído com regras provisórias até a validação do Squad 1; muda o contrato do `PATCH` da edição (ver [Fases do edital](docs/fases-do-edital.md)) |
| Painel administrativo de indicadores e filtros | RF58, RF59, RNF08, RNF15, RNF25, BE-S7-04 | Concluído, com cada consulta registrada na [auditoria](docs/auditoria.md) (ver [Painel administrativo](docs/painel-administrativo.md)) |
| Auditoria imutável dos fluxos críticos | RNF18, RNF11, RNF12, RF31, RF52, RF59, BE-S7-10 | Concluído, inclusive transições de fase e gestão de contas; a retenção e o conteúdo de antes/depois dependem de validação (ver [Auditoria](docs/auditoria.md)) |

### Notificação do resultado e somente leitura (BE-S4-12)

- Canal na plataforma: `GET /me/notificacoes`, agora a [central de notificações](docs/central-de-notificacoes.md) (BE-S5-04); o item de resultado mantém o formato do RF33. A decisão **Q16** foi encerrada (e-mail e plataforma, com o chat como exceção) e o aviso do resultado também sai por e-mail, pela fila de [E-mails](docs/emails.md) (BE-S5-05).
- Depois da homologação do resultado, equipe com proposta reprovada fica **somente leitura** no servidor (409 nas rotas de escrita, inclusive para DEV). Equipe sem proposta enviada continua editável (regra a confirmar com o grupo).
- **Corrida aceita:** uma escrita que passou na checagem antes do commit da homologação vale.
- Detalhes em [Notificações e somente leitura](docs/notificacoes-e-somente-leitura.md).

## Requisitos

- Docker com o plugin `docker compose`
- `make` (opcional): é só um atalho. Cada comando tem o equivalente em `docker compose` no [Guia de desenvolvimento](docs/desenvolvimento.md#comandos). No Windows o `make` não vem instalado.

## Instalação

```bash
git clone https://github.com/Hackathon-UFPA/hackathon_backend.git
cd hackathon_backend
make env    # cria o .env a partir do .env.example
make up     # sobe db, flyway (migrations), app e pgadmin
```

Sem o `make`, os dois comandos são:

```bash
cp .env.example .env
docker compose up -d --build
```

Para criar o primeiro Organizador (só ele cadastra os demais perfis), veja [Autenticação e permissões](docs/autenticacao.md).

## Uso

Depois do `make up`, estes serviços ficam disponíveis:

| Serviço       | Endereço                        | Acesso                                       |
|---------------|---------------------------------|----------------------------------------------|
| API (Swagger) | http://localhost:8000/docs      | —                                            |
| Health        | http://localhost:8000/health    | —                                            |
| pgAdmin       | http://localhost:`PGADMIN_PORT` | `admin@example.com` / `admin`                |
| Postgres      | `localhost:POSTGRES_PORT`       | `postgres` / `postgres`, banco `POSTGRES_DB` |

- No pgAdmin, registre o servidor com host **`db`** e porta **`5432`** (ele roda dentro da rede do Docker).
- Pelo terminal, `make db-shell` abre o `psql` já conectado.
- **Portas ocupadas?** Mude `POSTGRES_PORT`, `PGADMIN_PORT` e `APP_PORT` no `.env` (ex.: 5434 e 4041) e rode `make up` de novo.

### Comandos principais

| Comando         | O que faz                                          |
|-----------------|----------------------------------------------------|
| `make up`       | Sobe os containers (com build)                     |
| `make down`     | Para os containers                                 |
| `make logs`     | Acompanha os logs da API                           |
| `make migrate`  | Aplica as migrations pendentes                     |
| `make test`     | Roda o pytest no banco de testes                   |
| `make lint`     | Ruff: lint e checagem de formatação                |
| `make format`   | Corrige lint e formata o código                    |
| `make clean`    | Para tudo e **apaga os dados do banco**            |

A lista completa, com o equivalente sem `make`, está no [Guia de desenvolvimento](docs/desenvolvimento.md#comandos).

### Testes

Os testes usam outro banco, o `<POSTGRES_DB>_test` (ex.: `app_db_test`), criado e migrado pelo `docker compose`. O `pytest` troca para ele sozinho, então rodar os testes nunca mexe nos dados de desenvolvimento.

```bash
make test
```

Com as dependências de desenvolvimento instaladas pelo Poetry e o `.env` configurado, rode
`poetry run pytest -m unit` para executar os testes unitários sem subir o PostgreSQL.
No CI, os unitários rodam em paralelo com o lint e os oito grupos de integração.

## Estrutura do projeto

```
.
├── app/
│   ├── main.py            # cria o FastAPI, CORS e inclui os routers
│   ├── __init__.py        # tags do Swagger
│   ├── const/             # variáveis de ambiente (config.py) e enums
│   ├── db/                # engine e get_session
│   ├── models/            # tabelas SQLModel (1 arquivo por tabela)
│   ├── schemas/           # Pydantic: XCreate, XUpdate, XResponse
│   ├── controllers/       # acesso ao banco
│   ├── views/             # routers FastAPI (rotas e Swagger)
│   ├── services/          # regras de negócio e transações
│   ├── validations/       # validações reutilizáveis
│   ├── security/          # senha (Argon2), token JWT e permissões por perfil
│   ├── exceptions/        # HTTPException padronizadas
│   ├── scripts/           # tarefas de apoio (ex.: criar o primeiro Organizador)
│   ├── middlewares/
│   ├── integrations/      # clientes de APIs externas
│   ├── jobs/              # tarefas agendadas
│   └── utils/             # lifespan, openapi e helpers genéricos
├── migrations/            # SQL do Flyway
├── tests/
├── docs/                  # documentação por assunto e diagramas
├── Dockerfile             # targets: dev (compose) e prod (deploy)
├── Dockerfile.flyway      # imagem com as migrations para o deploy
├── docker-compose.yml
├── Makefile
└── pyproject.toml
```

Fluxo de uma requisição:

```
view (rota) → service (regras) → controller (banco) → model (tabela)
     ↑ valida entrada e saída com schemas
```

## CI/CD

- `.github/workflows/ci.yml`: a cada push na `main` ou `dev` e em todo PR, sobe o Postgres, aplica as migrations, roda o Ruff e o pytest.
- `.github/workflows/deploy.yml`: deploy manual (`workflow_dispatch`) em servidor com runner self-hosted. **Nunca coloque senhas direto no workflow.**

## Fluxo de contribuição

1. Crie uma branch a partir da `main`, com o código da tarefa: `feat/be-s4-13-contratos-api`.
2. Faça commits pequenos, com prefixo e mensagem em português: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.
3. Rode `make lint` e `make test` antes de abrir o PR.
4. Abra o Pull Request para a `main`. O CI precisa passar.
5. Migrations já aplicadas nunca são editadas: crie uma nova.

## Equipe

Squad 3 (Backend) do Hackathon UFPA: Danilo Sovano, Esdras Silva, Hiago Silva, Thiago Leonardo e Yasmim Nagat.
