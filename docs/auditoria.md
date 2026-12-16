# Auditoria dos fluxos críticos (BE-S7-10)

RNF18, RNF11, RNF12; RF31, RF52 e RF59. Uma trilha única, só de acréscimo, com quem fez, o que fez, quando (UTC), em qual registro e, quando cabe, os valores de antes e de depois.

## Consulta

`GET /admin/auditoria`: Organizador vê os eventos da própria organização; DEV, os de todas. Os demais perfis recebem 403. O Comitê fica de fora porque a trilha mostra quem avaliou qual proposta.

| Filtro | Uso |
| --- | --- |
| `hackathon_id` | Uma edição. De outra organização, responde 403 |
| `fluxo`, `acao` | Valores da tabela abaixo |
| `ator_id` | Quem fez |
| `referencia_tipo`, `referencia_id` | A história de um registro |
| `de`, `ate` | Período, com os limites incluídos. Sem fuso, vale como UTC |
| `limite`, `deslocamento` | Página: 50 por padrão, no máximo 100 |

A resposta vem do mais recente para o mais antigo, com `total` antes da paginação. Não há rota para criar, alterar ou apagar eventos.

## O que é registrado

| Fluxo | Ações |
| --- | --- |
| `EQUIPE` | Equipe criada e alterada, composição alterada, membro adicionado, alterado e removido, inscrição concluída, equipe homologada e homologação revertida |
| `PROPOSTA` | Proposta enviada e reenviada, submissão final enviada (cada versão) |
| `AVALIACAO` | Distribuição, redistribuição e substituição de avaliadores, conflito de interesse, avaliação enviada (científica e técnica) |
| `RESULTADO` | Pesos, visibilidade da nota, resultado científico e final homologados, finalistas selecionados, resultados publicados |
| `FASE` | Edição criada, alterada e excluída, status da edição, reabertura das inscrições, prorrogação de prazo, fases do cronograma, treinamento concluído |
| `MENTORIA` | Conta do mentor (cadastro, alteração, ativação, reativação, desativação), atribuição, substituição e encerramento |
| `PREMIACAO` | Prêmio criado, atualizado e removido, atribuição e remoção, premiação aprovada |
| `EXPORTACAO` | Exportação em CSV iniciada; `referencia_id` é a linha de `exportacoes_csv`, que guarda o andamento |
| `PAINEL` | Consulta ao painel administrativo (RF59), com a lista e os filtros usados |
| `COMUNICACAO` | Comunicado criado (rascunho), agendado, publicado e cancelado, e consulta à lista de destinatários ([Comunicados](comunicados.md)). Sem título, corpo, destinatários nem e-mail |
| `USUARIO` | Conta cadastrada, alterada, desativada e reativada pelo Organizador ou Comitê Científico (RF07). Guarda o perfil e se está ativa; dos dados pessoais, só quais campos mudaram |

Rascunhos, convites enviados e recusados e pedidos recusados não geram evento (exceção: o rascunho de comunicado registra `COMUNICADO_CRIADO`, pela autoria). Repetir um pedido que não muda nada também não. `ator_id` nulo significa que a própria plataforma agiu, como na homologação automática da equipe.

## Garantias

- **Mesma transação.** O evento é gravado junto com a operação. Se ele falhar, a operação é desfeita; se a operação falhar, o evento não fica.
- **Imutável.** Gatilhos recusam `UPDATE`, `DELETE` e `TRUNCATE` em `eventos_auditoria`. O histórico da premiação (`eventos_premiacao`), que só recusava `UPDATE`, agora recusa também a exclusão direta.
- **Sobrevive à exclusão.** Sem chaves estrangeiras: o evento continua depois que a edição, a equipe ou a conta some, e nunca impede uma exclusão permitida. A organização é copiada para o evento, e é ela que define quem pode consultá-lo.
- **Sem dados secretos.** Só entram os campos listados em [`app/const/auditoria.py`](../app/const/auditoria.py). Outro campo levanta `CampoNaoAuditavel`, em qualquer nível. Ficam de fora senha, token, e-mail, nome de pessoa, nota, parecer, recomendação, motivos, observações e o conteúdo da proposta. No reenvio da proposta e na conta do mentor, a trilha diz quais campos mudaram, sem os valores pessoais. A busca por texto no painel vira só `com_busca`.

O nome de quem fez (`ator_nome`) é lido da conta na hora da consulta, não fica no evento.

**Limite.** Os gatilhos protegem contra a aplicação e contra comandos comuns. Quem é dono do banco ainda pode desligá-los. Impedir isso exige um usuário de banco sem essa permissão para a API ou uma cópia externa dos eventos, o que é decisão de infraestrutura.

## Como registrar em um fluxo novo

No service, antes do `commit`:

```python
auditoria.registrar_alteracao(
    db,
    acao=AcaoAuditoria.STATUS_DA_EDICAO_ALTERADO,
    ator=usuario,
    referencia=ReferenciaAuditoria.EDICAO,
    referencia_id=hackathon.id,
    hackathon_id=hackathon.id,
    antes={"status": anterior},
    depois={"status": hackathon.status},
)
```

`registrar` grava sempre; `registrar_alteracao` grava só os campos que mudaram. Ação nova: uma linha em `AcaoAuditoria` e o fluxo dela em `FLUXOS`, sem migration. Campo novo: em `CAMPOS_PERMITIDOS`, depois de conferir que não é dado pessoal nem secreto.

**BE-S7-05 (abrir, encerrar e reabrir fases).** Já grava na trilha, no fluxo `FASE`: `STATUS_DA_EDICAO_ALTERADO` (transição), `INSCRICOES_REABERTAS` e `FASE_PRORROGADA`, na mesma transação do histórico `mudancas_de_fase`. A justificativa fica nesse histórico, não na trilha. Veja [Fases do edital](fases-do-edital.md).

## Pendências (validar com o professor e o Squad 1)

- **Retenção.** Sem prazo definido: nada é apagado. Um prazo exigirá uma rotina própria e autorizada, porque o banco recusa exclusões. Veja [Segurança e LGPD](lgpd-seguranca.md).
- **Antes e depois.** "Quando autorizado", no card, não diz quais dados. A escolha provisória é não guardar dados pessoais, notas nem pareceres.
- **Conta excluída.** O evento mantém o identificador de quem fez. Anonimizar depende da mesma política.
- **Início da trilha.** Começa nesta migration. O que aconteceu antes continua nos registros de cada módulo e não foi copiado.

## Testes

[`tests/test_auditoria.py`](../tests/test_auditoria.py) exercita os fluxos pela API e confere autor, ação, data, referência e antes/depois. Cobre também imutabilidade, desfazimento nos dois sentidos, campos recusados, filtros, perfis e isolamento entre organizações.

[← Voltar ao README](../README.md)
