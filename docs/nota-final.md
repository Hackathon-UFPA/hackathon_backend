[← Voltar ao README](../README.md)

# Ranking por trilha e composição da nota final — BE-S6-11

RF50, RF51, RN20, RN26 e Q23. Todas as rotas exigem token e conta ativa.

| Rota | Quem acessa | O que faz |
|------|-------------|-----------|
| `GET /admin/hackathons/{id}/nota-final/pesos` | Organizador (e DEV) | Pesos por comitê (`null` até configurar) e se já estão travados |
| `PUT /admin/hackathons/{id}/nota-final/pesos` | Organizador (e DEV) | Define os pesos, **antes** da abertura da avaliação |
| `GET /admin/hackathons/{id}/ranking` | Organizador (e DEV) | Ranking por trilha com a composição da nota de cada projeto e as pendências |
| `PUT /admin/hackathons/{id}/nota-final/visibilidade` | Organizador (e DEV) | Libera ou oculta a nota final para as equipes |
| `GET /equipes/{id}/nota-final` | Integrantes da equipe (e DEV) | Composição da **própria** nota, só depois da liberação |

## Decisões em aberto (provisório)

A Q07 (consolidação dentro do comitê) e a Q23 (pesos e forma de composição) ainda não têm resposta. Esta entrega usa regras provisórias, todas isoladas para trocar sem mexer no resto:

