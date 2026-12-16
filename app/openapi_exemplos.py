"""Exemplos de corpo para o Swagger dos schemas que ainda não os trazem nos campos.

Cada exemplo é validado pelo próprio schema em `tests/test_contrato_openapi.py`, então não
fica desatualizado em silêncio. Um exemplo escrito no próprio schema (`Field(examples=...)` ou
`json_schema_extra`) tem prioridade sobre este.
"""

from typing import Any

from app.schemas.atribuicao_mentor import AtribuicaoCreate, AtribuicaoEncerrar, AtribuicaoSubstituir
from app.schemas.avaliacao import AvaliacaoRascunho
from app.schemas.cadastro_convite import ConviteCadastroConsulta
from app.schemas.comunicado import ComunicadoAgendar, ComunicadoAtualizar, ComunicadoCriar
from app.schemas.conteudo import (
    ApoiadorUpdate,
    FaqOrdem,
    FaqUpdate,
    FaseUpdate,
    SessaoUpdate,
    TermoRascunhoUpdate,
)
from app.schemas.dados_pessoais import RespostaSolicitacaoCreate, SolicitacaoDadosCreate
from app.schemas.designacao_projeto_final import SubstituicaoAvaliadorTecnicoCreate
from app.schemas.equipe import ComposicaoUpdate
from app.schemas.fase import ProrrogacaoCreate, TransicaoCreate
from app.schemas.finalista import SelecaoFinalistasCreate
from app.schemas.hackathon import HackathonUpdate
from app.schemas.mentor import (
    ConviteMentorCreate,
    ConviteMentorRequest,
    MentorAtivacao,
    MentorCreate,
    MentorReativacao,
    MentorUpdate,
)
from app.schemas.nota_final import VisibilidadeNotaFinalUpdate
from app.schemas.organizacao import OrganizacaoUpdate
from app.schemas.perfil import (
    ConfirmarEmailRequest,
    PerfilUpdate,
    RedefinirSenhaRequest,
    TrocaSenhaRequest,
    UsuarioAdminUpdate,
)
from app.schemas.premiacao import (
    AprovacaoPremiacaoCreate,
    AtribuicaoPremioCreate,
    PremioCreate,
    PremioUpdate,
)

_ID_A = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
_ID_B = "7c9e6679-7425-40de-944b-e07fc1f90ae7"
_TOKEN = "dGVzdGUtZG8tdG9rZW4tcmVjZWJpZG8tcG9yLWUtbWFpbC0wMDEyMw"  # 43 caracteres, como o real

