[← Voltar ao README](../README.md)

# Designação dos projetos finais ao Comitê Técnico — BE-S6-09

RF47, RF48, RN11, RN13 e Q07 (2 a 3 avaliadores por projeto). Todas as rotas exigem token e conta ativa. Segue o padrão da distribuição das propostas ([avaliacao.md](avaliacao.md)), mas em tabelas próprias: **não se mistura com a avaliação científica**.

| Rota | Quem acessa | O que faz |
|------|-------------|-----------|
| `PATCH /admin/hackathons/{id}/avaliacao-tecnica/configuracao` | Organizador (e DEV) | Define `avaliadores_por_projeto_final` (2, 3 ou `null`) antes de iniciar a avaliação |
| `POST /admin/hackathons/{id}/avaliacao-tecnica/distribuir` | Organizador (e DEV) | Distribui os projetos finais entre o Comitê Técnico |
| `PUT /admin/projetos-finais/{submissao_id}/avaliadores` | Organizador (e DEV) | Redistribui um projeto: troca os avaliadores pela lista `avaliador_ids` |
| `POST /admin/projetos-finais/{submissao_id}/designacoes/{designacao_id}/substituir` | Organizador (e DEV) | Substitui uma designação vigente inelegível sem avaliação definitiva |
| `GET /admin/hackathons/{id}/avaliacao-tecnica/designacoes` | Organizador (e DEV) | Cada projeto final com os avaliadores vigentes |
| `POST /admin/hackathons/{id}/avaliacao-tecnica/conflitos` | Organizador (e DEV) | Registra conflito de interesse avaliador × equipe (`motivo` obrigatório) |
| `GET /admin/hackathons/{id}/avaliacao-tecnica/conflitos` | Organizador (e DEV) | Conflitos declarados no hackathon |
| `GET /comite-tecnico/projetos-finais` | Avaliador elegível, sem conflito e com designação vigente | Projetos designados e artefatos validados, quando disponíveis |
| `GET /comite-tecnico/projetos-finais/{submissao_id}` | Mesmas permissões da listagem | Um projeto designado, ou 404 se indisponível |
| `GET /comite-tecnico/projetos-finais/{submissao_id}/relatorio` | Mesmas permissões da listagem, com submissão final válida | PDF do relatório final como anexo |

**Designação antecipada.** Cada proposta **aprovada** na homologação do resultado científico
(`resultados_proposta.aprovada = true`, RF31) pode receber avaliadores. Antes da homologação,
distribuir e listar as designações administrativas respondem 409. A designação usa o
`submissao_id` da proposta científica e pode ser feita antes da submissão final da mentoria.
As designações já registradas continuam vinculadas ao mesmo identificador.

**Liberação para avaliação.** As respostas existentes acrescentam `pronto_para_avaliacao`.
Nas rotas do Comitê Técnico, `submissao_final` contém `repositorio` e `relatorio` quando há
uma submissão validada. Sem envio válido, `pronto_para_avaliacao` fica `false`,
`submissao_final` fica `null` e o download retorna 404. Os campos existentes, como
`documento_url` da proposta científica, mantêm seu significado. A consulta dos artefatos e
o download conferem a designação vigente, a elegibilidade atual e os impedimentos RN13.
Consulte [Submissão final](submissao-final.md).

**Quantidade.** `hackathon.avaliadores_por_projeto_final` aceita 2, 3 ou `null`. Configure e
complete a distribuição antes de começar a avaliação. Depois do primeiro rascunho ou envio
definitivo da edição, a configuração fica travada.

**Quem é elegível.** `papel = COMITE_TECNICO`, `ativo = true`, `situacao_conta = ATIVA` e mesma organização do hackathon. Comitê Científico não entra.

**Conflito de interesse (RN13).** Não pode ser designado ao projeto de uma equipe:
- quem é integrante dela (`membros_equipe`);
- quem é ou foi mentor dela (`atribuicoes_mentor`, inclusive atribuições encerradas);
- quem tem conflito declarado pelo Organizador (`conflitos_projeto_final`).

Antes de o projeto ter avaliação iniciada, redistribua para registrar um conflito de um
avaliador com designação vigente. Depois que a avaliação começa, o Organizador pode registrar
o conflito superveniente e solicitar a substituição excepcional. Conflito repetido responde 409.