| Ponto | Regra provisória | Onde mudar |
|-------|------------------|------------|
| Pesos | Dois pesos por edição (científico e técnico), em %, somando 100, sem valor padrão | `PUT .../pesos`, `ck_hackathon_pesos_nota_final` |
| Consolidação intra-comitê | Média simples das avaliações completas do comitê (a mesma da RF31) | `media_das_notas`, usada em `montar_trilhas` |
| Trilha | O tema da proposta (`submissoes.tema_id`) | `listar_projetos_aprovados` e `montar_trilhas` |
| Desempate | Veja [Desempate](#desempate) | `_chave_de_posicao` |
| Visibilidade para a equipe | Só a composição da própria nota, sem posição | `consultar_nota_final_da_equipe` |

**Dependência: BE-S6-10.** A avaliação técnica (notas do Comitê Técnico) ainda não existe. A única fonte das notas técnicas é `listar_notas_tecnicas` em [`controllers/nota_final.py`](../app/controllers/nota_final.py), que hoje devolve vazio: todo projeto aprovado fica com a pendência `AVALIACAO_TECNICA_PENDENTE` e sem nota final. A BE-S6-10 só precisa preencher essa função (avaliações **completas** dos avaliadores designados, mesmo critério da RF30) e somar as avaliações técnicas em `existe_avaliacao_iniciada`, para que elas também travem os pesos. O cálculo, o ranking e os testes numéricos não mudam.

## Quem entra e de onde vem cada nota

Entram os projetos **aprovados na homologação** do resultado científico (`resultados_proposta.aprovada = true`, RF31). Sem homologação não há ranking (`RESULTADO_NAO_HOMOLOGADO`).

- **Nota científica:** a média oficial gravada na homologação (`resultados_proposta.nota_media`). É imutável, então o ranking não recalcula nem reinterpreta as avaliações científicas.
- **Nota técnica:** média simples das avaliações técnicas completas dos avaliadores designados ao projeto. Só existe com **todas** as avaliações designadas concluídas. Uma média parcial favoreceria quem foi avaliado por menos gente, então não é usada.

## Fórmulas e arredondamento

Tudo em `Decimal`, nunca `float`. O arredondamento é sempre `ROUND_HALF_UP` em duas casas (`0,125` vira `0,13`; o `round()` do Python daria `0,12`).

```
nota_técnica = média(notas técnicas completas)                    -> 2 casas
nota_final   = (científica x peso_científico + técnica x peso_técnico) / 100
                                                                   -> 2 casas, UMA vez, no fim
```

A divisão usa 50 dígitos de precisão, então só o arredondamento final altera o valor. Quem confere à mão com os números publicados chega ao mesmo resultado, já que as duas notas de fase aparecem na resposta com duas casas.

Exemplo, pesos 40/60: científica 9,00 e técnica 7,00 (média de 6 e 8) dão `(9 x 40 + 7 x 60) / 100 = 7,80`. Científica 7,68 e técnica 10,00 dão `(7,68 x 40 + 10 x 60) / 100 = 9,072`, ou seja, `9,07`.

## Pesos (RN20, RF51)

`peso_comite_cientifico` e `peso_comite_tecnico` ficam em `hackathon` (`numeric(5,2)`). Regras, conferidas no schema e de novo no banco (`ck_hackathon_pesos_nota_final`):

- cada peso de 0 a 100, com até duas casas;
- somam exatamente 100 (422 caso contrário);
- sem valor padrão: enquanto forem `NULL`, o ranking responde `PESOS_NAO_CONFIGURADOS`.

**Definidos antes da abertura.** Mudar os pesos responde 409 (`travados = true`) quando:

- já existe **qualquer** avaliação do hackathon, inclusive rascunho;
- o resultado já foi homologado;
- o hackathon está `FINALIZADO` ou `CANCELADO`.

Reenviar os valores que já estão gravados responde 200 sem alterar nada (o frontend pode reenviar a configuração inteira). A troca trava a linha do `hackathon` (`SELECT ... FOR UPDATE`), o mesmo lock da avaliação e da homologação: uma avaliação enviada ao mesmo tempo ou nasce antes (e a troca recebe 409) ou depois da troca (e já nasce sob os novos pesos). O status `EM_AVALIACAO` sozinho **não** trava: o Organizador não fica sem poder configurar se esqueceu.

## Ranking por trilha (RF50)

`GET .../ranking` devolve uma lista de `trilhas` (cada uma um tema, em ordem alfabética sem acento; propostas sem tema formam uma trilha com `tema_id = null`, no fim). Cada trilha tem os `projetos` com `posicao` e `composicao`:

```json
{
  "peso_comite_cientifico": "40.00",
  "peso_comite_tecnico": "60.00",
  "homologado": true,
  "pode_liberar_para_equipes": true,
  "pendencias": [],
  "trilhas": [{
    "tema_titulo": "Água",
    "projetos": [{
      "posicao": 1,
      "composicao": {
        "nota_cientifica": "7.68", "peso_cientifico": "40.00",
        "nota_tecnica": "10.00", "peso_tecnico": "60.00",
        "avaliacoes_tecnicas": 2, "nota_final": "9.07"
      }
    }]
  }]
}
```

Cada trilha começa na posição 1. Projeto sem nota final fica no fim da trilha, com `posicao = null`.

### Desempate

Determinístico e **sem posições repetidas**. Para a mesma nota final, vale, nesta ordem: maior nota técnica, maior nota científica, quem enviou a proposta antes e, por fim, o `submissao_id`. O resultado não depende da ordem em que o banco devolve as linhas.

### Pendências

`pode_liberar_para_equipes` só é verdadeiro sem nenhuma:

| Código | Quando |
|--------|--------|
| `PESOS_NAO_CONFIGURADOS` | Algum peso ainda é `NULL` |
| `RESULTADO_NAO_HOMOLOGADO` | O resultado científico ainda não foi homologado |
| `AVALIACAO_TECNICA_PENDENTE` | Projeto aprovado sem todas as avaliações técnicas designadas concluídas |

## Privacidade e visibilidade (RN26)

| Quem | Vê |
|------|----|
| Organizador (e DEV) | Pesos, médias de cada comitê, nota final, posição e pendências de todos os projetos |
| Integrante da equipe (e DEV) | Só a composição da **própria** nota, e só depois da liberação |
| Comitês, mentores, participantes de outra equipe | Nada (403) |
| Sem token | 401 |

Nenhuma resposta traz identidade, e-mail, nota individual, parecer ou recomendação de avaliador: só as médias de cada comitê e a contagem de avaliações técnicas.

**Liberação.** `nota_final_visivel_equipes` nasce `false`. Liberar exige pesos e nenhuma pendência (409 caso contrário), para ninguém ver nota provisória. Ocultar de novo vale sempre. O banco recusa liberar sem pesos (`ck_hackathon_nota_final_visivel`).

**Consulta da equipe.** `GET /equipes/{id}/nota-final` responde 200 com `visivel = false` e nada além disso quando: a nota não foi liberada, a equipe não foi aprovada ou a nota daquela equipe voltou a ter pendência. Quando visível, traz as notas de cada comitê, os pesos e a nota final. **Não traz posição**, nem dados de outras equipes, seguindo o que a RF34 já faz com a nota média e a classificação do resultado científico. Confirmar com o grupo se a equipe deve ver a própria posição.

Isolamento entre organizações: as rotas do Organizador usam `gestor_do_hackathon`; Organizador de outra organização recebe 403.

## Fora do escopo

- **Retrato imutável do ranking.** O ranking é calculado na hora. Os insumos são estáveis (nota científica homologada, pesos travados, avaliações técnicas que a BE-S6-10 deverá bloquear depois de concluídas), mas não há `homologacao` própria da nota final. Se o grupo quiser uma divulgação oficial do ranking, o caminho é gravar um retrato como a RF31 faz.
- **Divulgação pública.** Não há rota pública do ranking.
- **Notificação.** Nada é notificado: por decisão de 05/11, o chat só notifica dentro da plataforma e esta tarefa não tem produtor de notificação.

## Migration

[`V202611271000__pesos_nota_final.sql`](../migrations/V202611271000__pesos_nota_final.sql) adiciona `hackathon.peso_comite_cientifico`, `peso_comite_tecnico` e `nota_final_visivel_equipes` com as duas constraints acima. Nenhuma coluna é exposta pelas respostas de hackathon existentes.

---

[← Voltar ao README](../README.md)
