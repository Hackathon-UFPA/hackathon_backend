"""Testes das validações e do fluxo de submissão final da mentoria (BE-S6-07)."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException
from pypdf import PdfWriter

from app.services import mentoria as servico_mentoria
from app.validations import submissao_final as validacao
from tests.conftest import limpar_versoes_finais
from tests.test_atribuicoes_mentor import headers, s
from tests.test_painel_mentor import calendario

__all__ = ["s", "calendario"]  # fixtures reaproveitadas de outros módulos


def executar(coro):
    """Executa funções assíncronas sem depender de pytest-asyncio."""
    return asyncio.run(coro)


def fluxo_bytes(blocos):
    async def gerar():
        for bloco in blocos:
            yield bloco

    return gerar()


def criar_pdf(*, pagina=True, senha=None) -> bytes:
    escritor = PdfWriter()
    if pagina:
        escritor.add_blank_page(width=100, height=100)
    if senha:
        escritor.encrypt(senha)
    buffer = BytesIO()
    escritor.write(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Validação e normalização do endereço do repositório
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        (
            "https://github.com/OctoCat/Hackathon",
            "https://github.com/OctoCat/Hackathon",
        ),
        (
            "  https://github.com/ufpa/projeto.git/ \n",
            "https://github.com/ufpa/projeto",
        ),
        (
            "https://github.com/user/repo/",
            "https://github.com/user/repo",
        ),
    ],
)
def test_normaliza_url_de_repositorio(entrada, esperado):
    assert validacao.normalizar_repositorio(entrada) == esperado


@pytest.mark.unit
@pytest.mark.parametrize(
    "entrada",
    [
        "http://github.com/ufpa/projeto",
        "https://gitlab.com/ufpa/projeto",
        "https://github.com.evil.example/ufpa/projeto",
        "https://github.com/ufpa",
        "https://github.com/ufpa/projeto/tree/main",
        "https://github.com/ufpa/projeto/issues",
        "https://github.com/ufpa/projeto?tab=readme",
        "https://github.com/ufpa/projeto#readme",
        "https://github.com:443/ufpa/projeto",
        "https://usuario:senha@github.com/ufpa/projeto",
        "https://github.com/ufpa/.git",
        "https://github.com/ufpa/..git",
        "",
    ],
)
def test_recusa_url_que_nao_identifica_diretamente_um_repositorio(entrada):
    with pytest.raises(ValueError, match="endereço HTTPS de um repositório GitHub"):
        validacao.normalizar_repositorio(entrada)


@pytest.mark.unit
def test_limites_de_tamanho_do_dono_e_repositorio():
    dono_no_limite = "a" * 39
    repositorio_no_limite = "b" * 100
    assert (
        validacao.normalizar_repositorio(
            f"https://github.com/{dono_no_limite}/{repositorio_no_limite}"
        )
        == f"https://github.com/{dono_no_limite}/{repositorio_no_limite}"
    )

    with pytest.raises(ValueError):
        validacao.normalizar_repositorio(f"https://github.com/{'a' * 40}/repo")
    with pytest.raises(ValueError):
        validacao.normalizar_repositorio(f"https://github.com/user/{'b' * 101}")


# ---------------------------------------------------------------------------
# Validação remota via API do GitHub (sem rede real nos testes)
# ---------------------------------------------------------------------------


class RespostaGitHubFake:
    def __init__(self, status_code=200, blocos=None):
        self.status_code = status_code
        self.blocos = blocos if blocos is not None else []
        self.is_redirect = 300 <= status_code < 400

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def raise_for_status(self):
        if self.status_code >= 400:
            requisicao = httpx.Request("GET", f"{validacao.API_GITHUB}/repos/owner/repo")
            resposta = httpx.Response(self.status_code, request=requisicao)
            raise httpx.HTTPStatusError(
                "Falha simulada do GitHub", request=requisicao, response=resposta
            )

    async def aiter_bytes(self):
        for bloco in self.blocos:
            yield bloco


class ClienteGitHubFake:
    def __init__(self, resposta, configuracao, erro_entrada=None, **kwargs):
        self.resposta = resposta
        self.configuracao = configuracao
        self.erro_entrada = erro_entrada
        self.configuracao.update(kwargs)

    async def __aenter__(self):
        if self.erro_entrada is not None:
            raise self.erro_entrada
        return self

    async def __aexit__(self, *_):
        return None

    def stream(self, metodo, caminho):
        self.configuracao["requisicao"] = (metodo, caminho)
        return self.resposta


@pytest.fixture
def github_falso(monkeypatch):
    def instalar(*, status_code=200, dados=None, blocos=None, erro_entrada=None):
        if blocos is None:
            corpo = json.dumps(dados if dados is not None else {}).encode()
            blocos = [corpo]
        resposta = RespostaGitHubFake(status_code, blocos)
        configuracao = {}

        def criar_cliente(**kwargs):
            return ClienteGitHubFake(resposta, configuracao, erro_entrada, **kwargs)

        monkeypatch.setattr(validacao.httpx, "AsyncClient", criar_cliente)
        return resposta, configuracao

    return instalar


@pytest.mark.unit
def test_repositorio_publico_e_exato_e_aceito_sem_seguir_redirecionamentos(github_falso):
    resposta, configuracao = github_falso(
        dados={"full_name": "UFPA/Hackathon", "private": False, "disabled": False}
    )

    assert executar(validacao.validar_repositorio("https://github.com/ufpa/hackathon")) is None
    assert resposta.status_code == 200
    assert configuracao["base_url"] == validacao.API_GITHUB
    assert configuracao["follow_redirects"] is False
    assert configuracao["trust_env"] is False
    assert configuracao["timeout"] == 4
    assert configuracao["requisicao"] == ("GET", "/repos/ufpa/hackathon")
    assert configuracao["headers"]["Accept-Encoding"] == "identity"


@pytest.mark.unit
@pytest.mark.parametrize("status_code", [301, 302, 307, 308, 404, 410, 451])
def test_repositorio_inexistente_ou_redirecionado_e_recusado(github_falso, status_code):
    github_falso(status_code=status_code)

    with pytest.raises(HTTPException) as erro:
        executar(validacao.validar_repositorio("https://github.com/ufpa/projeto"))

    assert erro.value.status_code == 422


@pytest.mark.unit
@pytest.mark.parametrize(
    "dados",
    [
        {"full_name": "ufpa/projeto", "private": True, "disabled": False},
        {"full_name": "ufpa/projeto", "private": False, "disabled": True},
        {"full_name": "ufpa/outro-projeto", "private": False, "disabled": False},
        {"full_name": "ufpa/projeto"},
    ],
)
def test_repositorio_privado_desabilitado_ou_com_nome_diferente_e_recusado(github_falso, dados):
    github_falso(dados=dados)

    with pytest.raises(HTTPException) as erro:
        executar(validacao.validar_repositorio("https://github.com/ufpa/projeto"))

    assert erro.value.status_code == 422


@pytest.mark.unit
@pytest.mark.parametrize(
    "blocos",
    [
        [b"{"],
        [b"{}"],
        [json.dumps({"full_name": 123, "private": False}).encode()],
    ],
)
def test_resposta_invalida_do_github_e_tratada_como_falha_temporaria(github_falso, blocos):
    github_falso(blocos=blocos)

    with pytest.raises(HTTPException) as erro:
        executar(validacao.validar_repositorio("https://github.com/ufpa/projeto"))

    assert erro.value.status_code == 503


@pytest.mark.unit
def test_resposta_excessiva_do_github_e_interrompida(github_falso, monkeypatch):
    monkeypatch.setattr(validacao, "LIMITE_RESPOSTA_GITHUB", 8)
    github_falso(blocos=[b"123456", b"789"])

    with pytest.raises(HTTPException) as erro:
        executar(validacao.validar_repositorio("https://github.com/ufpa/projeto"))

    assert erro.value.status_code == 503


@pytest.mark.unit
@pytest.mark.parametrize("status_code", [401, 403, 429, 500, 502])
def test_falha_http_do_github_retorna_503(github_falso, status_code):
    github_falso(status_code=status_code)

    with pytest.raises(HTTPException) as erro:
        executar(validacao.validar_repositorio("https://github.com/ufpa/projeto"))

    assert erro.value.status_code == 503


@pytest.mark.unit
def test_timeout_na_conexao_com_github_retorna_503(github_falso):
    github_falso(erro_entrada=TimeoutError())

    with pytest.raises(HTTPException) as erro:
        executar(validacao.validar_repositorio("https://github.com/ufpa/projeto"))

    assert erro.value.status_code == 503


# ---------------------------------------------------------------------------
# Leitura e validação do PDF enviado
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    "content_type", ["application/octet-stream", "text/pdf", "application/pdfx"]
)
def test_relatorio_exige_content_type_pdf(content_type):
    with pytest.raises(HTTPException) as erro:
        executar(validacao.ler_relatorio_pdf(fluxo_bytes([criar_pdf()]), content_type))

    assert erro.value.status_code == 415


@pytest.mark.unit
def test_relatorio_pdf_valido_e_preservado_byte_a_byte():
    pdf = criar_pdf()
    blocos = [pdf[:17], pdf[17:91], pdf[91:]]

    resultado = executar(
        validacao.ler_relatorio_pdf(fluxo_bytes(blocos), " Application/PDF ; charset=binary ")
    )

    assert resultado == pdf


@pytest.mark.unit
@pytest.mark.parametrize("conteudo", [b"", b"isto nao e um pdf", b"%PDF-1.7\nsem estrutura"])
def test_relatorio_ilegivel_e_recusado(conteudo):
    with pytest.raises(HTTPException) as erro:
        executar(validacao.ler_relatorio_pdf(fluxo_bytes([conteudo]), "application/pdf"))

    assert erro.value.status_code == 422


@pytest.mark.unit
def test_relatorio_pdf_criptografado_e_recusado():
    pdf = criar_pdf(senha="senha-do-arquivo")

    with pytest.raises(HTTPException) as erro:
        executar(validacao.ler_relatorio_pdf(fluxo_bytes([pdf]), "application/pdf"))

    assert erro.value.status_code == 422


@pytest.mark.unit
def test_relatorio_pdf_sem_paginas_e_recusado():
    pdf = criar_pdf(pagina=False)

    with pytest.raises(HTTPException) as erro:
        executar(validacao.ler_relatorio_pdf(fluxo_bytes([pdf]), "application/pdf"))

    assert erro.value.status_code == 422


@pytest.mark.unit
def test_limite_de_bytes_e_cumulativo_e_inclusivo(monkeypatch):
    pdf = criar_pdf()
    monkeypatch.setattr(validacao, "LIMITE_RELATORIO", len(pdf))

    resultado = executar(
        validacao.ler_relatorio_pdf(
            fluxo_bytes([pdf[:10], pdf[10:]]), "application/pdf; charset=binary"
        )
    )
    assert resultado == pdf

    with pytest.raises(HTTPException) as erro:
        executar(
            validacao.ler_relatorio_pdf(fluxo_bytes([pdf[:10], pdf[10:], b"x"]), "application/pdf")
        )
    assert erro.value.status_code == 413


# ---------------------------------------------------------------------------
# Integração da API: upload, regras de negócio, persistência e download
# ---------------------------------------------------------------------------


@pytest.fixture
def cenario_submissao_final(client, s, calendario, sql, usuario_no_banco, monkeypatch):
    equipe_id = s.equipes[0]
    lider = usuario_no_banco(senha=None)
    sql(
        "INSERT INTO membros_equipe(equipe_id,hackathon_id,usuario_id,funcao)"
        " VALUES(:e,:h,:u,'LIDER')",
        e=equipe_id,
        h=s.h,
        u=lider["id"],
    )
    marco_id = calendario.marco("Entrega final", 15, tipo="FINAL")
    validar_repositorio = AsyncMock()
    monkeypatch.setattr(servico_mentoria, "validar_repositorio", validar_repositorio)

    cenario = SimpleNamespace(
        equipe_id=equipe_id,
        equipe_reprovada_id=s.equipes[2],
        lider=lider,
        hackathon_id=s.h,
        marco_id=marco_id,
        pdf=criar_pdf(),
        validar_repositorio=validar_repositorio,
    )
    yield cenario
    # A submissão referencia a entrega; remova-a antes do teardown do calendário.
    limpar_versoes_finais(s.h)
    sql("DELETE FROM submissoes_finais WHERE hackathon_id=:h", h=s.h)


def enviar_submissao(
    client, cenario, *, equipe_id=None, arquivo=None, content_type="application/pdf"
):
    return client.post(
        f"/equipes/{equipe_id or cenario.equipe_id}/mentoria/submissao-final",
        params={"repositorio_url": "https://github.com/ufpa/hackathon.git"},
        headers=headers(cenario.lider) | {"Content-Type": content_type},
        content=cenario.pdf if arquivo is None else arquivo,
    )


def test_api_registra_submissao_final_e_persiste_artefatos(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final

    resposta = enviar_submissao(client, cenario)

    assert resposta.status_code == 201, resposta.text
    dados = resposta.json()
    assert dados["repositorio"]["url"] == "https://github.com/ufpa/hackathon"
    assert dados["relatorio"]["tipo"] == "application/pdf"
    assert dados["relatorio"]["tamanho_bytes"] == len(cenario.pdf)
    assert dados["equipe_id"] == str(cenario.equipe_id)
    assert dados["hackathon_id"] == str(cenario.hackathon_id)
    assert dados["marco_id"] == str(cenario.marco_id)
    assert dados["enviado_por"] == str(cenario.lider["id"])
    assert dados["relatorio"]["url"] == (
        f"/equipes/{cenario.equipe_id}/mentoria/submissao-final/versoes/{dados['versao_id']}/relatorio"
    )
    cenario.validar_repositorio.assert_awaited_once_with("https://github.com/ufpa/hackathon")

    [linha] = sql(
        "SELECT repositorio_url, relatorio_tamanho_bytes, octet_length(relatorio_pdf) AS bytes"
        " FROM versoes_submissao_final WHERE id=:v",
        v=dados["versao_id"],
    )
    assert linha["repositorio_url"] == "https://github.com/ufpa/hackathon"
    assert linha["relatorio_tamanho_bytes"] == len(cenario.pdf)
    assert linha["bytes"] == len(cenario.pdf)


def test_api_impede_uma_segunda_submissao_final(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final
    primeira = enviar_submissao(client, cenario)
    segunda = enviar_submissao(client, cenario)

    assert primeira.status_code == 201, primeira.text
    assert segunda.status_code == 409, segunda.text
    assert (
        len(sql("SELECT entrega_id FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id))
        == 1
    )
    cenario.validar_repositorio.assert_awaited_once()


def test_envios_concorrentes_nao_criam_duas_submissoes_finais(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final
    barreira = Barrier(2)

    def disparar():
        barreira.wait(timeout=10)
        return enviar_submissao(client, cenario)

    with ThreadPoolExecutor(max_workers=2) as pool:
        respostas = list(pool.map(lambda _: disparar(), range(2)))

    assert sorted(resposta.status_code for resposta in respostas) == [201, 409]
    assert (
        len(sql("SELECT entrega_id FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id))
        == 1
    )
    cenario.validar_repositorio.assert_awaited_once()


def test_api_nao_persiste_pdf_ilegivel_nem_consulta_github(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final

    resposta = enviar_submissao(client, cenario, arquivo="arquivo inválido".encode())

    assert resposta.status_code == 422, resposta.text
    assert sql("SELECT 1 FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id) == []
    assert sql("SELECT 1 FROM entregas_mentoria WHERE equipe_id=:e", e=cenario.equipe_id) == []
    cenario.validar_repositorio.assert_not_awaited()


def test_api_recusa_content_type_incorreto_sem_gravar(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final

    resposta = enviar_submissao(client, cenario, content_type="application/octet-stream")

    assert resposta.status_code == 415, resposta.text
    assert sql("SELECT 1 FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id) == []
    assert cenario.validar_repositorio.await_count == 0


def test_api_recusa_url_que_nao_e_de_repositorio_direto(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final
    resposta = client.post(
        f"/equipes/{cenario.equipe_id}/mentoria/submissao-final",
        params={"repositorio_url": "https://github.com/ufpa/projeto/tree/main"},
        headers=headers(cenario.lider) | {"Content-Type": "application/pdf"},
        content=cenario.pdf,
    )

    assert resposta.status_code == 422, resposta.text
    assert sql("SELECT 1 FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id) == []
    cenario.validar_repositorio.assert_not_awaited()


def test_api_exige_marco_final_configurado(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final
    sql("DELETE FROM marcos_mentoria WHERE id=:m", m=cenario.marco_id)

    resposta = enviar_submissao(client, cenario)

    assert resposta.status_code == 404, resposta.text
    assert sql("SELECT 1 FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id) == []
    cenario.validar_repositorio.assert_not_awaited()


def test_api_recusa_envio_apos_o_prazo_do_marco(client, cenario_submissao_final, sql):
    cenario = cenario_submissao_final
    sql(
        "UPDATE marcos_mentoria SET data_limite=now() - interval '1 second' WHERE id=:m",
        m=cenario.marco_id,
    )

    resposta = enviar_submissao(client, cenario)

    assert resposta.status_code == 409, resposta.text
    assert sql("SELECT 1 FROM submissoes_finais WHERE equipe_id=:e", e=cenario.equipe_id) == []
    cenario.validar_repositorio.assert_not_awaited()


def test_api_exige_que_o_autor_seja_lider_da_equipe(
    client, cenario_submissao_final, usuario_no_banco
):
    cenario = cenario_submissao_final
    outro_usuario = usuario_no_banco(senha=None)
    resposta = client.post(
        f"/equipes/{cenario.equipe_id}/mentoria/submissao-final",
        params={"repositorio_url": "https://github.com/ufpa/hackathon"},
        headers=headers(outro_usuario) | {"Content-Type": "application/pdf"},
        content=cenario.pdf,
    )

    assert resposta.status_code == 403, resposta.text
    cenario.validar_repositorio.assert_not_awaited()


def test_api_nao_aceita_equipe_com_proposta_reprovada(
    client, cenario_submissao_final, usuario_no_banco, sql
):
    cenario = cenario_submissao_final
    equipe_reprovada = cenario.equipe_reprovada_id
    lider_reprovada = usuario_no_banco(senha=None)
    sql(
        "INSERT INTO membros_equipe(equipe_id,hackathon_id,usuario_id,funcao)"
        " VALUES(:e,:h,:u,'LIDER')",
        e=equipe_reprovada,
        h=cenario.hackathon_id,
        u=lider_reprovada["id"],
    )
    resposta = client.post(
        f"/equipes/{equipe_reprovada}/mentoria/submissao-final",
        params={"repositorio_url": "https://github.com/ufpa/hackathon"},
        headers=headers(lider_reprovada) | {"Content-Type": "application/pdf"},
        content=cenario.pdf,
    )

    assert resposta.status_code == 409, resposta.text
    assert sql("SELECT 1 FROM submissoes_finais WHERE equipe_id=:e", e=equipe_reprovada) == []
    cenario.validar_repositorio.assert_not_awaited()


def test_api_download_de_relatorio_exige_acesso_e_retorna_cabecalhos_privados(
    client, cenario_submissao_final, usuario_no_banco
):
    cenario = cenario_submissao_final
    envio = enviar_submissao(client, cenario)
    assert envio.status_code == 201, envio.text

    metadata_url = f"/equipes/{cenario.equipe_id}/mentoria/submissao-final"
    metadata = client.get(metadata_url, headers=headers(cenario.lider))
    url = metadata_url + "/relatorio"
    download = client.get(url, headers=headers(cenario.lider))
    visitante = usuario_no_banco(senha=None)
    negado = client.get(url, headers=headers(visitante))

    assert metadata.status_code == 200, metadata.text
    assert metadata.json()["relatorio"]["tamanho_bytes"] == len(cenario.pdf)
    assert download.status_code == 200
    assert download.content == cenario.pdf
    assert download.headers["content-type"].startswith("application/pdf")
    assert download.headers["content-disposition"] == 'attachment; filename="relatorio-final.pdf"'
    assert download.headers["cache-control"] == "private, no-store"
    assert download.headers["x-content-type-options"] == "nosniff"
    assert negado.status_code == 403
