"""Nomes precisam ter ao menos uma letra e os textos livres têm tamanho máximo."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.auth import OrganizacaoDados
from app.schemas.avaliacao import AvaliacaoRascunho
from app.schemas.convite import ConviteEnvio
from app.schemas.equipe import EquipeUpdate, IntegranteIndicado
from app.schemas.hackathon import HackathonCreate, HackathonUpdate
from app.schemas.submissao import SubmissaoUpdate
from app.validations.texto import MENSAGEM_SEM_LETRA

SEM_LETRA = ["12345", "  2026  ", "!!!", "123-456"]


@pytest.mark.parametrize("valor", SEM_LETRA)
def test_nome_sem_letra_e_recusado(valor):
    casos = [
        lambda: HackathonCreate(nome=valor),
        lambda: HackathonUpdate(nome=valor),
        lambda: OrganizacaoDados(nome=valor, tipo="EMPRESA"),
        lambda: IntegranteIndicado(nome=valor, email="maria@example.com"),
        lambda: ConviteEnvio(nome=valor, email="maria@example.com"),
        lambda: EquipeUpdate(nome=valor),
    ]
    for criar in casos:
        with pytest.raises(ValidationError, match="pelo menos uma letra"):
            criar()


@pytest.mark.parametrize("valor", ["Hackathon 2026", "Equipe 7", "Açaí Valley", "José"])
def test_nome_com_letra_e_numero_e_aceito(valor):
    assert HackathonCreate(nome=f"  {valor} ").nome == valor
    assert EquipeUpdate(nome=valor).nome == valor


def test_nome_respeita_tamanho_maximo():
    with pytest.raises(ValidationError):
        HackathonCreate(nome="a" * 256)
    assert HackathonCreate(nome="a" * 255).nome == "a" * 255


def test_nome_opcional_continua_opcional():
    assert HackathonCreate().nome is None
    assert EquipeUpdate().nome is None


def test_mensagem_explica_a_regra():
    assert "letra" in MENSAGEM_SEM_LETRA


def test_textos_livres_tem_limite():
    with pytest.raises(ValidationError):
        SubmissaoUpdate(descricao="a" * 10001)
    with pytest.raises(ValidationError):
        AvaliacaoRascunho(parecer="a" * 5001)
    assert SubmissaoUpdate(descricao="a" * 10000, tema_id=uuid4()).descricao
