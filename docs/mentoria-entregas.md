# Calendário e entregas parciais da mentoria

O Comitê Científico configura os prazos comuns às equipes de uma edição (RF65, RN17 e RN29).
O líder técnico registra as entregas parciais dentro desses prazos (RF39). A elegibilidade
reaproveita a inscrição homologada e o resultado da proposta usado na
[atribuição de mentores](atribuicao-mentores.md) (RF38). Os envios são a parte de entregas do
histórico previsto pelo RF42. Os feedbacks do mentor (RF40) e a linha do tempo que junta
entregas e feedbacks estão em [Feedbacks do mentor](feedbacks-mentoria.md). O RF44 vincula a [submissão final](submissao-final.md) ao último marco.
[Documento de Requisitos da Sprint 4](https://drive.google.com/file/d/1-9XQhZlE_ZbIGoY6Sw8Qb_a2PEcQ3d-Z/view)

## Modelagem

| Tabela | Campos e restrições |
| --- | --- |
| `marcos_mentoria` | UUID, edição, título, descrição, prazo, ordem, tipo `PARCIAL` ou `FINAL` e datas de criação e atualização. O índice do calendário segue edição, prazo, ordem e UUID. Um índice único parcial admite até um marco `FINAL` por edição. |
| `entregas_mentoria` | UUID, marco, equipe, edição, usuário autor, data de envio, prazo vigente no envio, descrição e array de referências HTTPS. As chaves estrangeiras compostas garantem que equipe e marco sejam da própria edição. O par marco–equipe é único. O banco exige envio até o prazo registrado e protege o histórico contra exclusão do marco. |

As datas novas usam `timestamptz` e a API as devolve em UTC. As tabelas são criadas pela
[migration V202611251000](../migrations/V202611251000__marcos_e_entregas_mentoria.sql).

## Contratos no Swagger

As rotas ficam na seção **Entregas da mentoria** do `/docs` e exigem JWT de conta ativa.

| Método | Caminho | Sucesso | Quem pode acessar |
| --- | --- | --- | --- |
| POST | `/admin/hackathons/{hackathon_id}/mentoria/marcos` | 201 | Comitê Científico e Organizador da organização proprietária, DEV |
| GET | `/admin/hackathons/{hackathon_id}/mentoria/marcos` | 200 | Mesmos gestores |
| GET | `/admin/hackathons/{hackathon_id}/mentoria/marcos/{marco_id}` | 200 | Mesmos gestores |
| PATCH | `/admin/hackathons/{hackathon_id}/mentoria/marcos/{marco_id}` | 200 | Mesmos gestores |
| DELETE | `/admin/hackathons/{hackathon_id}/mentoria/marcos/{marco_id}` | 204 | Mesmos gestores |
| GET | `/hackathons/{hackathon_id}/mentoria/marcos` | 200 | Integrantes de equipes homologadas com proposta aprovada, mentores com atribuição vigente na edição e gestores autorizados |
| POST | `/equipes/{equipe_id}/mentoria/entregas` | 201 | Líder técnico da equipe e DEV |
| GET | `/equipes/{equipe_id}/mentoria/entregas` | 200 | Integrantes da equipe, mentor vigente da equipe e gestores autorizados |
| GET | `/equipes/{equipe_id}/mentoria/entregas/{entrega_id}` | 200 | Mesmas permissões da listagem |

As listagens aceitam `limite` de 1 a 100 (padrão 50) e `deslocamento` a partir de 0 (padrão 0).
Os erros seguem o campo `detail` da API. `401` indica autenticação inválida ou conta
desativada, `403` indica conta pendente ou autorização insuficiente, `404` indica recurso
ausente no caminho ou edição privada, `409` indica edição encerrada, conflito de calendário,
elegibilidade, prazo, tipo ou registro duplicado e `422` indica dados inválidos.

## Cadastro e consulta de marcos

Em edições `FINALIZADO` ou `CANCELADO`, as operações de criação, edição e exclusão retornam `409`.
Marcos e entregas anteriores continuam disponíveis aos usuários autorizados.

1. O gestor envia título, descrição, prazo e, opcionalmente, ordem e tipo.
2. O prazo deve estar entre o início e o fim da edição, quando definidos. Também deve ser
   igual ou posterior ao encerramento das propostas e à conclusão do treinamento, se essas
   datas já estiverem registradas. Datas com fuso são convertidas para UTC e datas sem
   fuso são interpretadas como UTC.
3. O calendário ordena pelo prazo, depois pela ordem configurada e, em caso de empate,
   pelo UUID. Se houver um marco `FINAL`, a combinação prazo e ordem dele precisa vir após
   todos os parciais. No mesmo prazo, o final precisa de uma ordem maior.
4. O gestor pode alterar título, descrição e ordem via PATCH. A ordem continua sujeita à
   posição do marco `FINAL`. Marcos sem entregas aceitam antecipação e prorrogação de prazo,
   dentro do calendário. Depois do primeiro envio, o prazo pode ser prorrogado. Antecipar o
   prazo vigente, mudar o tipo ou excluir um marco com entregas retorna `409`.
5. Prorrogações preservam `enviado_em` e `data_limite_no_envio` de cada entrega anterior.
   Novos envios usam o prazo em vigor no momento do registro.

Exemplo de criação de um marco parcial

```json
{
  "titulo": "Protótipo navegável",
  "descricao": "Descreva o fluxo principal e o que já funciona.",
  "data_limite": "2026-12-08T20:59:00-03:00",
  "ordem": 1,
  "tipo": "PARCIAL"
}
```

## Registro e consulta de entregas

1. O líder envia um `marco_id` da edição da equipe, uma `descricao` e, quando tiver
   material externo, `referencias`. As referências usam a política de links HTTPS do
   projeto, com até 2.048 caracteres por URL.
2. A API exige equipe homologada, proposta aprovada no resultado da edição, treinamento
   concluído e edição aberta para mentoria. O envio é permitido até o instante do prazo,
   inclusive. Se as datas da edição mudarem, um prazo que entrou em conflito com o calendário
   precisa ser ajustado para voltar a aceitar envios.
3. O servidor grava autor e horário, deriva equipe e edição do caminho e guarda o prazo
   vigente no envio. A restrição única do banco impede envios duplicados, inclusive
   simultâneos.
4. As duas rotas de consulta por equipe mostram os registros autorizados, com o mais
   recente primeiro na listagem. A substituição ou o encerramento da atribuição encerra
   o acesso do mentor anterior. O mentor vigente pode consultar os envios anteriores da
   equipe que passou a acompanhar.

Exemplo de envio de uma entrega parcial

```json
{
  "marco_id": "4f870fb8-5957-4bb4-8075-ca8371297c75",
  "descricao": "Implementamos os fluxos de cadastro e consulta.",
  "referencias": ["https://github.com/equipe/prototipo"]
}
```

## Decisões pendentes e integração

- **Responsável e estado por marco.** O RF65 atribui o cadastro ao Comitê Científico e
  especifica título, descrição e prazo. A necessidade de registrar um responsável
  individual ou um estado próprio por marco fica pendente de definição.
- **Reenvio parcial.** Até existir uma política de substituição, vale um registro
  imutável por equipe e marco. Uma segunda tentativa dentro do prazo retorna `409`.
- **Cronograma (Q11).** Cada edição define a quantidade e as datas. O backend usa os
  limites disponíveis da edição e o registro de conclusão do treinamento como referência
  para o início da mentoria. A BE-S7-05 poderá usar uma fase própria quando houver
  abertura e encerramento de fases no calendário.
- **Feedback e painel (BE-S6-03 e BE-S6-04).** O feedback referencia o marco e a entrega da
  equipe (chaves compostas) e entra no histórico unificado de
  [feedbacks e histórico](feedbacks-mentoria.md). Um marco com feedbacks não pode ser excluído
  (409), como um marco com entregas. O [painel do mentor](painel-mentor.md) usa os mesmos dados.
- **Submissão final e versões (BE-S6-07 e BE-S6-08).** O marco `FINAL` recebe a
  [submissão final](submissao-final.md) na mesma entidade de entrega por equipe e marco.
  As versões futuras podem apontar para essa entrega e preservar o histórico de artefatos.

## Avisos in-app (BE-S6-06)

Entrega parcial e submissão final avisam o mentor vigente; a alteração de `data_limite` de um marco avisa integrantes das equipes elegíveis que ainda não entregaram e os mentores vigentes. Marco criado ou excluído não avisa. Detalhes e chaves em [Central de notificações](central-de-notificacoes.md#eventos-de-mentoria).
