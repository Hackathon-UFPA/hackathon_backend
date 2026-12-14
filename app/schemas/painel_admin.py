"""Contratos do painel administrativo (BE-S7-04, RF58, RF59). Só números e a identificação das
equipes e propostas: sem e-mails, notas, pareceres, comprovantes nem outros dados pessoais."""

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field

from app.const.enums import (
    CategoriaEquipe,
    FaseRubrica,
    PapelUsuario,
    SituacaoEquipe,
    StatusHackathon,
    StatusProposta,
)
from app.schemas.conteudo import DataUtc

# Os valores abaixo são calculados na consulta e não existem no banco, por isso não ficam em
# `app/const/enums.py`, que espelha os tipos do PostgreSQL.


class SituacaoAvaliacaoNoPainel(StrEnum):
    PENDENTE = "PENDENTE"  # designada, sem avaliação iniciada
    RASCUNHO = "RASCUNHO"
    ENVIADA = "ENVIADA"


class PropostaDaEquipe(StrEnum):
    SEM_PROPOSTA = "SEM_PROPOSTA"
    RASCUNHO = "RASCUNHO"
    ENVIADA = "ENVIADA"


class ResultadoDaProposta(StrEnum):
    APROVADA = "APROVADA"
    REPROVADA = "REPROVADA"
    SEM_RESULTADO = "SEM_RESULTADO"  # resultado ainda não homologado


class AndamentoAvaliacao(StrEnum):
    SEM_AVALIADORES = "SEM_AVALIADORES"  # proposta enviada que ainda não foi distribuída
    EM_ANDAMENTO = "EM_ANDAMENTO"  # há avaliador designado sem avaliação enviada
    CONCLUIDA = "CONCLUIDA"  # todos os designados enviaram a avaliação


# --- Resumo da edição ---


class EdicaoNoPainel(BaseModel):
    id: UUID
    nome: str | None
    status: StatusHackathon | None


class ContasDoPerfil(BaseModel):
    ativas: int
    desativadas: int


class UsuariosNoPainel(BaseModel):
    participantes: int = Field(description="Pessoas que integram alguma equipe da edição")
    participantes_com_conta_pendente: int = Field(
        description="Participantes cuja conta aguarda a aprovação do comprovante (RN25)"
    )
    equipe_interna: dict[PapelUsuario, ContasDoPerfil] = Field(
        description="Contas da organização dona da edição, por perfil. Não inclui Participante "
        "nem DEV"
    )


class EquipesNoPainel(BaseModel):
    total: int
    por_situacao: dict[SituacaoEquipe, int]
    por_categoria: dict[CategoriaEquipe, int]


class ContagemDePropostas(BaseModel):
    rascunhos: int
    enviadas: int
    total: int


class TemaNoPainel(ContagemDePropostas):
    tema_id: UUID
    titulo: str
    ativo: bool


class PropostasNoPainel(ContagemDePropostas):
    por_tema: list[TemaNoPainel] = Field(
        description="Todos os temas da edição, mesmo sem proposta, do mais ao menos escolhido"
    )
    sem_tema: ContagemDePropostas


class AvaliacoesDaFase(BaseModel):
    designacoes: int = Field(description="Avaliadores designados, uma linha por avaliador")
    pendentes: int = Field(description="Designações sem avaliação iniciada")
    rascunhos: int
    enviadas: int


class AvaliacoesNoPainel(BaseModel):
    cientifica: AvaliacoesDaFase = Field(description="Fase PROPOSTA, Comitê Científico")
    tecnica: AvaliacoesDaFase = Field(
        description="Fase PROJETO_FINAL, Comitê Técnico. Só as designações vigentes"
    )


class SubmissoesFinaisNoPainel(BaseModel):
    enviadas: int = Field(description="Equipes com ao menos uma versão da submissão final")
    fixadas_para_avaliacao: int = Field(
        description="Submissões cuja versão já foi fixada para a avaliação técnica"
    )


class ResultadoCientificoNoPainel(BaseModel):
    homologado_em: DataUtc
    total_propostas: int
    total_aprovadas: int


class ResultadoFinalNoPainel(BaseModel):
    homologado_em: DataUtc
    total_projetos: int
    total_classificados: int
    total_nao_aprovados: int


