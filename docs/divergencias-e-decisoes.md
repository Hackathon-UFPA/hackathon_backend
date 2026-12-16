# Divergências e decisões dos requisitos — BE-S7-14

O que o backend faz diferente do texto do requisito, ou decidiu sem regra aprovada. Complementa a [Matriz de requisitos](matriz-de-requisitos.md).

**Nenhum item abaixo está aprovado.** Aprovar cabe ao professor e ao Squad 1; este documento só prepara a decisão.

## Corrigido nesta entrega

A regra já estava escrita no card do requisito e faltava no código.

| Requisito | O que faltava | O que mudou |
| --- | --- | --- |
| RF07 | Alterações de usuários no histórico | Cadastro, alteração, desativação e reativação entram na [auditoria](auditoria.md), no fluxo `USUARIO` |
| RF08 | Cadastro no comitê manda convite por e-mail | Comitê Técnico e Comitê Científico recebem um link de uso único para definir a própria senha; `senha` virou opcional para eles ([Autenticação](autenticacao.md)) |
| RF21 | Integrante avisado da conferência do comprovante | Aviso na central e por e-mail, na aprovação e na recusa, sem o motivo ([Inscrição e homologação](inscricao-e-homologacao.md)) |
| RNF17 | Resposta às solicitações de dados pessoais | `POST .../solicitacoes-dados/{id}/responder` falhava em todo pedido válido, por um horário sem fuso; agora grava ([Segurança e LGPD](lgpd-seguranca.md)) |

## Regras em vigor hoje

### Estudantes, profissionais e mistos

- A equipe é `ESTUDANTES`, `PROFISSIONAIS` ou `MISTA`. A mista precisa de ao menos uma pessoa de cada tipo.
- O líder indica o tipo de cada pessoa, e a pessoa confirma com a própria conta, os termos e o comprovante do seu tipo.
- A edição escolhe as categorias que aceita, se exige autodeclaração e se exige comprovante de cada tipo.
- Por padrão, aceita as três categorias, exige os dois comprovantes e não exige autodeclaração.

A decisão da reunião de 05/11/2026 vale provisoriamente sobre o documento da Sprint 2. A validação da elegibilidade está na BE-S5-13.

### Comitê Científico

| Pode | Não pode |
| --- | --- |
| Cadastrar e gerenciar Comitê Técnico e Mentor | Cadastrar Organizador ou outro Comitê Científico, promover contas |
| Gerenciar temas e as duas rubricas | Editar a edição, as fases, o regulamento e o conteúdo público |
| Conferir comprovantes | Homologar resultados, definir pesos, finalistas e prêmios |
| Avaliar as propostas designadas | Avaliar projetos finais, que são do Comitê Técnico |
| Atribuir mentores e cadastrar os marcos da mentoria | Publicar comunicados, exportar CSV e consultar a auditoria |

### Estados do Hackathon

```
RASCUNHO → INSCRICOES → INSCRICOES_ENCERRADAS → ATIVO → EM_AVALIACAO → FINALIZADO
```

- `CANCELADO` vale a partir de qualquer estado que não terminou. `FINALIZADO` e `CANCELADO` são finais.
- O único retrocesso é reabrir as inscrições, com justificativa e novo prazo, antes da homologação do resultado científico.
- Quem muda é o Organizador da organização dona da edição. Detalhes em [Fases do edital](fases-do-edital.md).

## Divergências e decisões provisórias

"Aprovação" fica `pendente` até haver decisão registrada. Ao aprovar, troque por quem aprovou, a data e o link da ata ou do card.

### Participantes e inscrição

