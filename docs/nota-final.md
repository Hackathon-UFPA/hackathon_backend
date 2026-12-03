[← Voltar ao README](../README.md)

# Ranking por trilha e composição da nota final — BE-S6-11

RF49 a RF51, RN20, RN21, RN26, Q07 e Q23. Todas as rotas exigem token e conta ativa.

| Rota | Quem acessa | O que faz |
|------|-------------|-----------|
| `GET /admin/hackathons/{id}/nota-final/pesos` | Organizador (e DEV) | Pesos por comitê (`null` até configurar) e se já estão travados |
| `PUT /admin/hackathons/{id}/nota-final/pesos` | Organizador (e DEV) | Define os pesos, **antes** da abertura da avaliação |
| `GET /admin/hackathons/{id}/ranking` | Organizador (e DEV) | Ranking por trilha com a composição da nota de cada projeto e as pendências |
| `PUT /admin/hackathons/{id}/nota-final/visibilidade` | Organizador (e DEV) | Libera ou oculta a nota final para as equipes |
| `GET /equipes/{id}/nota-final` | Integrantes da equipe (e DEV) | Composição da **própria** nota, só depois da liberação |

## Decisões em aberto

- **Q07.** A média simples das avaliações completas é provisória. O resultado da classificação técnica por projeto deve vir da regra de consolidação acordada para a BE-S6-10, inclusive se os avaliadores divergirem.
- **Q23.** A fórmula usa dois pesos por edição, em porcentagens que somam 100, sem valores padrão. Os pesos exatos e a forma de composição ainda dependem de confirmação.
- **Trilhas.** RF49 e RN21 preveem *Ideias Inovadoras* (`IDEIAS_INOVADORAS`), *Produtos e Startups* (`PRODUTOS_STARTUPS`) e o resultado `NAO_APROVADO`. O ranking recebe os códigos e títulos da classificação consolidada. A quantidade e a configuração das trilhas dependem de alinhamento com o professor.

## Integração com a BE-S6-10