class ResultadosNoPainel(BaseModel):
    cientifico: ResultadoCientificoNoPainel | None = Field(
        description="Nulo enquanto o resultado das propostas não foi homologado"
    )
    final: ResultadoFinalNoPainel | None = Field(
        description="Nulo enquanto o resultado final não foi homologado"
    )
    finalistas: int = Field(description="Finalistas selecionados para a apresentação")


class PendenciasNoPainel(BaseModel):
    """Cada número tem uma lista correspondente, citada na descrição do campo."""

    comprovantes_pendentes: int = Field(
        description="Comprovantes de vínculo aguardando conferência"
    )
    equipes_aguardando_homologacao: int = Field(
        description="Lista: `/equipes?situacao=AGUARDANDO_HOMOLOGACAO`"
    )
    propostas_sem_avaliadores: int = Field(
        description="Lista: `/propostas?avaliacao=SEM_AVALIADORES`"
    )
    avaliacoes_cientificas_nao_enviadas: int = Field(
        description="Designações sem avaliação enviada. Lista: `/avaliacoes?fase=PROPOSTA` com "
        "`situacao` PENDENTE ou RASCUNHO"
    )
    avaliacoes_tecnicas_nao_enviadas: int = Field(
        description="Designações sem avaliação enviada. Lista: `/avaliacoes?fase=PROJETO_FINAL` "
        "com `situacao` PENDENTE ou RASCUNHO"
    )
    projetos_finais_sem_submissao: int = Field(
        description="Propostas aprovadas cuja equipe ainda não enviou a submissão final"
    )
    solicitacoes_dados_abertas: int = Field(
        description="Pedidos de acesso ou exclusão de dados pessoais sem resposta (LGPD)"
    )


class PainelAdminResponse(BaseModel):
    edicao: EdicaoNoPainel
    gerado_em: DataUtc
    usuarios: UsuariosNoPainel
    equipes: EquipesNoPainel
    propostas: PropostasNoPainel
    avaliacoes: AvaliacoesNoPainel
    submissoes_finais: SubmissoesFinaisNoPainel
    resultados: ResultadosNoPainel
    pendencias: PendenciasNoPainel


# --- Listas filtráveis ---


class PaginaDoPainel(BaseModel):
    total: int = Field(description="Registros que atendem aos filtros, antes da paginação")
    limite: int
    deslocamento: int


class EquipeNaLista(BaseModel):
    equipe_id: UUID
    nome: str | None
    categoria: CategoriaEquipe
    situacao: SituacaoEquipe
    integrantes: int
    proposta: PropostaDaEquipe
    tema_id: UUID | None
    tema_titulo: str | None
    inscricao_concluida_em: DataUtc | None
    homologada_em: DataUtc | None
    criado_em: DataUtc | None


class EquipesDoPainelResponse(PaginaDoPainel):
    itens: list[EquipeNaLista]


class PropostaNaLista(BaseModel):
    submissao_id: UUID
    equipe_id: UUID
    equipe_nome: str | None
    titulo: str | None
    status: StatusProposta
    tema_id: UUID | None
    tema_titulo: str | None
    enviado_em: DataUtc | None
    atualizado_em: DataUtc | None
    avaliadores_designados: int
    avaliacoes_enviadas: int
    avaliacao: AndamentoAvaliacao | None = Field(
        description="Nulo na proposta sem avaliador que ainda é rascunho"
    )
    resultado: ResultadoDaProposta = Field(
        description="Só a decisão homologada. A nota e os pareceres não saem aqui"
    )


class PropostasDoPainelResponse(PaginaDoPainel):
    itens: list[PropostaNaLista]


class AvaliacaoNaLista(BaseModel):
    """Uma designação e o andamento dela. Não traz nota, parecer nem recomendação."""

    fase: FaseRubrica
    designacao_id: UUID
    submissao_id: UUID
    equipe_id: UUID
    equipe_nome: str | None
    titulo: str | None
    avaliador_id: UUID
    avaliador_nome: str | None
    situacao: SituacaoAvaliacaoNoPainel
    atribuido_em: DataUtc | None
    atualizado_em: DataUtc | None = Field(description="Última alteração da avaliação, se iniciada")


class AvaliacoesDoPainelResponse(PaginaDoPainel):
    itens: list[AvaliacaoNaLista]
