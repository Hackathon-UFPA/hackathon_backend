[← Voltar ao README](../README.md)

# Publicação dos vencedores e resultados finais — BE-S7-03

RF56, RF10, RF14, RN21 e RN22. Página pública com trilhas, vencedores, prêmios, finalistas, agenda das apresentações e linha do tempo da edição. A fonte é só o que já foi decidido e não muda mais: o [resultado final homologado](resultado-final.md) (BE-S6-12), a [seleção de finalistas](finalistas.md) (BE-S7-01) e a [premiação aprovada](premiacoes.md) (BE-S7-02). Publicar é um ato próprio do Organizador. Aprovar a premiação não divulga nada.

| Rota | Acesso | Resultado |
|------|--------|-----------|
| `GET /admin/hackathons/{id}/publicacao-resultados` | Organizador da organização (e DEV) | Antes: `pendencias`, `pode_publicar` e, sem pendências, a prévia. Depois: o retrato publicado |
| `POST /admin/hackathons/{id}/publicacao-resultados/publicar` | Organizador da organização (e DEV) | Grava o retrato e torna público. Sem corpo |
| `GET /publico/hackathons/{id}/resultados` | Público, sem login | Antes: `publicado = false` e `trilhas` vazia. Depois: o retrato publicado. Sempre traz o `cronograma` público |

## Quando é possível publicar

| Código | Quando |
|--------|--------|
| `EDICAO_EM_RASCUNHO` | A edição está em `RASCUNHO` e não aparece em nenhuma rota pública |
| `HACKATHON_CANCELADO` | A edição foi cancelada |
| `RESULTADO_FINAL_NAO_HOMOLOGADO` | O resultado final (BE-S6-12) ainda não foi homologado |
| `FINALISTAS_NAO_SELECIONADOS` | A seleção de finalistas (BE-S7-01) não foi concluída |
| `PREMIACAO_NAO_APROVADA` | A premiação (BE-S7-02) ainda está em elaboração |

Com pendências, `POST .../publicar` responde 409 com todas as mensagens e não grava nada.

## Retrato publicado

`publicacoes_resultado` guarda uma linha por edição: as decisões de origem (homologação, seleção e decisão da premiação, com chaves compostas para a mesma edição), quem publicou, quando, `posicoes_divulgadas`, os totais e `conteudo`, o JSON exato que o público recebe. A prévia do Organizador é montada pela mesma função, então o publicado é igual à última prévia vista.

```json
{
  "posicoes_divulgadas": false,
  "trilhas": [
    {
      "codigo": "IDEIAS_INOVADORAS",
      "titulo": "Ideias Inovadoras",
      "vencedores": [
        {
          "submissao_id": "…", "equipe": "Equipe A", "titulo": "Projeto", "tema": "Tema", "posicao": null,
          "premio": { "nome": "Primeiro lugar", "descricao": "Troféu", "valor": "1500.00" }
        }
      ],
      "finalistas": [
        {
          "submissao_id": "…", "equipe": "Equipe A", "titulo": "Projeto", "tema": "Tema", "posicao": null,
          "apresentacao_em": "2027-02-10T17:00:00Z", "formato": "PRESENCIAL", "local": "Auditório A"
        }
      ]
    }
  ]
}
```

- **Vencedores**: só prêmios atribuídos, na ordem do catálogo da trilha (ordem de cadastro). Prêmio sem vencedor não aparece.
- **Finalistas**: todos os selecionados da trilha, com data (UTC), formato e local.
- **Posição**: segue `divulgar_posicoes` da homologação do resultado final. Sem essa autorização, `posicao` é nula e os finalistas ficam em ordem alfabética da equipe, para que a ordem não revele a classificação.
- **Privacidade**: equipe, título e tema vêm do retrato homologado. Nada de integrantes, e-mails, IDs de usuário ou de equipe, notas, composição da nota, pareceres ou quem decidiu. Em apresentações `ONLINE` e `HIBRIDO`, `local` é nulo: o link da sala não é publicado.

**Imutabilidade.** Um gatilho recusa `UPDATE` em `publicacoes_resultado` e a tabela é única por edição. Excluir continua possível, para remover a edição inteira. Repetir `POST .../publicar` devolve a publicação existente (200), inclusive depois do cancelamento da edição. Mudanças posteriores no cadastro (nome da equipe, local da apresentação) não alteram o que foi publicado.

**Versionamento.** Não há segunda versão: todas as fontes são imutáveis depois das respectivas decisões (homologação, seleção e premiação não têm reabertura), então o retrato não tem o que corrigir. Se o grupo criar reabertura da premiação (Q15), a tabela pode ganhar `versao` com a mesma estrutura.

**Concorrência.** A publicação trava a linha do `hackathon` (`SELECT ... FOR UPDATE`), a mesma trava das decisões anteriores. Duas publicações simultâneas gravam um retrato; a segunda devolve o existente.

## Página pública

`GET /publico/hackathons/{id}/resultados` segue as demais rotas de `/publico/hackathons` ([Conteúdo institucional](conteudo-institucional.md)): sem login, 404 para edição inexistente ou em `RASCUNHO`. `cronograma` é a linha do tempo pública (`/cronograma`), lida na hora, com a fase atual destacada. `publicado_em` é a data da publicação. A edição cancelada depois de publicar continua mostrando o retrato.

## Contrato para o frontend

- Tela do Organizador: habilitar "Publicar" com `pode_publicar`; listar `pendencias`. Mostrar `conteudo` como prévia e pedir confirmação: depois de publicar, não há como desfazer.
- Página pública: com `publicado = false`, mostrar só o cronograma ("resultados em breve"). Com `true`, uma seção por trilha com vencedores (prêmio) e finalistas (agenda). Mostrar a posição só quando vier preenchida.

## Auditoria

A publicação guarda autor, data UTC e as decisões de origem, e entra na [trilha única](auditoria.md) (BE-S7-10).

## Fora do escopo

- Aviso às equipes ou e-mail na publicação: as equipes já recebem o resultado final e o aviso de finalista na central.

## Decisões provisórias (validar com o professor e o Squad 1)

- Publicação única, sem despublicar nem republicar.
- Link de apresentação online não é público.
- A ordem dos vencedores é a do catálogo da trilha.

## Migration

[`V202612141400__publicacao_resultados.sql`](../migrations/V202612141400__publicacao_resultados.sql) cria `publicacoes_resultado`, o gatilho de imutabilidade e as chaves únicas `(id, hackathon_id)` em `selecoes_finalistas` e `decisoes_premiacao`, usadas pelas chaves compostas.

## Testes

`tests/test_publicacao_resultados.py`: pendências e ausência de divulgação antes do ato (inclusive com a premiação aprovada), prévia igual ao publicado, vencedores, prêmios, finalistas e agenda, ausência de dados privados no público e no retrato, prêmio sem vencedor, posição com e sem autorização (ordem alfabética), link online oculto, idempotência, imutabilidade e coerência no banco, retrato independente de mudanças posteriores, publicações simultâneas, edição em rascunho, cancelada antes e depois, permissões por perfil e organização e rota pública sem login.

[← Voltar ao README](../README.md)
