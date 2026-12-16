[← Voltar ao README](../README.md)

# Fases do edital — BE-S7-05

Controle das fases da edição (RF59; RN07, RN09, RN14, RN15; RNF13): consultar a situação de cada
fase, mudar o status em um fluxo fechado, reabrir as inscrições e prorrogar prazos, tudo com
responsável, data e hora (UTC do servidor) e justificativa. As rotas ficam na seção **Fases do
edital** do `/docs`.

> **As regras são provisórias**, até a validação do Squad 1 e do professor. Estão concentradas em
> [`app/const/fases.py`](../app/const/fases.py): ajustar uma regra é mexer ali.

## Rotas

Todas em `/admin/hackathons/{hackathon_id}/fases`. Acesso: Organizador da organização dona da
edição, e DEV (`PERFIS_QUE_GERENCIAM_EDITAL`). Edição de outra organização responde 403.

| Método | Caminho | O que faz |
| --- | --- | --- |
| GET | `` | Status, situação de cada fase e mudanças de status permitidas agora |
| GET | `/historico` | Transições, reaberturas e prorrogações, da mais recente para a mais antiga (`limite`, `deslocamento`) |
| POST | `/transicoes` | Muda o status da edição ou reabre as inscrições |
| POST | `/{fase}/prorrogacoes` | Estende o fim de `INSCRICOES`, `HOMOLOGACAO` ou `PROPOSTAS` |

| Código | Quando |
| --- | --- |
| 401 / 403 / 404 | Sem JWT; perfil sem permissão ou edição de outra organização; edição inexistente |
| 409 | Transição fora do fluxo, fase que não aceita prorrogação agora, edição terminada, resultado já homologado, novo fim além do evento ou da mentoria |
| 422 | Justificativa ausente ou fora de 10 a 1.000 caracteres, data sem fuso, novo prazo que não estende ou está no passado, datas fora de ordem |

## Consulta (RF59)

Cada fase traz `inicio`, `fim`, `situacao` e `prorrogavel`. A `situacao` é calculada pelas datas:
`SEM_PRAZO`, `NAO_INICIADA`, `EM_ANDAMENTO` ou `ENCERRADA`.

| Fase | Início | Fim |
| --- | --- | --- |
| `INSCRICOES` | `inscricoes_inicio` | `inscricoes_fim` |
| `HOMOLOGACAO` (das equipes) | `inscricoes_fim` | `homologacao_fim` |
| `PROPOSTAS` | `propostas_inicio` | `propostas_fim` |

`transicoes` lista as mudanças de status aceitas agora, com `tipo` (`TRANSICAO` ou `REABERTURA`) e
se exigem justificativa e novo prazo. `resultado_cientifico_homologado` indica o travamento
descrito abaixo.

## Mudança de status

Um passo por vez:

```
RASCUNHO → INSCRICOES → INSCRICOES_ENCERRADAS → ATIVO → EM_AVALIACAO → FINALIZADO
```

- `CANCELADO` vale de qualquer estado que ainda não terminou.
- `FINALIZADO` e `CANCELADO` são finais: não se reabrem.
- Pular etapa, voltar e repetir o status atual respondem 409, com os destinos permitidos.
- A justificativa é opcional nas transições comuns e fica no histórico.

### Reabertura das inscrições

O único retrocesso: `INSCRICOES_ENCERRADAS → INSCRICOES`. Exige `justificativa` e
`novo_fim_inscricoes` (no futuro, com fuso). Só vale **antes** da homologação do resultado
científico. O novo fim respeita as regras de datas (não passa de `homologacao_fim`, que é
prorrogada antes, e não passa do fim do evento).

## Prorrogação

`POST /{fase}/prorrogacoes` com `novo_fim` (com fuso) e `justificativa` (obrigatória).

- **Só estende:** o novo fim é depois do atual e no futuro. A fase precisa ter um prazo de fim.
- **Status que aceitam:** `INSCRICOES` só com a edição em `INSCRICOES`; `HOMOLOGACAO` em
  `INSCRICOES` ou `INSCRICOES_ENCERRADAS`; `PROPOSTAS` em `INSCRICOES`, `INSCRICOES_ENCERRADAS` ou
  `ATIVO`.
- **Coerência:** não passa do fim do evento (`data_fim`); o fim das propostas não passa de um marco
  de mentoria já cadastrado (a mentoria começa depois das propostas); as demais regras de ordem das
  datas continuam valendo (422).