A BE-S6-10 ([avaliação técnica](avaliacao-tecnica.md#avaliação-técnica-pela-rubrica--be-s6-10)) alimenta o ranking pelo [controller da nota final](../app/controllers/nota_final.py):

- `listar_notas_tecnicas` conta uma nota por designação vigente e elegível, com submissão final válida e avaliação `ENVIADA` vinculada ao identificador da designação. Rascunhos e avaliações de designações removidas ou inelegíveis ficam de fora.
- Cada designação vigente ocupa uma vaga, inclusive quando perde a elegibilidade. O mínimo esperado é a quantidade configurada em `avaliadores_por_projeto_final`. Uma vaga sem avaliação válida mantém o projeto em `AVALIACAO_TECNICA_PENDENTE`.
- **Classificação consolidada (provisória, Q07):** com todas as avaliações enviadas, vence a classificação escolhida pela maioria absoluta dos avaliadores. Empate ou divergência sem maioria fica em `CLASSIFICACAO_TECNICA_PENDENTE`.
- `existe_avaliacao_iniciada` considera também avaliações técnicas, inclusive rascunhos. A avaliação técnica trava a mesma linha da edição que protege a atualização dos pesos.

## Correções complementares da revisão do PR #42

A substituição excepcional troca uma designação por outra. A avaliação histórica permanece
ligada à designação original, mesmo se a mesma pessoa voltar ao projeto. A avaliação do
substituto é nova e as avaliações válidas dos demais avaliadores seguem no cálculo.
A substituição exige nova liberação da nota final. Enquanto houver vagas sem avaliação
válida ou classificação pendente, a edição não pode divulgar as notas às equipes.
Q07 e Q23 seguem em aberto. Consulte [Avaliação técnica](avaliacao-tecnica.md#correções-complementares-da-revisão-do-pr-42).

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

- Ambos ficam `NULL` até a configuração. Um peso isolado é inválido.
- Preenchidos em par, cada peso vai de 0 a 100, com até duas casas, e a soma é exatamente 100. A API responde 422 para pares inválidos.
- Enquanto os pesos estiverem nulos, o ranking retorna `PESOS_NAO_CONFIGURADOS`.

**Definidos antes da abertura.** Mudar os pesos responde 409 (`travados = true`) quando:

- já existe **qualquer** avaliação do hackathon, inclusive rascunho;
- o resultado já foi homologado;
- o hackathon está `FINALIZADO` ou `CANCELADO`.

Reenviar os valores que já estão gravados responde 200 sem alterar nada (o frontend pode reenviar a configuração inteira). A troca trava a linha do `hackathon` (`SELECT ... FOR UPDATE`), o mesmo lock da avaliação e da homologação: uma avaliação enviada ao mesmo tempo ou nasce antes (e a troca recebe 409) ou depois da troca (e já nasce sob os novos pesos). O status `EM_AVALIACAO` sozinho **não** trava: o Organizador não fica sem poder configurar se esqueceu.

Edições existentes que iniciaram a avaliação sem pesos permanecem com `travados = true` e os dois pesos nulos. A API recusa a configuração tardia e a liberação com 409. A regularização dessas edições depende de decisão de negócio sobre RN20 e Q23.

## Ranking por trilha (RF50)

`GET .../ranking` agrupa os projetos pelo código da trilha da classificação técnica consolidada. O tema é um atributo do projeto em `tema_id` e `tema_titulo`. O trecho abaixo mostra uma edição consolidada.

```json
{
  "peso_comite_cientifico": "40.00",
  "peso_comite_tecnico": "60.00",
  "homologado": true,
  "pode_liberar_para_equipes": true,
  "pendencias": [],
  "trilhas": [{
    "codigo": "IDEIAS_INOVADORAS",
    "titulo": "Ideias Inovadoras",
    "projetos": [{
      "tema_titulo": "Água",
      "posicao": 1,
      "composicao": {
        "nota_cientifica": "7.68", "peso_cientifico": "40.00",
        "nota_tecnica": "10.00", "peso_tecnico": "60.00",
        "avaliacoes_tecnicas": 2, "nota_final": "9.07"
      }
    }]
  }],
  "projetos_pendentes": [],
  "projetos_nao_aprovados": []
}
```

Cada trilha começa na posição 1 após a consolidação técnica de todos os projetos da edição. Enquanto houver pendência, as posições ficam nulas. `projetos_pendentes` traz os projetos que aguardam avaliações ou classificação. `projetos_nao_aprovados` traz os projetos com resultado técnico consolidado `NAO_APROVADO`, com composição da nota e posição nula.

### Desempate

Determinístico e **sem posições repetidas**. Para a mesma nota final, vale, nesta ordem: maior nota técnica, maior nota científica, quem enviou a proposta antes e, por fim, o `submissao_id`. O resultado não depende da ordem em que o banco devolve as linhas.

### Pendências

`pode_liberar_para_equipes` só é verdadeiro sem nenhuma:

| Código | Quando |
|--------|--------|
| `PESOS_NAO_CONFIGURADOS` | Algum peso ainda é `NULL` |
| `RESULTADO_NAO_HOMOLOGADO` | O resultado científico ainda não foi homologado |
| `AVALIACAO_TECNICA_PENDENTE` | Projeto aprovado sem todas as avaliações técnicas designadas concluídas |
| `CLASSIFICACAO_TECNICA_PENDENTE` | Todas as avaliações técnicas necessárias foram concluídas, e a classificação do projeto segue pendente |

## Privacidade e visibilidade (RN26)

| Quem | Vê |
|------|----|
| Organizador (e DEV) | Pesos, médias de cada comitê, nota final, posição e pendências de todos os projetos |
| Integrante da equipe (e DEV) | Só a composição da **própria** nota, e só depois da liberação |
| Comitês, mentores, participantes de outra equipe | Nada (403) |
| Sem token | 401 |

Nenhuma resposta traz identidade, e-mail, nota individual, parecer ou recomendação de avaliador: só as médias de cada comitê e a contagem de avaliações técnicas.

**Liberação.** `nota_final_visivel_equipes` nasce `false`. Liberar exige os dois pesos e a ausência de pendências (409 caso contrário). Ocultar de novo vale sempre. O banco também exige os dois pesos (`ck_hackathon_nota_final_visivel`).

**Consulta da equipe.** `GET /equipes/{id}/nota-final` responde 200 com `visivel = false` e campos da nota nulos se a divulgação estiver desativada, se houver qualquer pendência na edição ou se a equipe não tiver proposta aprovada na homologação científica. Quando visível, a resposta contém apenas as médias, os pesos, a contagem de avaliações e a nota final da própria equipe. A eventual divulgação da própria posição depende de alinhamento com o grupo.

Isolamento entre organizações: as rotas do Organizador usam `gestor_do_hackathon`; Organizador de outra organização recebe 403.

## Fora do escopo

- **Retrato imutável do ranking.** O ranking é calculado na hora com a nota científica
  homologada, pesos travados e avaliações técnicas enviadas e elegíveis no momento da
  consulta. O retrato definitivo é gravado pela homologação do resultado final
  ([BE-S6-12](resultado-final.md)).
- **Divulgação pública.** Não há rota pública do ranking. A lista pública dos classificados
  por trilha, sem notas, é a do [resultado final](resultado-final.md#divulgação-pública).
- **Notificação.** Esta rota não notifica nada. O aviso às equipes sai na homologação do
  [resultado final](resultado-final.md#aviso-às-equipes-central-de-notificações), só na central in-app.

## Migration

[`V202611271000__pesos_nota_final.sql`](../migrations/V202611271000__pesos_nota_final.sql) cria os pesos e o indicador de visibilidade. O histórico de deploy do repositório não registra execução, e a aplicação manual da migration em banco compartilhado não pôde ser confirmada. [`V202612011000__integridade_pesos_nota_final.sql`](../migrations/V202612011000__integridade_pesos_nota_final.sql) preserva o checksum anterior e substitui as duas constraints. Ela valida as linhas existentes. Se houver pesos preenchidos pela metade, a transação falha e a equipe precisa regularizar esses registros antes de reaplicar.

---

[← Voltar ao README](../README.md)
