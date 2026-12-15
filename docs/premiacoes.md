[← Voltar ao README](../README.md)

# Premiação por trilha — BE-S7-02

RF55, RN21 e Q15. Catálogo de prêmios por edição e trilha, atribuição a finalistas, decisão do Organizador e histórico de auditoria. A fonte dos finalistas é a [seleção de finalistas](finalistas.md) (`finalista_id` é a referência estável). Nada daqui é público: nenhuma rota de equipe ou de visitante devolve prêmios, e nenhum aviso é criado. A divulgação é feita pela [publicação dos resultados](publicacao-resultados.md) (BE-S7-03).

Todas as rotas são do Organizador da organização dona da edição (e DEV).

| Rota | Resultado |
|------|-----------|
| `GET /admin/hackathons/{id}/premiacao` | Estado, totais, prêmios por trilha e vencedor de cada um |
| `GET /admin/hackathons/{id}/premiacao/historico` | Auditoria em ordem cronológica |
| `POST /admin/hackathons/{id}/premios` | Cadastra um prêmio. 201 ao criar, 200 se o pedido idêntico já existe |
| `PATCH /admin/hackathons/{id}/premios/{premio_id}` | Altera `nome`, `descricao` ou `valor` (a trilha não muda) |
| `DELETE /admin/hackathons/{id}/premios/{premio_id}` | Exclui prêmio sem vencedor (204) |
| `PUT /admin/hackathons/{id}/premios/{premio_id}/atribuicao` | Atribui a um finalista. 201 ao criar, 200 se o par já existe |
| `DELETE /admin/hackathons/{id}/premios/{premio_id}/atribuicao` | Remove a atribuição (204) |
| `POST /admin/hackathons/{id}/premiacao/aprovar` | Registra a decisão do Organizador |

## Catálogo

```json
{ "trilha_codigo": "IDEIAS_INOVADORAS", "nome": "Primeiro lugar", "descricao": "Troféu e bolsa", "valor": "1500.00" }
```

`trilha_codigo` deve ser uma trilha premiável: `IDEIAS_INOVADORAS` ou `PRODUTOS_STARTUPS`, as mesmas do Comitê Técnico (outro valor responde 422). `valor` é opcional, não negativo, com até duas casas. O nome é aparado e não se repete na mesma trilha e edição, ignorando caixa (índice único no banco). Campo desconhecido responde 422.

**Idempotência.** Repetir exatamente o mesmo cadastro devolve o prêmio existente com 200, sem novo evento. Mesmo nome na trilha com outro conteúdo responde 409. Repetir a mesma alteração devolve o prêmio e não gera evento nem muda `atualizado_em`. Todas as mudanças de uma edição são serializadas pela trava da linha do hackathon, a mesma das demais decisões.

## Atribuição

Exige a seleção de finalistas concluída. O finalista deve ser da edição e da **mesma trilha** do prêmio (409 em outra trilha, 404 se não existe na edição). Cada prêmio tem um vencedor e cada finalista recebe um prêmio; repetir o mesmo par é idempotente, e um segundo vencedor ou um segundo prêmio responde 409. O banco repete essas garantias: unicidade por prêmio e por finalista, chaves compostas com a trilha e gatilho que confere a edição.

## Decisão e estados

Sem decisão registrada, `estado = EM_ELABORACAO`: o Organizador monta e revisa o catálogo e as atribuições. `POST .../premiacao/aprovar` (corpo opcional `{"observacao": "..."}`) exige seleção concluída e ao menos uma atribuição, grava `decisoes_premiacao` e passa a `APROVADA`. A decisão é única e congela tudo: depois dela, criar, alterar, excluir e atribuir respondem 409, e o banco recusa as mesmas mudanças por gatilho. Repetir o pedido com a mesma observação devolve a decisão existente (200, também após o cancelamento da edição); outra observação responde 409. Edição cancelada bloqueia mudanças e a primeira aprovação, mas não as consultas.

## Auditoria

`eventos_premiacao` é append-only (gatilhos recusam `UPDATE` e exclusão direta) e não aponta para o prêmio por chave estrangeira, então sobrevive à exclusão. Cada evento traz tipo, usuário, horário UTC e `dados` com o retrato do prêmio:

`PREMIO_CRIADO`, `PREMIO_ATUALIZADO` (`antes` e `depois`), `PREMIO_REMOVIDO`, `PREMIO_ATRIBUIDO` (finalista, equipe e submissão), `ATRIBUICAO_REMOVIDA` e `PREMIACAO_APROVADA` (totais e observação).

Os mesmos eventos entram na [trilha única](auditoria.md), sem a descrição e a observação (BE-S7-10).

## Decisões provisórias para Q15

- Um vencedor por prêmio e um prêmio por finalista. Premiar a mesma equipe duas vezes ou dividir um prêmio exige outra regra.
- A aprovação não exige que todos os prêmios do catálogo tenham vencedor.
- Só trilhas com classificação técnica são premiáveis; prêmios gerais da edição, sem trilha, não existem neste card.
- Depois de aprovada, a premiação não tem reabertura nem correção.
- O valor é um número em reais, sem moeda ou parcelas.

Essas regras ainda dependem de validação com o professor e o Squad 1.

[← Voltar ao README](../README.md)
