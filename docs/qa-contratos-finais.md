[← Voltar ao README](../README.md)

# Contratos finais, QA e homologação com o frontend — BE-S7-12

O que o backend entrega para a homologação integrada: o contrato OpenAPI revisado e travado por teste, os smoke tests por perfil e por fase, os erros 4xx pactuados e os checklists de segurança e acessibilidade. As telas e a conferência de interface são do frontend; aqui ficam os contratos e os testes de integração.

Posição de 16/12/2026. As regras provisórias de cada módulo seguem em [Divergências e decisões](divergencias-e-decisoes.md), e as decisões de escopo da BE-S7-13 em [Decisões de escopo](decisoes-de-escopo.md).

## Contrato OpenAPI

O contrato está em `/openapi.json` e o Swagger em `/docs` (RNF21). A revisão desta entrega cobriu as 246 rotas e corrigiu o que faltava:

| Regra | Situação | Como é garantida |
| --- | --- | --- |
| Toda rota tem resumo e descrição | cumprida (16 rotas não tinham descrição) | `tests/test_contrato_openapi.py` |
| Toda rota tem uma tag, e toda tag usada está declarada com descrição | cumprida (6 tags não tinham descrição) | idem |
| Rota protegida documenta o 401 | cumprida, exceto 2 rotas de token opcional (`GET /hackathons/{id}` e `GET /hackathons/{id}/termos/vigentes`) | idem |
| Rota com corpo ou parâmetros documenta o 422 | cumprida | idem |
| Identificadores de operação únicos | cumprida | idem |
| Corpos com exemplo | 39 corpos que não tinham exemplo passaram a ter, em `app/openapi_exemplos.py` | cada exemplo é validado pelo schema do corpo no mesmo teste |

Os exemplos novos ficam em um módulo próprio e são aplicados na geração do OpenAPI. Um exemplo escrito no schema (`Field(examples=...)`) tem prioridade. Os corpos de upload de relatório (`multipart`) e os que não têm campos não têm exemplo.

## Erros 4xx pactuados