| Item | Requisitos | O que o requisito pede | O que o backend faz | O que decidir | Aprovação |
| --- | --- | --- | --- | --- | --- |
| <a id="d01"></a>D01 | RF01, RF21, RNF20, Q14 | Comprovante enviado como PDF ou imagem, com limite de tamanho | A API recebe um link `https` com extensão de PDF ou imagem. O arquivo fica em um serviço externo, e o tamanho só é conferido pela interface | Aceitar o link ou receber o arquivo na API, como no relatório final | pendente |
| <a id="d02"></a>D02 | RF01, RF23, RN25, Q26 | O documento da Sprint 2 previa só graduandos com vínculo ativo | Aceita estudantes, profissionais e equipes mistas, conforme a reunião de 05/11/2026. Cada edição liga ou desliga as categorias e os comprovantes exigidos | Confirmar quem pode concorrer, qual comprovante o profissional envia e se pós-graduação entra | pendente |
| <a id="d03"></a>D03 | RF03, Q17 | Entrar com Google ou GitHub | Não existe. Decisão da BE-S7-13: adiar. A Q17 segue aberta | Adiado para depois do MVP. Reabrir só com card próprio de OAuth, separado do login de senha | decisão de escopo de 16/12/2026 em [decisoes-de-escopo](decisoes-de-escopo.md); validação do grupo pendente |
| <a id="d04"></a>D04 | RF09, RNF19 | Aviso antes de expirar, com opção de continuar a sessão | A API informa `segundos_restantes`, mas não renova o token. Continuar exige novo login | Criar a renovação. Falta definir a duração máxima de uma sessão renovada | pendente |
| <a id="d07"></a>D07 | RF18, RF22, RF24, RN01, Q04 | Equipe de 3 a 5 | 3 a 5 é o padrão, e cada edição pode mudar o mínimo e o máximo | Confirmar 3 a 5 como regra fixa ou como padrão | pendente |
| <a id="d08"></a>D08 | RF21, Q25 | A história cita o Organizador; um comentário do banco cita o Comitê Científico | Os dois conferem. A Q25 está marcada no checklist, mas a resposta não está escrita na documentação | Registrar a resposta da Q25. O ajuste é uma linha em `app/security/permissoes.py` | pendente |
| <a id="d09"></a>D09 | RF23, RN30, Q27 | Situação "Não homologada" para a equipe que não cumpre os requisitos | A situação existe no banco, mas nada a aplica quando `homologacao_fim` vence: a equipe fica aguardando | Confirmar a situação e quem a aplica (rotina automática ou Organizador) | pendente |
| <a id="d10"></a>D10 | RF25 | O card não tem critério de aceite | Painel com situação, pendências por pessoa e `pode_concluir` | Escrever os critérios no card, a partir do que existe | pendente |

### Comitê Científico, temas e avaliação

| Item | Requisitos | O que o requisito pede | O que o backend faz | O que decidir | Aprovação |
| --- | --- | --- | --- | --- | --- |
| <a id="d05"></a>D05 | RF15, RF16 | O Organizador cadastra temas e rubrica | O Comitê Científico é o responsável (BE-S5-08). O Organizador também pode, como exceção administrativa | Atualizar o texto dos requisitos | pendente |
| <a id="d06"></a>D06 | RF16, RF48, RN10 | Critérios mínimos da rubrica | Inovação, Impacto, Viabilidade técnica e Aderência ao tema, nas duas fases. A lista oficial não foi localizada | Aprovar a lista e dizer se o projeto final usa a mesma | pendente |
| <a id="d11"></a>D11 | RF26, RN08 | RF26: proposta enviada não pode ser editada. RN08: reenvio com histórico até o prazo | A versão enviada não muda. Até o prazo, e antes da distribuição, o líder envia uma nova versão, com novo protocolo | Ajustar o RF26 para citar a RN08 | pendente |
| <a id="d12"></a>D12 | RF29, RF31, RF47, Q07 | Quantidade de avaliadores e forma de consolidar | 2 ou 3 por proposta e por projeto, média simples. O Organizador escolhe as aprovadas: não há nota de corte | Confirmar a regra para projetos finais e se haverá nota de corte ou número de vagas | pendente |
| <a id="d13"></a>D13 | RF30, RF48 | Nota calculada pelos pesos | Cada critério é convertido para 0 a 10 e ponderado. Arredonda uma vez, no fim, para 2 casas (metade para cima) | Aprovar a escala e o arredondamento | pendente |
| <a id="d14"></a>D14 | RF33, RF53, Q16 | Avisar os integrantes com o resultado; no RF33, com o parecer | RF33: e-mail diz só se foi aprovada, e o parecer fica na plataforma. RF53: só na plataforma, gravado junto com a homologação, sem estado de envio próprio | Confirmar o parecer fora do e-mail e dizer se o resultado final também sai por e-mail | pendente |

