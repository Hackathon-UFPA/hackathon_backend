[← Voltar ao README](../README.md)

# Segurança, dados pessoais e solicitações — BE-S7-09

RNF14 a RNF17, RF01 e RF20. Esta entrega usa autenticação e permissões já existentes. Não cria um segundo aceite de termos e não executa exclusão ou anonimização.

## Dados tratados e acesso do titular

`GET /me/dados-pessoais` exige token válido, inclusive para conta pendente. A resposta contém somente dados ligados ao ID do titular autenticado:

| Grupo | Conteúdo devolvido |
|-------|--------------------|
| Perfil | Campos do contrato `UsuarioResponse`: identificação, contato, papel, organização e dados profissionais ou acadêmicos |
| Equipes | Equipe, edição, função, tipo de integrante e data de entrada |
| Autodeclarações | Vínculo acadêmico ou profissional declarado e respectiva edição |
| Comprovantes | URL do próprio documento, tipo, situação, motivo de recusa e datas |
| Aceites | Versão, título e tipo do termo, edição, ID do aceite e data |

A consulta projeta campos explicitamente. Não inclui `senha_hash`, contadores e bloqueios de login, versão da sessão, tokens, segredos, pareceres, notas, comprovantes nem dados pessoais de outros usuários. Os aceites são lidos da tabela existente `aceites_termos`; versões de termos publicados continuam preservadas pelo fluxo do regulamento.

## Solicitações do titular

| Rota | Acesso | Efeito |
|------|--------|--------|
| `POST /me/solicitacoes-dados` | Titular autenticado | Abre pedido `ACESSO` ou `EXCLUSAO` com `hackathon_id` |
| `GET /me/solicitacoes-dados` | Titular autenticado | Histórico paginado (`limite`, `deslocamento`) |
| `GET /me/solicitacoes-dados/{id}` | Titular autenticado | Uma solicitação e seus eventos |
| `GET /admin/hackathons/{id}/solicitacoes-dados` | Organizador da edição (e DEV) | Fila paginada, com filtro opcional `situacao` |
| `GET /admin/hackathons/{id}/solicitacoes-dados/{id}` | Organizador da edição (e DEV) | Detalhe de um pedido da edição |
| `POST /admin/hackathons/{id}/solicitacoes-dados/{id}/responder` | Organizador da edição (e DEV) | Registra resposta e quem respondeu |

O pedido exige vínculo do titular com a edição: equipe, comprovante, autodeclaração, aceite de termo ou papel interno da organização dona. O `hackathon_id` delimita a organização responsável pelo atendimento. Um Organizador não lê nem responde pedidos de outra edição por meio dessas rotas; o detalhe filtra o ID do pedido e a edição juntos. O titular só consulta pedidos cujo `usuario_id` é o seu. Não há rota para consultar pedidos de terceiros com o token do titular.

O protocolo é `LGPD-` seguido de um UUID em hexadecimal. Um pedido aberto do mesmo tipo, titular e edição retorna o protocolo existente; o índice único parcial também cobre pedidos simultâneos. O ID do titular é preservado antes da gravação para que a busca após um rollback de concorrência não dependa de um objeto ORM expirado. A situação é `ABERTA` ou `RESPONDIDA`. Cada transição grava um evento específico, com data, ator e mensagem; os eventos não aceitam alteração ou remoção no banco. As respostas apresentam as datas em UTC com fuso explícito. A resposta administrativa é texto de até 5.000 caracteres e fica visível ao titular. `RESPONDIDA` significa que houve resposta administrativa, **não** que dados foram apagados.

## Procedimento de atendimento

1. O titular consulta seus dados em `/me/dados-pessoais` e, se precisar de atendimento, abre um pedido na edição com a qual possui vínculo.
2. O Organizador da edição consulta a fila, confere o protocolo e avalia o pedido fora da API, observando as dependências históricas e a política aprovada quando ela existir.
3. O Organizador registra a resposta no endpoint próprio. A solicitação e o evento são gravados na mesma transação. Não coloque na resposta dados privados de terceiros, tokens ou segredos.
4. Para pedidos de exclusão, a resposta deve descrever o encaminhamento ou a pendência de política; nenhum endpoint desta entrega apaga ou anonimiza dados.

## Preparação para retenção e anonimização

As relações atuais têm dependências que impedem apagar uma conta sem romper histórico: `aceites_termos`, equipes e convites, comprovantes, avaliações e designações, homologações, notificações e esta própria trilha de solicitações. O retrato de resultados homologados é imutável. Uma futura execução de retenção precisará classificar cada campo e dependência, definir base e prazo aprovados por quem responde pela política e distinguir remoção de documentos externos, eliminação de identificadores diretos e preservação de fatos históricos. O atendimento deve registrar a decisão aplicada antes de qualquer mudança irreversível. **Nenhuma duração de guarda, prazo legal, regra de apagamento ou automatismo foi presumido aqui.**

## Mecanismos de segurança revisados

- Autenticação: token assinado com segredo obrigatório, expiração, invalidação por `versao_sessao`, hash de senha e bloqueio de login após falhas; recuperação e confirmação de e-mail usam token de uso único.
- Autorização: `/me` usa o ID autenticado; administração usa o Organizador da edição e o isolamento de organização já aplicado nas demais rotas. Contas pendentes podem consultar e solicitar seus dados.
- Consentimento: a API aceita somente versões vigentes do regulamento e do termo de consentimento e mantém o aceite original ao repetir o pedido.
- Uploads e links: comprovantes são URLs externas fornecidas pelo cliente, não arquivos ingeridos pela API; o schema exige HTTPS e extensão PDF ou imagem. Quem confere deve tratar o link como conteúdo externo não confiável. Os links dos termos publicados já usam a validação HTTPS do regulamento.
- Exposição: as novas respostas usam schemas fechados, não serializam models de autenticação e enviam `Cache-Control: no-store`; o cabeçalho também protege as rotas existentes de autenticação e perfil. Os registros de solicitação não retornam e-mail do titular na fila administrativa nem identificam o administrador ao titular.
- Limites: login, redefinição de senha e chat já têm limites próprios; o novo fluxo deduplica pedidos abertos e pagina listagens. Não foi criado um limitador global sem política operacional definida.
- Configuração: `JWT_SECRET` continua obrigatório com ao menos 32 caracteres, e o CORS mantém as origens definidas por `CORS_ORIGINS`. A escolha dos valores de produção permanece a cargo da configuração de deploy.

## Decisões pendentes

- Política de retenção por categoria de dado, incluindo a [trilha de auditoria](auditoria.md), que hoje guarda tudo e mantém o identificador de quem agiu, e tratamento de documentos guardados fora da API.
- Procedimento e responsáveis por uma eventual anonimização ou exclusão, inclusive como preservar aceites, avaliações e resultados oficiais.
- Tratamento de pedidos que envolvam várias organizações ou dados da conta fora de uma edição específica; a API atual atende por edição para manter o isolamento de acesso administrativo.