**Distribuição.** Completa cada projeto até N avaliadores, priorizando quem tem menos
designações elegíveis no hackathon (desempate pelo id). A distribuição revalida as designações
vigentes e recompõe as vagas de avaliadores inelegíveis. Se faltarem avaliadores para qualquer
projeto, a operação inteira retorna 409 e a transação é revertida. A linha do hackathon fica
travada (`SELECT ... FOR UPDATE`) durante a operação.

**Redistribuição e auditoria.** O `PUT` recebe exatamente N ids distintos (422 caso contrário), todos elegíveis (409) e sem conflito com a equipe (409, com os ids no `detail`). Quem continua mantém a designação original. **Nada é apagado:** quem sai fica em `designacoes_projeto_final` com `removida_em` e `removida_por`. O índice parcial `uq_designacoes_projeto_final_vigente` impede duas designações vigentes iguais.

**Bloqueios.** Hackathon `FINALIZADO` ou `CANCELADO` bloqueia a configuração específica,
a distribuição, a redistribuição, a substituição excepcional e o registro de conflito (409).

**Avaliação iniciada (BE-S6-10).** Um projeto com qualquer avaliação técnica registrada,
inclusive rascunho, fica de fora da distribuição e não pode ser redistribuído (409). A consulta
roda sob a mesma trava do hackathon usada para criar a avaliação.

## Correções complementares da BE-S6-09 (PR #32)

As correções foram identificadas durante a revisão do PR #32 e incorporadas à implementação
da BE-S6-07 para consolidar a integração entre a submissão final e a avaliação técnica. Os
ajustes revalidam a elegibilidade dos avaliadores, reforçam a integridade referencial das
designações e dos conflitos de interesse e uniformizam o bloqueio de alterações em edições
encerradas. A implementação original da BE-S6-09 foi preservada, assim como o histórico de
designações e a separação entre avaliação científica e técnica.

### FIX 01 — Revalidar avaliadores técnicos

Antes, a distribuição contava todas as designações vigentes e a consulta individual
dependia apenas da designação. Agora, a distribuição e a consulta conferem perfil, situação e
estado da conta, organização e impedimentos RN13. Uma recomposição bem-sucedida registra data
e responsável de cada remoção. Se faltarem substitutos, as designações históricas e vigentes
permanecem como estavam. A correção afeta
[`services/designacao_projeto_final.py`](../app/services/designacao_projeto_final.py),
[`controllers/designacao_projeto_final.py`](../app/controllers/designacao_projeto_final.py)
e [`exceptions/projeto_final.py`](../app/exceptions/projeto_final.py).

### FIX 02 — Garantir a integridade das referências

Antes, cada chave estrangeira validava apenas a existência da referência. Agora, uma chave
composta obriga a designação a referenciar a combinação correta de proposta, equipe e edição.
Outra chave composta obriga a equipe do conflito a pertencer à edição informada. A migration
confere inclusive as designações removidas e falha com o identificador do primeiro registro
inconsistente. Os índices únicos e o histórico são preservados. A correção afeta
[`V202611251200`](../migrations/V202611251200__integridade_designacoes_projeto_final.sql),
[`models/designacao_projeto_final.py`](../app/models/designacao_projeto_final.py) e
[`models/submissao.py`](../app/models/submissao.py).

### FIX 03 — Bloquear alterações de configuração em edições encerradas

Antes, apenas o endpoint específico bloqueava alterações em edições encerradas. Agora, o
PATCH genérico retorna 409 se `avaliadores_por_projeto_final` muda e o estado atual ou o
estado solicitado é `FINALIZADO` ou `CANCELADO`. O bloqueio inclui limpar uma configuração
com `null` ou preencher uma configuração nula. Enviar o valor já persistido, inclusive
`null`, permite que o frontend continue enviando os demais campos na mesma requisição.
A correção afeta [`services/hackathon.py`](../app/services/hackathon.py),
[`views/hackathons.py`](../app/views/hackathons.py) e
[`services/designacao_projeto_final.py`](../app/services/designacao_projeto_final.py).

## Avaliação técnica pela rubrica — BE-S6-10

RF16, RF48, RF49, RN10 a RN13 e RN20. Tabelas próprias (`avaliacoes_tecnicas` e
`notas_criterio_avaliacao_tecnica`): **não se mistura com a avaliação científica**.