- **Bloqueios:** edição `FINALIZADO` ou `CANCELADO`, e depois da homologação do resultado científico.

## O que mudou no `PATCH /admin/hackathons/{id}`

> **Mudança de contrato para o front.**

- `status` **não muda mais** por aqui: uma mudança responde 409 e aponta `/fases/transicoes`.
  Reenviar o status atual não é mudança e passa. Edição sem status (dados antigos) ainda pode
  receber um status inicial pelo `PATCH`.
- O **fim de uma fase que já começou** (`inscricoes_fim`, `homologacao_fim`, `propostas_fim`) não
  muda mais por aqui: 409, apontando a prorrogação. Antes de a fase começar, o `PATCH` continua
  ajustando o prazo, e reenviar o valor gravado não é mudança.
- **Depois da homologação do resultado científico** e nas edições **finalizadas ou canceladas**, nenhuma
  data do edital (`inscricoes_*`, `homologacao_fim`, `propostas_*`) muda por aqui: 409.
- Os demais campos (nome, local, limites, categorias...) seguem editáveis em qualquer fase.
- O cadastro (`POST /admin/hackathons`) não mudou: a edição pode nascer em qualquer status.

## Envio de proposta

Além da janela de datas, o envio exige a edição em `INSCRICOES`, `INSCRICOES_ENCERRADAS` ou
`ATIVO`. Em `RASCUNHO`, `EM_AVALIACAO`, `FINALIZADO` e `CANCELADO` o envio é recusado. Os demais
bloqueios por fase que já existiam (distribuição de avaliadores, atribuição de mentor, seleção de
finalistas) não mudaram.

## Histórico e auditoria

Tabela `mudancas_de_fase` (`V202612151100__mudancas_de_fase.sql`): `tipo`, `status_anterior`,
`status_novo`, `fase`, `fim_anterior`, `fim_novo`, `justificativa`, quem fez e `criada_em` (UTC do
servidor). O banco recusa alterar e apagar linhas e confere a coerência de cada tipo (por exemplo,
prorrogação só com justificativa e fim maior que o anterior). Cada mudança grava, na mesma
transação, o registro e o evento da [auditoria](auditoria.md) no fluxo `FASE`
(`STATUS_DA_EDICAO_ALTERADO`, `INSCRICOES_REABERTAS` ou `FASE_PRORROGADA`). A justificativa fica só
no histórico, porque a trilha não guarda texto livre. Se qualquer parte falhar, nada é gravado.

A linha da edição é travada durante a mudança, então duas mudanças simultâneas se enfileiram: a
segunda confere o estado já alterado.

Efeito colateral: uma edição que já teve mudança de fase **não pode mais ser excluída** (a chave
estrangeira protege o histórico). O caminho para encerrá-la é `CANCELADO`.

## Decisões provisórias e pendências

- **Regras de transição** acima, a validar com o Squad 1, inclusive quem pode reabrir e se a
  reabertura vale até a homologação das equipes ou do resultado científico.
- **Fase 4 e treinamento:** a BE-S7-13 adiou a Fase 4 (RF57) e manteve o RF36 removido, então não há fases novas ([Decisões de escopo](decisoes-de-escopo.md)).
- **Pré-condições de avanço** (por exemplo, só ir a `EM_AVALIACAO` com o prazo de propostas
  vencido, ou a `FINALIZADO` com o resultado final homologado) não foram criadas, porque nenhuma
  regra as definiu.
- **Outros bloqueios por fase** além do envio de proposta (equipes, convites, comprovantes) seguem
  como estão; um helper por fase pode ser ligado a eles quando as regras forem validadas.
- **Prazo de início** (`*_inicio`) segue ajustável pelo `PATCH`; a regra cobre o fim das fases.

## Testes

[`tests/test_fases_edital.py`](../tests/test_fases_edital.py) cobre a consulta, todas as
transições permitidas e proibidas, a reabertura, as prorrogações e seus limites, os bloqueios do
`PATCH`, o envio de proposta por status, a atomicidade (falha na auditoria desfaz tudo), a
concorrência, a imutabilidade e as restrições do histórico no banco, e a autorização.

```sh
docker compose run --rm flyway_test
docker compose run --rm --no-deps app python -m pytest tests/test_fases_edital.py
```

---

[← Voltar ao README](../README.md)