### Treinamento e mentoria

| Item | Requisitos | O que o requisito pede | O que o backend faz | O que decidir | Aprovação |
| --- | --- | --- | --- | --- | --- |
| <a id="d15"></a>D15 | RF35, Q09 | Equipes avisadas quando o treinamento muda | Não há aviso, e a decisão da BE-S7-13 é não fazer. Agenda e materiais existem e são visíveis só às equipes aprovadas | Decisão da BE-S7-13: não fazer o aviso. Reabrir se o grupo mudar de ideia | decisão de escopo de 16/12/2026 em [decisoes-de-escopo](decisoes-de-escopo.md); validação do grupo pendente |
| <a id="d16"></a>D16 | RF36, RF57, Q20 | Presença no treinamento e continuidade dos projetos | Sem código. RF36 fica removido e RF57 foi adiado, conforme a BE-S7-13 | RF36 segue removido e a Fase 4 foi adiada (BE-S7-13). Falta registrar a resposta da Q09 e da Q20 | decisão de escopo de 16/12/2026 em [decisoes-de-escopo](decisoes-de-escopo.md); validação do grupo pendente |
| <a id="d17"></a>D17 | RF39, RN17, Q11 | Quantidade e datas das entregas | O Comitê Científico cadastra os marcos, iguais para todas as equipes. Entrega parcial não pode ser reenviada | Aprovar a quantidade e a regra de reenvio | pendente |
| <a id="d18"></a>D18 | RF40, RF41, RN16, Q24 | O mentor pode ver outras equipes? | Não: só as equipes que acompanha. A lista de status do acompanhamento é provisória, e sessões individuais não existem | Responder a Q24, aprovar a lista de status e dizer se haverá sessões | pendente |
| <a id="d19"></a>D19 | RF43, RN32, Q30 | Canal do chat, retenção e moderação | Chat de texto dentro da plataforma, entre mentor e equipe, sem e-mail. Nada é apagado, o gestor não lê, limite de 2.000 caracteres e 30 mensagens por minuto | Aprovar o canal, os limites, a retenção e quem lê em caso de denúncia | pendente |

### Projeto final e resultado

| Item | Requisitos | O que o requisito pede | O que o backend faz | O que decidir | Aprovação |
| --- | --- | --- | --- | --- | --- |
| <a id="d20"></a>D20 | RF44, RF45, RN19, Q13 | Link do repositório válido e acessível | Só repositórios públicos do GitHub, conferidos no envio e sob demanda | Dizer se repositório privado ou outro serviço é aceito | pendente |
| <a id="d21"></a>D21 | RF47, RN13 | Distribuir só submissões finais válidas | A designação pode ser feita antes da submissão. O avaliador só recebe os arquivos, e só avalia, com uma submissão válida | Aceitar a designação antecipada | pendente |
| <a id="d22"></a>D22 | RF49, RN20, Q07 | Classificar cada projeto em uma trilha | Vale a opção da maioria absoluta dos avaliadores. Sem maioria, o projeto fica pendente e impede a homologação | Aprovar a regra e definir o desempate entre avaliadores | pendente |
| <a id="d23"></a>D23 | RF50, RF51, Q23 | Fórmula da nota final | `(científica × peso + técnica × peso) / 100`. Os pesos são por edição, somam 100, não têm padrão e travam na primeira avaliação | Aprovar a fórmula e os pesos | pendente |
| <a id="d24"></a>D24 | RF50 | Empate por regra configurada; ranking com data e versão dos dados | A ordem do desempate é fixa no código: nota técnica, nota científica, data de envio da proposta. O ranking é calculado na hora; a data e os dados ficam gravados na homologação do resultado final | Aprovar a ordem e aceitar a homologação como registro | pendente |
| <a id="d25"></a>D25 | RF51, RN26 | Nota por critério ou componente | A equipe vê o componente de cada comitê, não a nota por critério, e só depois que o Organizador libera | Confirmar o nível de detalhe | pendente |
| <a id="d26"></a>D26 | RF52, RF56, RN14 | Correção exige novo procedimento de homologação | Homologações e publicação são únicas e imutáveis. Não existe procedimento de correção | Definir se haverá correção e quem a autoriza | pendente |
| <a id="d27"></a>D27 | RF54, RF55, RN21, Q15 | Finalistas, apresentação e prêmios | O Organizador define quantos por trilha, sempre na ordem do ranking. Um prêmio por finalista e um vencedor por prêmio | Responder a Q15 | pendente |

