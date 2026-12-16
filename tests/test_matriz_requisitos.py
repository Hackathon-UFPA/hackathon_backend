"""BE-S7-14: a matriz de requisitos e o registro de divergências continuam verdadeiros.

Confere a documentação contra o código: requisito faltando, situação inválida, rota que não existe
mais, arquivo renomeado ou divergência citada que não está no registro. Não usa o banco.
"""

import re
from pathlib import Path

import pytest

from app.main import app

pytestmark = pytest.mark.unit

RAIZ = Path(__file__).resolve().parents[1]
MATRIZ = RAIZ / "docs" / "matriz-de-requisitos.md"
DIVERGENCIAS = RAIZ / "docs" / "divergencias-e-decisoes.md"

if not MATRIZ.is_file():
    # O container de desenvolvimento não monta `docs/`; o CI roda com o repositório inteiro
    pytest.skip("docs/ não está disponível neste ambiente", allow_module_level=True)

SITUACOES_RF = {"implementado", "parcial", "pendente", "removido"}
SITUACOES_RN = {"aplicada", "provisória", "sem texto"}
SITUACOES_RNF = {"atendido", "parcial", "não medido", "sem evidência", "frontend"}
SITUACOES_Q = {"aberta", "respondida", "sem registro"}


def linhas(prefixo: str, arquivo: Path = MATRIZ) -> list[list[str]]:
    """Células das linhas de tabela cujo primeiro campo é `prefixo` e dois dígitos."""
    padrao = re.compile(rf"^\| (?:<a id=\"\w+\"></a>)?({prefixo}\d\d) \| (.+) \|$", re.M)
    return [[id_, *resto.split(" | ")] for id_, resto in padrao.findall(arquivo.read_text("utf-8"))]


def esperados(prefixo: str, total: int) -> list[str]:
    return [f"{prefixo}{n:02d}" for n in range(1, total + 1)]


@pytest.mark.parametrize(
    ("prefixo", "total", "situacoes"),
    [
        ("RF", 63, SITUACOES_RF),
        ("RN", 26, SITUACOES_RN),
        ("RNF", 25, SITUACOES_RNF),
        ("Q", 25, SITUACOES_Q),
    ],
)
def test_todo_requisito_aparece_uma_vez_com_situacao_valida(prefixo, total, situacoes):
    encontradas = linhas(prefixo)
    assert [linha[0] for linha in encontradas] == esperados(prefixo, total)
    assert {linha[2] for linha in encontradas} <= situacoes


def test_resumo_bate_com_as_tabelas():
    situacoes = [linha[2] for linha in linhas("RF")]
    texto = MATRIZ.read_text("utf-8")
    for situacao in SITUACOES_RF:
        assert f"| {situacao} | {situacoes.count(situacao)} |" in texto


def test_requisito_com_codigo_tem_evidencia_e_o_sem_codigo_tem_explicacao():
    for rf, _, situacao, rotas, codigo, _, testes, prs, ver in linhas("RF"):
        if situacao in ("implementado", "parcial"):
            assert "—" not in (codigo, testes, prs), rf
            # RF34 é um bloqueio nas rotas de escrita, sem rota própria
            assert rotas != "—" or rf == "RF34", rf
        if situacao != "implementado":
            assert ver != "—", rf


def test_rotas_citadas_existem_na_api():
    existentes = {
        f"{metodo.upper()} {caminho}"
        for caminho, metodos in app.openapi()["paths"].items()
        for metodo in metodos
    }
    citadas = set(
        re.findall(r"`((?:GET|POST|PUT|PATCH|DELETE) /[^`]+)`", "".join(map(str, linhas("RF"))))
    )
    assert len(citadas) > 100
    assert citadas <= existentes, sorted(citadas - existentes)


@pytest.mark.parametrize("arquivo", [MATRIZ, DIVERGENCIAS], ids=lambda a: a.name)
def test_links_relativos_apontam_para_arquivos_que_existem(arquivo):
    links = re.findall(r"\]\((?!https?://|#)([^)#]+)", arquivo.read_text("utf-8"))
    assert links
    quebrados = [link for link in links if not (arquivo.parent / link).resolve().is_file()]
    assert quebrados == []


def test_divergencias_citadas_estao_no_registro_e_todas_tem_aprovacao_preenchida():
    registro = {linha[0]: linha for linha in linhas("D", DIVERGENCIAS)}
    assert sorted(registro) == esperados("D", len(registro))
    ancoras = set(re.findall(r'<a id="(d\d\d)">', DIVERGENCIAS.read_text("utf-8")))
    assert ancoras == {id_.lower() for id_ in registro}
    citadas = set(re.findall(r"divergencias-e-decisoes\.md#(d\d\d)", MATRIZ.read_text("utf-8")))
    assert citadas <= ancoras
    assert all(linha[-1].strip() for linha in registro.values())