Mesmo contrato de [Contratos da API](api-contratos.md#formato-dos-erros): `{"detail": "mensagem"}` e, no 422 de validação, `detail` como lista com `loc`, `msg` e `type`.

| Código | O frontend deve | Observação |
| --- | --- | --- |
| 401 | Levar a pessoa ao login e descartar o token | Também ocorre após trocar a senha, fazer logout ou desativar a conta |
| 403 | Mostrar que o perfil, a conta pendente ou a organização não permite a ação | Mentor sem perfil concluído recebe 403 com "Mentor pendente" (RN33) |
| 404 | Tratar como inexistente | Também é devolvido para o que a pessoa não pode ver |
| 409 | Mostrar a mensagem do `detail` | É a regra de negócio: prazo, fase, estado ou duplicidade. O texto é o que explica |
| 422 | Marcar o campo indicado em `loc` | Mensagens em português |
| 429 | Esperar `Retry-After` segundos | Login bloqueado após falhas (5 tentativas, 15 minutos por padrão) |

Mudança de contrato que o frontend precisa conhecer (BE-S7-05): o `PATCH /admin/hackathons/{id}` não aceita mais mudar `status`; a mudança de fase usa `POST /admin/hackathons/{id}/fases/transicoes`.

## Smoke tests

`tests/test_smoke_perfis.py` percorre a API como cada um dos seis perfis, sem montar o cenário completo:

- **Conta:** cada perfil ativo consulta `/auth/me`, `/me`, `/me/notificacoes`, `/me/dados-pessoais` e `/me/solicitacoes-dados`; sem token é 401. Mentor sem perfil concluído é barrado com a mensagem da RN33.
- **Autorização por perfil:** painel, fases, histórico, exportações e auditoria respondem 200 só ao Organizador (e ao DEV) e 403 aos demais; sem token é 401; Organizador de outra organização recebe 403.
- **Varredura:** nenhuma das consultas sem parâmetros de caminho falha com erro 5xx, para nenhum dos seis perfis.
- **Fase da edição:** para cada um dos sete status, o Organizador lê a situação das fases e o painel.

## Casos completos por fase

O percurso de cada fase tem teste próprio. Esta tabela é o mapa para o roteiro de homologação.

| Fase | Fluxo coberto | Testes |
| --- | --- | --- |
| Cadastro e conta | cadastro, login, perfil, recuperação de senha | `test_auth*.py`, `test_perfil*.py`, `test_permissoes.py` |
| Inscrição e homologação | equipe, convites, termos, comprovantes, composição por categoria | `test_equipes.py`, `test_convites.py`, `test_cadastro_equipe_integrantes.py`, `test_comprovantes*.py` |
| Proposta e avaliação científica | rascunho, envio, reenvio, distribuição, avaliação, resultado | `test_envio_proposta.py`, `test_avaliacao*.py`, `test_resultado*.py` |
| Mentoria e entrega final | atribuição, marcos, entregas, feedbacks, chat, versões da submissão | `test_atribuicoes_mentor.py`, `test_chat_mentoria.py`, `test_versoes_*.py` |
| Avaliação técnica e nota final | designação, avaliação técnica, pesos, ranking, homologação final | `test_avaliacao_tecnica.py`, `test_nota_final.py`, `test_resultado_final*.py` |
| Finalistas e premiação | seleção, premiação por trilha, publicação dos vencedores | `test_finalistas.py`, `test_premiacao.py`, `test_publicacao_resultados.py` |
| Administração | fases do edital, painel, exportação CSV, comunicados, lembretes, auditoria | `test_fases_edital.py`, `test_painel_admin.py`, `test_exportacao_csv.py`, `test_comunicados.py`, `test_lembretes_prazo.py`, `test_auditoria.py` |

Ainda não existe **um único roteiro de ponta a ponta** que percorra uma edição inteira com as três categorias de equipe, e ele continua como item aberto na [matriz](matriz-de-requisitos.md#testes).

## Checklist de segurança

Cada item tem a evidência no repositório. Os que dependem do deploy estão marcados.

- [x] Senhas com Argon2, bloqueio de login após falhas e `429` com `Retry-After` ([autenticacao](autenticacao.md)).
- [x] Token JWT com expiração e invalidado ao trocar a senha ou sair (`versao_sessao`).
- [x] Autorização no servidor por perfil e por organização ([permissões](../tests/test_permissoes.py), [organizações](../tests/test_organizacoes.py)); esta entrega acrescenta a varredura por perfil.
- [x] Avaliador anônimo, documentos só para o dono e quem confere, notas fora de listas públicas (RNF16).
- [x] Trilha de auditoria imutável dos fluxos críticos ([auditoria](auditoria.md)).
- [x] Dados pessoais com consulta e solicitações do titular ([lgpd-seguranca](lgpd-seguranca.md)); retenção e exclusão seguem pendentes.
- [x] Links externos só `https`, com extensão conferida (RNF20).
- [x] Respostas de autenticação e dados pessoais com `Cache-Control: no-store`.
- [ ] **Deploy:** `JWT_SECRET` forte (mínimo de 32 caracteres) e `CORS_ORIGINS` restrito aos domínios do frontend; o padrão do código é `*`.
- [ ] **Deploy:** HTTPS na frente da API e cabeçalhos de segurança do proxy.
- [ ] **Deploy:** backup diário do banco (RNF24, sem evidência no repositório).
- [ ] Teste de carga das metas de RNF08 e RNF09, que dependem da Q19.

## Checklist de acessibilidade

A conformidade WCAG 2.1 AA (RNF06) é medida na interface, então a maior parte é do frontend. O backend contribui com a parte do contrato.

**Backend (conferido):**

- [x] Mensagens de erro em português, com o motivo (RNF05, RNF07).
- [x] Erro de validação aponta o campo (`loc`), para o frontend associar a mensagem ao campo certo.
- [x] Enums estáveis e em maiúsculas; o texto exibido é do frontend.
- [x] Datas em UTC e ISO 8601; a exibição em horário local é do frontend (RNF13).

**Frontend (para o squad conferir e marcar):**

- [ ] Todo campo com rótulo associado e erro anunciado por leitor de tela.
- [ ] Navegação completa por teclado e foco visível.
- [ ] Contraste de texto e de componentes de pelo menos AA.
- [ ] Mensagens de 409 e 429 exibidas de forma perceptível, sem depender só de cor.
- [ ] Download dos CSV e dos relatórios PDF acessível (nome do arquivo em `Content-Disposition`).
- [ ] Layout responsivo (RNF02) e teste nos navegadores de RNF01.

## Pendências

- Roteiro de ponta a ponta com as três categorias de equipe.
- Homologação com o frontend: conferir os contratos acima nas telas e marcar os itens do checklist de acessibilidade.
- Validar com o Squad 1 e o professor as regras provisórias de [Divergências e decisões](divergencias-e-decisoes.md).