### Fases, comunicação e dados

| Item | Requisitos | O que o requisito pede | O que o backend faz | O que decidir | Aprovação |
| --- | --- | --- | --- | --- | --- |
| <a id="d28"></a>D28 | RF59, RN07 | Estados da edição e quem muda cada um | Fluxo de um passo por vez, com reabertura só das inscrições (veja [Estados](#estados-do-hackathon)). Avançar não exige pré-condição, como o prazo vencido | Aprovar o fluxo, a reabertura e as pré-condições | pendente |
| <a id="d29"></a>D29 | RF60, RF61, Q16 | Envio pelos canais configurados | Comunicados e lembretes só na plataforma. E-mail exigiria consentimento por usuário, que não existe | Dizer se comunicados e lembretes saem por e-mail | pendente |
| <a id="d30"></a>D30 | RF62 | Comunicado pode ser desativado sem apagar o histórico | Depois de publicado, não muda nem sai do ar: a correção é um novo comunicado. Antes de publicar, pode ser cancelado | Aceitar a correção por novo comunicado ou criar a desativação | pendente |
| <a id="d31"></a>D31 | RF63, RNF17 | Exportar inscritos e avaliações | Avaliações por proposta, sem identificar o avaliador. Inscritos com nome e e-mail | Confirmar o e-mail no arquivo e o nível de detalhe das avaliações | pendente |
| <a id="d32"></a>D32 | RN15, RN18, RN23 | — | O texto destas regras não foi localizado, e o documento oficial não estava acessível | Conferir as três no documento oficial e atualizar a matriz | pendente |
| <a id="d33"></a>D33 | RNF17, RNF18 | Retenção e exclusão de dados pessoais | A pessoa consulta os dados e abre solicitações. Nada é apagado, e a trilha de auditoria não tem prazo | Definir prazos e quem executa a exclusão | pendente |

## Proposta de critérios de aceite

Pontos para fechar com cada grupo. São uma proposta: ainda não foram acordados.

### Squad 1 e professor

- [ ] Cada item acima tem aprovação, com responsável, data e link, ou virou tarefa.
- [ ] Os critérios de RF25, RF37 a RF42 e RF54 a RF56 estão escritos nos cards.
- [ ] RF09, RF26, RF35 e RF62 têm o texto confirmado ou ajustado.
- [ ] RN15, RN18 e RN23 foram conferidas no documento oficial.
- [ ] RF64 está dentro ou fora do escopo, por decisão registrada.

### Frontend

- [ ] O cadastro de Comitê Técnico e Comitê Científico permite deixar a senha em branco e informa que o convite vai por e-mail.
- [ ] `/redefinir-senha` atende também o primeiro acesso do comitê.
- [ ] A central trata `INSCRICAO` com `dados.evento` igual a `COMPROVANTE_APROVADO` ou `COMPROVANTE_RECUSADO`, e leva à página do comprovante.
- [ ] Conta pendente com comprovante recusado consegue ver o motivo e enviar outro.
- [ ] A tela de auditoria aceita o fluxo `USUARIO`.
- [ ] RNF01 a RNF04 e RNF06 têm evidência de conferência na interface.

### Testes

- [ ] Todo RF `implementado` tem arquivo de teste na matriz (conferido por `tests/test_matriz_requisitos.py`).
- [ ] A suíte do CI passa sem falhas esperadas (`xfail`).
- [ ] Um roteiro de ponta a ponta percorre uma edição inteira com as três categorias de equipe (BE-S7-12).
- [ ] RNF08 e RNF09 têm teste de carga depois de respondida a Q19.

## Como manter

Mudou uma rota, um arquivo ou uma regra: atualize a linha do requisito na [matriz](matriz-de-requisitos.md). Divergência nova recebe o próximo número. Item resolvido continua na tabela, com a aprovação preenchida.

---

[← Voltar ao README](../README.md)
