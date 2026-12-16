import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.const.enums import EstadoComunicado, SituacaoEquipe

# Qualquer coisa que abra uma marcação HTML (`<a`, `</p`, `<!--`, `<?`). `a < b` continua válido.
_HTML = re.compile(r"<\s*[/!?]?\s*[A-Za-z!?-]")
_CONTROLE_TITULO = re.compile(r"[\x00-\x1f\x7f]")
_CONTROLE_CORPO = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

TITULO_MAX = 150
CORPO_MAX = 5000
LISTA_MAX = 100


# Não ficam em `app/const/enums.py`: aquele módulo só tem enums que existem como tipo no banco.
class CanalComunicado(StrEnum):
    """Só a plataforma. E-mail de comunicado aguarda decisão do grupo (BE-S7-07)."""

    PLATAFORMA = "PLATAFORMA"
    EMAIL = "EMAIL"


class EtapaFunil(StrEnum):
    """Etapa da equipe no funil da edição, derivada dos dados (segmento por 'fase')."""

    INSCRICAO_CONCLUIDA = "INSCRICAO_CONCLUIDA"
    HOMOLOGADA = "HOMOLOGADA"
    PROPOSTA_ENVIADA = "PROPOSTA_ENVIADA"
    PROPOSTA_APROVADA = "PROPOSTA_APROVADA"
    FINALISTA = "FINALISTA"


class PapelSegmento(StrEnum):
    """Perfis que um comunicado pode alcançar. Organizador e DEV não são destinatários."""

    PARTICIPANTE = "PARTICIPANTE"
    MENTOR = "MENTOR"
    COMITE_TECNICO = "COMITE_TECNICO"
    COMITE_CIENTIFICO = "COMITE_CIENTIFICO"


def _texto(valor: str, controle: re.Pattern, campo: str) -> str:
    valor = valor.strip()
    if not valor:
        raise ValueError(f"{campo} é obrigatório.")
    if controle.search(valor):
        raise ValueError(f"{campo} tem caracteres de controle.")
    if _HTML.search(valor):
        raise ValueError(f"{campo} é texto simples: HTML não é aceito.")
    return valor


class Segmento(BaseModel):
    """Quem recebe. Campos combinam com E; os valores dentro de um campo, com OU. Vazio (`{}`)
    é a edição inteira. Os filtros de equipe (situação, etapa, tema, trilha e equipes) só valem
    para PARTICIPANTE; combiná-los com outro perfil é erro."""

    model_config = ConfigDict(extra="forbid")

    papeis: list[PapelSegmento] | None = Field(default=None, min_length=1, max_length=4)
    situacao_equipe: list[SituacaoEquipe] | None = Field(default=None, min_length=1, max_length=4)
    etapa: list[EtapaFunil] | None = Field(
        default=None, min_length=1, max_length=5, description="Etapa no funil, derivada dos dados"
    )
    tema_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=LISTA_MAX)
    trilha_codigos: list[Annotated[str, Field(min_length=1, max_length=100)]] | None = Field(
        default=None, min_length=1, max_length=LISTA_MAX
    )
    equipe_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=LISTA_MAX)

    @model_validator(mode="after")
    def _filtros_de_equipe_so_para_participantes(self) -> Self:
        de_equipe = any(
            valor is not None
            for valor in (
                self.situacao_equipe,
                self.etapa,
                self.tema_ids,
                self.trilha_codigos,
                self.equipe_ids,
            )
        )
        if (
            de_equipe
            and self.papeis is not None
            and set(self.papeis) != {PapelSegmento.PARTICIPANTE}
        ):
            raise ValueError("Filtros de equipe só valem para o perfil PARTICIPANTE.")
        return self

    @property
    def filtros_de_equipe(self) -> bool:
        return any(
            valor is not None
            for valor in (
                self.situacao_equipe,
                self.etapa,
                self.tema_ids,
                self.trilha_codigos,
                self.equipe_ids,
            )
        )

    def chaves(self) -> list[str]:
        """Só os nomes dos filtros usados (vão para a auditoria, sem os valores)."""
        return sorted(self.model_dump(exclude_none=True))


class _Conteudo(BaseModel):
    @field_validator("titulo", check_fields=False)
    @classmethod
    def _titulo(cls, valor: str | None) -> str | None:
        return None if valor is None else _texto(valor, _CONTROLE_TITULO, "O título")

    @field_validator("corpo", check_fields=False)
    @classmethod
    def _corpo(cls, valor: str | None) -> str | None:
        return None if valor is None else _texto(valor, _CONTROLE_CORPO, "O corpo")

    @field_validator("canais", check_fields=False)
    @classmethod
    def _canais(cls, valor: list[CanalComunicado] | None) -> list[CanalComunicado] | None:
        if valor is None:
            return None
        if valor != [CanalComunicado.PLATAFORMA]:
            raise ValueError(
                "Só o canal PLATAFORMA é aceito: o e-mail de comunicados aguarda decisão do grupo."
            )
        return valor


class ComunicadoCriar(_Conteudo):
    titulo: str = Field(max_length=TITULO_MAX)
    corpo: str = Field(
        max_length=CORPO_MAX, description="Texto simples. O frontend deve escapar ao exibir."
    )
    segmento: Segmento = Field(default_factory=Segmento)
    canais: list[CanalComunicado] = Field(default_factory=lambda: [CanalComunicado.PLATAFORMA])
    corrige_comunicado_id: UUID | None = Field(
        default=None, description="Comunicado PUBLICADO da mesma edição que este corrige"
    )


class ComunicadoAtualizar(_Conteudo):
    """Só rascunho. Campos omitidos não mudam."""

    model_config = ConfigDict(extra="forbid")

    titulo: str | None = Field(default=None, max_length=TITULO_MAX)
    corpo: str | None = Field(default=None, max_length=CORPO_MAX)
    segmento: Segmento | None = None
    canais: list[CanalComunicado] | None = None


class ComunicadoAgendar(BaseModel):
    agendado_para: datetime = Field(description="Instante futuro, com fuso (guardado em UTC)")

    @field_validator("agendado_para")
    @classmethod
    def _com_fuso(cls, valor: datetime) -> datetime:
        if valor.tzinfo is None:
            raise ValueError("Informe a data com fuso horário (ex.: 2030-06-10T15:00:00-03:00).")
        return valor


class ComunicadoResponse(BaseModel):
    """Nunca traz destinatários, só a contagem."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hackathon_id: UUID
    titulo: str
    corpo: str
    segmento: dict
    canais: list[str]
    estado: EstadoComunicado
    criado_por: UUID
    criado_em: datetime
    agendado_para: datetime | None
    agendado_por: UUID | None
    publicado_em: datetime | None
    publicado_por: UUID | None = Field(description="Nulo quando publicou o agendador")
    cancelado_em: datetime | None
    cancelado_por: UUID | None = Field(description="Nulo quando a plataforma cancelou")
    total_destinatarios: int | None = Field(description="Fixado na primeira tentativa de publicar")
    corrige_comunicado_id: UUID | None
    entregues: int | None = Field(
        default=None, description="Avisos já criados na central (só no detalhe)"
    )


class DestinatarioResponse(BaseModel):
    """Só identificador e nome: nunca e-mail."""

    usuario_id: UUID
    nome: str | None