| Rota | Quem acessa | O que faz |
|------|-------------|-----------|
| `GET /comite-tecnico/projetos-finais/{submissao_id}/avaliacao` | Avaliador designado | Sua própria avaliação, inclusive rascunho; 404 se ainda não existe |
| `PUT /comite-tecnico/projetos-finais/{submissao_id}/avaliacao/rascunho` | Avaliador designado | Cria ou substitui por inteiro seu rascunho |
| `POST /comite-tecnico/projetos-finais/{submissao_id}/avaliacao/enviar` | Avaliador designado | Valida e envia a avaliação definitiva e imutável |

**Quem avalia.** As mesmas regras da consulta do projeto: designação vigente, Comitê Técnico com
conta ativa da organização do hackathon e sem impedimento RN13 (integrante, mentor atual ou
antigo, conflito declarado). Sem isso, 404 com a mesma mensagem de projeto inexistente, para não
revelar projetos alheios. Outros perfis recebem 403. A designação é conferida de novo depois da
trava, então uma redistribuição concorrente tira o acesso antes de gravar.

**Pré-condições (409).** O projeto precisa de submissão final válida (BE-S6-07), a edição
precisa ter a rubrica `PROJETO_FINAL` publicada e a quantidade de avaliadores configurada.
Salvar ou enviar exige uma edição em andamento.

Exemplo de corpo para salvar rascunho ou enviar:

```json
{
  "notas": [
    {"criterio_id": "00000000-0000-0000-0000-000000000001", "nota": "7.35"},
    {"criterio_id": "00000000-0000-0000-0000-000000000002", "nota": "4"}
  ],
  "parecer": "Arquitetura consistente, testes automatizados e deploy documentado.",
  "classificacao": "PRODUTOS_STARTUPS"
}
```

- **Rascunho.** `PUT .../rascunho` substitui todo o conteúdo: aceita `{}`, notas incompletas e
  parecer ou classificação nulos. Mesmo no rascunho, cada nota precisa estar na escala do seu
  critério e pertencer à rubrica `PROJETO_FINAL`; critério repetido ou de outra rubrica responde
  422.
- **Envio.** `POST .../enviar` sem corpo envia o rascunho salvo (404 se não houver); com corpo,
  valida e envia aquele conteúdo. Exige nota em todos os critérios, parecer com texto e **uma**
  classificação: `IDEIAS_INOVADORAS`, `PRODUTOS_STARTUPS` ou `NAO_APROVADO` (422 se faltar).
  O backend não aceita `nota_final`, `status` nem `avaliador_id` no corpo.
