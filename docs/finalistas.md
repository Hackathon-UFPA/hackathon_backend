[← Voltar ao README](../README.md)

# Seleção de finalistas e apresentações — BE-S7-01

RF54, RN20, RN21 e Q15. A fonte é exclusivamente o retrato imutável do [resultado final homologado](resultado-final.md). A seleção não altera notas, pareceres, posições nem a homologação.

| Rota | Acesso | Resultado |
|------|--------|-----------|
| `GET /admin/hackathons/{id}/finalistas` | Organizador da organização (e DEV) | Decisão e agenda; antes dela, `estado = null` e `trilhas = []` |
| `POST /admin/hackathons/{id}/finalistas` | Organizador da organização (e DEV) | Seleciona e comunica em uma transação |
| `GET /equipes/{id}/finalista` | Integrante da própria equipe (e DEV) | `selecao_concluida`, `selecionada` e, se selecionada, sua apresentação |

## Pedido de seleção

O corpo informa **uma entrada por trilha que tenha projetos classificados**. Cada entrada traz `quantidade` positiva e exatamente esse número de apresentações. `submissao_id` deve corresponder às primeiras `quantidade` posições da trilha no ranking homologado. A ordem dos itens no JSON não altera a decisão.

```json
{
  "trilhas": [
    {
      "codigo": "IDEIAS_INOVADORAS",
      "quantidade": 1,
      "apresentacoes": [
        {
          "submissao_id": "00000000-0000-0000-0000-000000000001",
          "apresentacao_em": "2027-02-10T14:00:00-03:00",
          "local_ou_link": "Auditório A",
          "formato": "PRESENCIAL"
        }
      ]
    }
  ]
}
```

`formato`: `PRESENCIAL`, `ONLINE` ou `HIBRIDO`. `apresentacao_em` exige fuso no pedido, deve ser futura ao criar uma seleção e é armazenada em UTC, conforme as demais datas do banco. As respostas devolvem o horário com fuso UTC. `local_ou_link` aceita um local para apresentações presenciais; para `ONLINE` ou `HIBRIDO`, deve ser um link HTTPS válido pela política de links existente. Link inválido responde 422; data passada, hackathon cancelado, projeto não classificado, de outra trilha ou edição, ou posição fora do corte respondem 409. Campo desconhecido ou dado malformado responde 422. Sem homologação, responde 409. A seleção é única por edição; repetição do mesmo conteúdo normalizado devolve a seleção existente sem novos avisos, mesmo depois de a data marcada passar ou de a edição ser cancelada. Conteúdo diferente responde 409.

## Decisão, auditoria e integridade

`selecoes_finalistas` guarda `selecao_id`, edição, `homologacao_id`, `estado = CONCLUIDA`, `decidido_por`, `decidido_em`, hash do pedido e total de avisos criados. `trilhas_selecao_finalistas` guarda o corte configurado por trilha. `finalistas` guarda `finalista_id`, `resultado_final_id`, trilha, posição, `estado = SELECIONADO`, data e horário, local ou link e formato. `finalista_id` é a referência estável para BE-S7-02 e BE-S7-03; esses cards devem consultar esta seleção, sem modificar o resultado homologado. O contrato não antecipa estados de premiação ou publicação.

A API trava a linha da edição, valida o prefixo do ranking homologado e grava decisão, agenda e avisos na mesma transação. Restrições de unicidade e chaves compostas no banco ligam o finalista ao retrato oficial da mesma homologação, trilha e posição. Erro de gravação desfaz tudo. A consulta privada retorna apenas os dados da própria equipe; `posicao` respeita a decisão `divulgar_posicoes` da homologação. Não há rota pública de finalistas neste card.

## Avisos

Cada integrante de equipe selecionada recebe um item `FINALISTA` na central, com `referencia = {"tipo": "FINALISTA", "id": finalista_id}` e chave `finalista:{finalista_id}:{equipe_id}`. `dados` traz IDs da edição, equipe, submissão e finalista, trilha e agenda; `apresentacao_em` usa UTC com deslocamento explícito. O texto e os dados não contêm dados pessoais, notas nem pareceres. A deduplicação é garantida por `(usuario_id, chave_idempotencia)`. O fluxo não produz e-mail: a política transacional vigente não aprova e-mail para este novo evento.

## Decisões provisórias para Q15

- O Organizador escolhe uma quantidade positiva por trilha, limitada pelo número de classificados. Não há número fixo no código.
- O corte inclui exatamente as primeiras posições de cada trilha, sem pular projetos. A seleção é concluída uma vez e não tem edição ou cancelamento neste card.
- Cada finalista recebe sua própria agenda. Não se impõe antecedência mínima, duração, nem limite de apresentações simultâneas; essas regras dependem da definição de Q15.
- Não há divulgação pública dos finalistas antes do fluxo de publicação. O painel da equipe informa se ela foi selecionada após a decisão concluída.
