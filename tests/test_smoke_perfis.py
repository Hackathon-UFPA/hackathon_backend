"""BE-S7-12 (RF06, RNF01, RNF02, RNF18): smoke tests por perfil e por fase da edição.

Percorre a API como cada perfil, sem montar cenários completos: confere que a identificação, a
autorização por perfil e a leitura de cada fase respondem como o contrato diz, e que nenhuma
consulta sem parâmetros falha com erro de servidor, seja qual for o perfil."""

from types import SimpleNamespace

import pytest

from app.const.enums import PapelUsuario, StatusHackathon
from app.main import app
from app.security.permissoes import (
    PERFIS_QUE_ACOMPANHAM_PAINEL_ADMIN,
    PERFIS_QUE_CONSULTAM_AUDITORIA,
    PERFIS_QUE_EXPORTAM_DADOS,
    PERFIS_QUE_GERENCIAM_EDITAL,
)
from tests.test_convites import com_token

PAPEIS = list(PapelUsuario)
DEV = PapelUsuario.DEV

# Rotas de qualquer conta ativa, sem escolher edição
ROTAS_DA_PROPRIA_CONTA = [
    "/auth/me",
    "/me",
    "/me/notificacoes",
    "/me/dados-pessoais",
    "/me/solicitacoes-dados",
]
# (rota, perfis que entram). O DEV entra em todas.
ROTAS_DA_EDICAO = [
    ("/admin/hackathons/{h}/painel", PERFIS_QUE_ACOMPANHAM_PAINEL_ADMIN),
    ("/admin/hackathons/{h}/fases", PERFIS_QUE_GERENCIAM_EDITAL),
    ("/admin/hackathons/{h}/fases/historico", PERFIS_QUE_GERENCIAM_EDITAL),
    ("/admin/hackathons/{h}/exportacoes", PERFIS_QUE_EXPORTAM_DADOS),
    ("/admin/auditoria", PERFIS_QUE_CONSULTAM_AUDITORIA),
]
ROTAS_PUBLICAS = ["/health", "/publico/hackathons"]


@pytest.fixture
def mundo(sql, usuario_no_banco):
    """Uma organização com uma edição e uma conta de cada perfil."""
    org = sql(
        "INSERT INTO organizacoes(nome, tipo) VALUES ('Org do smoke', 'EMPRESA') RETURNING id"
    )[0]["id"]
    h = sql(
        "INSERT INTO hackathon(nome, status, organizacao_id) VALUES"
        " ('Edição do smoke', 'ATIVO', :o) RETURNING id",
        o=org,
    )[0]["id"]
    contas = {}
    for papel in PAPEIS:
        conta = usuario_no_banco(papel=papel.value, senha=None)
        if papel != PapelUsuario.PARTICIPANTE:
            sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org, u=conta["id"])
        contas[papel] = com_token(conta["id"])
    yield SimpleNamespace(org=org, h=h, contas=contas, sql=sql)
    sql("DELETE FROM hackathon WHERE organizacao_id = :o", o=org)
    sql("UPDATE usuarios SET organizacao_id = NULL WHERE organizacao_id = :o", o=org)
    sql("DELETE FROM organizacoes WHERE id = :o", o=org)


@pytest.mark.parametrize("rota", ROTAS_PUBLICAS)
def test_rotas_publicas_respondem_sem_token(client, rota):
    assert client.get(rota).status_code == 200


@pytest.mark.parametrize("rota", ROTAS_DA_PROPRIA_CONTA)
def test_rotas_da_propria_conta_pedem_token(client, rota):
    assert client.get(rota).status_code == 401


@pytest.mark.parametrize("papel", PAPEIS, ids=lambda p: p.value)
def test_todo_perfil_ativo_consulta_a_propria_conta(client, mundo, papel):
    for rota in ROTAS_DA_PROPRIA_CONTA:
        resposta = client.get(rota, headers=mundo.contas[papel])
        if papel == PapelUsuario.MENTOR and resposta.status_code == 403:
            # Mentor sem perfil concluído e termos aceitos fica pendente (RN33)
            assert "Mentor pendente" in resposta.text, rota
            continue
        assert resposta.status_code == 200, (papel, rota, resposta.text)


@pytest.mark.parametrize("rota,perfis", ROTAS_DA_EDICAO)
def test_rotas_da_edicao_respeitam_o_perfil(client, mundo, rota, perfis):
    caminho = rota.format(h=mundo.h)
    assert client.get(caminho).status_code == 401
    for papel in PAPEIS:
        resposta = client.get(caminho, headers=mundo.contas[papel])
        esperado = 200 if papel in perfis or papel == DEV else 403
        assert resposta.status_code == esperado, (papel, caminho, resposta.text)


def test_organizador_de_outra_organizacao_nao_entra_na_edicao(client, mundo, sql, usuario_no_banco):
    outra = sql(
        "INSERT INTO organizacoes(nome, tipo) VALUES ('Outra org', 'EMPRESA') RETURNING id"
    )[0]["id"]
    intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=outra, u=intruso["id"])
    try:
        for rota, _ in ROTAS_DA_EDICAO:
            if "{h}" in rota:
                resposta = client.get(rota.format(h=mundo.h), headers=com_token(intruso["id"]))
                assert resposta.status_code == 403, rota
    finally:
        sql("UPDATE usuarios SET organizacao_id = NULL WHERE id = :u", u=intruso["id"])
        sql("DELETE FROM organizacoes WHERE id = :o", o=outra)


def _consultas_sem_parametros() -> list[str]:
    caminhos = []
    for caminho, operacoes in app.openapi()["paths"].items():
        if "get" in operacoes and "{" not in caminho and "exportac" not in caminho:
            caminhos.append(caminho)
    return sorted(caminhos)


@pytest.mark.parametrize("papel", PAPEIS, ids=lambda p: p.value)
def test_nenhuma_consulta_sem_parametros_falha_com_erro_de_servidor(client, mundo, papel):
    falhas = []
    for caminho in _consultas_sem_parametros():
        resposta = client.get(caminho, headers=mundo.contas[papel])
        if resposta.status_code >= 500:
            falhas.append((caminho, resposta.status_code))
    assert falhas == []


@pytest.mark.parametrize("status", list(StatusHackathon), ids=lambda s: s.value)
def test_cada_fase_da_edicao_pode_ser_lida_pelo_organizador(client, mundo, status):
    mundo.sql(
        "UPDATE hackathon SET status = CAST(:s AS status_hackathon) WHERE id = :h",
        s=status.value,
        h=mundo.h,
    )
    cabecalho = mundo.contas[PapelUsuario.ORGANIZADOR]
    fases = client.get(f"/admin/hackathons/{mundo.h}/fases", headers=cabecalho)
    painel = client.get(f"/admin/hackathons/{mundo.h}/painel", headers=cabecalho)
    assert fases.status_code == 200, fases.text
    assert fases.json()["status"] == status.value
    assert painel.status_code == 200, painel.text