- **Nota ponderada.** Calculada no servidor no envio, com a mesma fórmula da avaliação
  científica (normalização 0 a 10, pesos percentuais, `ROUND_HALF_UP` em duas casas; ver
  [avaliacao.md](avaliacao.md#nota-ponderada)). Fica nula no rascunho.
- **Imutabilidade.** Enviada, qualquer nova gravação responde 409. No banco, triggers impedem
  alterar ou apagar a avaliação enviada e incluir, alterar ou remover suas notas.
- **Sigilo.** Não existe rota para ler a avaliação de outro avaliador. As avaliações enviadas
  alimentam o ranking da BE-S6-11. A [BE-S6-12](resultado-final.md) divulga os pareceres
  só à própria equipe, sem identificar o avaliador.
- **Pesos da nota final.** A primeira avaliação técnica salva, mesmo rascunho, trava os pesos da
  nota final (BE-S6-11).
- **Concorrência.** Salvar e enviar travam a linha do hackathon (a mesma trava da distribuição e
  da redistribuição). Dois envios simultâneos resultam em um sucesso e um 409.

## Correções complementares da revisão do PR #42

- **Lint.** Os scripts de demonstração foram formatados para respeitar o limite de 100
  caracteres. O laço do FAQ passou a iterar diretamente sobre as perguntas e respostas.
- **Quantidade de avaliadores.** O endpoint específico e o PATCH da edição usam a mesma
  validação sob a trava da edição. Qualquer avaliação técnica, inclusive rascunho, faz uma
  mudança de quantidade retornar 409. O bloqueio inclui transições de e para `null`.
  Repetir o valor persistido permite editar os demais campos no PATCH da edição.
- **Substituição excepcional.** A listagem administrativa expõe o `designacao_id`. Envie
  `substituto_id` e `motivo` à rota de substituição. Ela confere a perda de elegibilidade por
  conta, organização, papel ou RN13 e revalida o substituto, inclusive quanto a conflito e
  duplicidade. Na mesma transação, a rota registra autor, motivo e data na designação removida,
  cria uma nova designação vinculada à anterior e volta a exigir a liberação da nota final.
  A avaliação da designação removida permanece no histórico.
- **Integridade no PostgreSQL.** A migration complementar
  [V202612021100](../migrations/V202612021100__integridade_avaliacoes_tecnicas.sql) mantém
  o checksum da anterior porque a aplicação em ambiente compartilhado não pôde ser confirmada.
  A migração associa cada avaliação à designação vigente na última gravação e exige
  regularização se o vínculo for ambíguo, estiver ausente, ou se houver dados incompatíveis.
  O banco exige data, parecer com texto, classificação e nota final de 0 a 10 para o envio.
  Confere também a fase, a edição e a publicação da rubrica, a origem, a escala e a
  unicidade de cada critério e a presença de todas as notas no envio. Uma avaliação
  enviada bloqueia exclusões ordinárias, inclusive tentativas de apagar seus dados
  em cascata. A limpeza das fixtures roda no banco de testes, em transação isolada.
- **Demonstração.** Os scripts não fazem parte da imagem de produção nem são chamados pelo
  deploy. Execute os scripts Python manualmente no Compose local com
  `CARGA_DEMO_LOCAL=1` e `EMAIL_PROVIDER=console`. Rode primeiro `popular_banco.py`, depois
  `popular_resultado_maratona.py`. Como alternativa, o arquivo
  [dados_exemplo.sql](../scripts/dados_exemplo.sql) carrega os dados num banco descartável
  com sufixo `_demo`. As contas privilegiadas de demonstração usam credenciais fictícias.
- **Ranking.** A avaliação é identificada pela designação. Uma nova atribuição ao mesmo
  usuário exige uma avaliação nova. A classificação provisória e a liberação da nota
  final dependem de avaliações válidas de todas as vagas vigentes.

## Decisões de negócio pendentes

- A substituição de avaliador inelegível com avaliação definitiva retorna 409. A edição
  precisa de regularização administrativa com regra aprovada para tratar esse histórico.
  Depois da homologação definitiva do resultado final ([BE-S6-12](resultado-final.md)), a
  substituição, a distribuição, a redistribuição, o registro de conflito e a avaliação
  respondem 409, conferidos sob a mesma trava da edição.
- **Q07.** A regra definitiva de classificação do projeto ainda depende do Squad 1. O
  ranking usa provisoriamente a maioria absoluta e mantém pendente a divergência sem
  maioria. Consulte [Nota final](nota-final.md#integração-com-a-be-s6-10).
- **Q23.** Os pesos e a composição da nota final ainda dependem de confirmação.
- O Squad 1 também precisa confirmar a escala de 0 a 10, o arredondamento e os critérios
  mínimos da rubrica `PROJETO_FINAL` (RN10).

## Integração com a BE-S6-08

A BE-S6-08 expõe a identidade imutável da versão da submissão final que reúne
repositório e relatório. A avaliação guarda essa identidade junto da designação sob a trava
da edição. Consultas e downloads usam os artefatos dessa versão. A migration vincula as
avaliações preexistentes à versão 1.

## Versionamento da submissão final (BE-S6-08)

A avaliação técnica, inclusive rascunho, só começa depois do prazo oficial do marco FINAL.
No instante exato do prazo ainda são aceitos envios e reenvios. Essa separação preserva RF46
e RN08 e impede que um avaliador comece antes de a equipe terminar os artefatos.

A primeira avaliação fixa a versão imutável sob a mesma trava exclusiva do hackathon usada
na distribuição e substituição de avaliadores. A resposta inclui `versao_id`; todos os
avaliadores, inclusive substitutos excepcionais, avaliam a mesma versão. O PostgreSQL impõe
o vínculo composto entre projeto e versão fixada. Avaliações legadas ficam vinculadas à
versão 1. Consultas e downloads do Comitê usam a versão fixada; o ranking filtra notas por
essa versão. A identidade da designação e a imutabilidade das avaliações enviadas continuam
vigentes.

Após iniciada qualquer avaliação técnica da edição, o prazo final não pode ser alterado.
Reenvios de projetos com avaliação iniciada são bloqueados. O avaliador designado, elegível
e sem conflito também pode solicitar revalidação em
`POST /equipes/{equipe_id}/mentoria/submissao-final/versoes/{versao_id}/revalidar-repositorio`.
A verificação tem intervalo mínimo de 60 segundos por equipe e não é monitoramento contínuo.