EXEMPLOS: dict[type, dict[str, Any]] = {
    ConfirmarEmailRequest: {"token": _TOKEN},
    ConviteCadastroConsulta: {"token": _TOKEN},
    RedefinirSenhaRequest: {"token": _TOKEN, "senha_nova": "segredo123"},
    PerfilUpdate: {"nome": "Maria Souza", "instituicao": "UFPA", "curso": "Ciência da Computação"},
    TrocaSenhaRequest: {"senha_atual": "segredo123", "senha_nova": "novoSegredo456"},
    UsuarioAdminUpdate: {"nome": "Maria Souza", "papel": "COMITE_TECNICO"},
    AtribuicaoCreate: {"mentor_id": _ID_A, "motivo": "Experiência na trilha da equipe"},
    AtribuicaoSubstituir: {
        "mentor_id": _ID_B,
        "motivo": "O mentor anterior ficou indisponível",
        "atribuicao_atual_id": _ID_A,
    },
    AtribuicaoEncerrar: {"atribuicao_atual_id": _ID_A, "motivo": "Equipe desclassificada"},
    ComunicadoCriar: {
        "titulo": "Prorrogação do prazo de propostas",
        "corpo": "O prazo de envio das propostas foi prorrogado em dois dias.",
        "segmento": {"papeis": ["PARTICIPANTE"]},
        "canais": ["PLATAFORMA"],
    },
    ComunicadoAtualizar: {"titulo": "Prorrogação do prazo de propostas (atualizado)"},
    ComunicadoAgendar: {"agendado_para": "2030-01-15T12:00:00Z"},
    MentorCreate: {
        "nome": "Carlos Lima",
        "empresa_parceira": "Empresa Parceira",
        "area_atuacao": "Inteligência artificial",
        "email": "carlos@empresa.com",
        "max_equipes": 3,
        "hackathon_id": _ID_A,
    },
    MentorUpdate: {"max_equipes": 4, "area_atuacao": "Ciência de dados"},
    ConviteMentorCreate: {"hackathon_id": _ID_A},
    MentorReativacao: {"hackathon_id": _ID_A},
    ConviteMentorRequest: {"token": _TOKEN, "hackathon_id": _ID_A},
    MentorAtivacao: {
        "token": _TOKEN,
        "hackathon_id": _ID_A,
        "nome": "Carlos Lima",
        "empresa_parceira": "Empresa Parceira",
        "area_atuacao": "Inteligência artificial",
        "senha": "segredo123",
        "termos_ids": [_ID_A, _ID_B],
    },
    OrganizacaoUpdate: {"nome": "Universidade Federal do Pará", "site": "https://ufpa.br"},
    HackathonUpdate: {"local": "Auditório central", "descricao": "Maratona de inovação"},
    TransicaoCreate: {"status_destino": "INSCRICOES_ENCERRADAS"},
    ProrrogacaoCreate: {
        "novo_fim": "2030-01-20T23:59:00Z",
        "justificativa": "Instabilidade na plataforma durante o último dia",
    },
    ApoiadorUpdate: {"nome": "Empresa Apoiadora", "publicado": True},
    FaqOrdem: {"ids": [_ID_A, _ID_B]},
    FaqUpdate: {"resposta": "As equipes têm de 3 a 5 integrantes.", "publicado": True},
    FaseUpdate: {"nome": "Inscrições", "inicio": "2030-01-01T00:00:00Z"},
    TermoRascunhoUpdate: {"titulo": "Regulamento", "conteudo": "Texto do regulamento."},
    SessaoUpdate: {"titulo": "Abertura do treinamento", "link_url": "https://meet.example.com/abc"},
    ComposicaoUpdate: {
        "categoria": "ESTUDANTES",
        "integrantes": [{"nome": "Ana Costa", "email": "ana@ufpa.br"}],
    },
    AvaliacaoRascunho: {
        "notas": [{"criterio_id": _ID_A, "nota": 8.5}],
        "parecer": "Proposta clara e viável.",
        "recomendacao": "APROVACAO",
    },
    SubstituicaoAvaliadorTecnicoCreate: {
        "substituto_id": _ID_B,
        "motivo": "O avaliador declarou conflito de interesse",
    },
    VisibilidadeNotaFinalUpdate: {"visivel_para_equipes": True},
    SolicitacaoDadosCreate: {"hackathon_id": _ID_A, "tipo": "ACESSO"},
    RespostaSolicitacaoCreate: {"resposta": "Seus dados foram enviados ao e-mail cadastrado."},
    SelecaoFinalistasCreate: {
        "trilhas": [
            {
                "codigo": "SAUDE",
                "quantidade": 1,
                "apresentacoes": [
                    {
                        "submissao_id": _ID_A,
                        "apresentacao_em": "2030-02-10T14:00:00Z",
                        "local_ou_link": "Auditório 1",
                        "formato": "PRESENCIAL",
                    }
                ],
            }
        ]
    },
    PremioCreate: {"trilha_codigo": "SAUDE", "nome": "1º lugar", "valor": "5000.00"},
    PremioUpdate: {"nome": "1º lugar (atualizado)", "valor": "6000.00"},
    AtribuicaoPremioCreate: {"finalista_id": _ID_A},
    AprovacaoPremiacaoCreate: {"observacao": "Premiação conferida pela organização."},
}


def aplicar(schema_openapi: dict[str, Any]) -> dict[str, Any]:
    """Põe o exemplo nos schemas do OpenAPI que não têm um, sem sobrescrever o que já existe."""
    schemas = schema_openapi.get("components", {}).get("schemas", {})
    for modelo, exemplo in EXEMPLOS.items():
        for nome in (modelo.__name__, f"{modelo.__name__}-Input"):
            destino = schemas.get(nome)
            if destino is not None and "example" not in destino and "examples" not in destino:
                destino["example"] = exemplo
    return schema_openapi
