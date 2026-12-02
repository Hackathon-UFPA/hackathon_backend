"""BE-S6-11: fórmulas, arredondamento, desempate e trilhas da nota final. Não usa banco."""

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.controllers.nota_final import NotasTecnicas, ProjetoAprovado, TrilhaTecnica
from app.schemas.nota_final import PesosNotaFinalUpdate
from app.services.nota_final import (
    arredondar,
    calcular_nota_final,
    montar_trilhas,
    pontuar_projetos,
)

pytestmark = pytest.mark.unit

D = Decimal
INICIO = datetime(2026, 11, 1, tzinfo=UTC)
IDEIAS = TrilhaTecnica("IDEIAS_INOVADORAS", "Ideias Inovadoras")
PRODUTOS = TrilhaTecnica("PRODUTOS_STARTUPS", "Produtos e Startups")


def projeto(cientifica, *, tema=None, titulo_tema=None, enviado_em=INICIO, id_=None):
    return ProjetoAprovado(
        submissao_id=id_ or uuid4(),
        equipe_id=uuid4(),
        equipe_nome="Equipe",
        titulo="Projeto",
        tema_id=tema,
        tema_titulo=titulo_tema,
        nota_cientifica=D(cientifica),
        enviado_em=enviado_em,
    )


def tecnicas(*notas, designados=None, classificacao=IDEIAS):
    return NotasTecnicas(
        designados=len(notas) if designados is None else designados,
        notas=[D(n) for n in notas],
        classificacao=classificacao,
    )


def montar(projetos, notas, peso_c="40", peso_t="60"):
    return montar_trilhas(pontuar_projetos(projetos, notas, D(peso_c), D(peso_t)))


def posicoes(trilhas):
    return [[p.projeto.submissao_id for p in t.projetos] for t in trilhas]


# --- fórmula e arredondamento ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("cientifica", "tecnica", "peso_c", "peso_t", "esperado"),
    [
        ("8", "6", "50", "50", "7.00"),
        ("9", "5", "40", "60", "6.60"),
        ("10", "0", "100", "0", "10.00"),
        ("10", "0", "0", "100", "0.00"),
        ("7.35", "8.00", "30", "70", "7.81"),  # 7,805 -> HALF_UP sobe
        ("7.34", "8.00", "30", "70", "7.80"),  # 7,802 -> desce
        ("6.67", "6.67", "33.33", "66.67", "6.67"),
    ],
)
def test_nota_final_pondera_e_arredonda_so_no_fim(cientifica, tecnica, peso_c, peso_t, esperado):
    assert calcular_nota_final(D(cientifica), D(tecnica), D(peso_c), D(peso_t)) == D(esperado)


def test_arredondamento_half_up_e_nao_o_bancario():
    # round() do Python usa HALF_EVEN: 0,125 -> 0,12. O padrão do projeto é HALF_UP.
    assert arredondar(D("0.125")) == D("0.13")
    assert arredondar(D("0.135")) == D("0.14")
    assert arredondar(D("7.004")) == D("7.00")


def test_resultado_e_decimal_exato_sem_ruido_de_float():
    nota = calcular_nota_final(D("0.1"), D("0.2"), D("50"), D("50"))
    assert isinstance(nota, Decimal)
    assert nota == D("0.15")


# --- pesos ----------------------------------------------------------------------------------


def test_pesos_validos_somam_cem():
    pesos = PesosNotaFinalUpdate(peso_comite_cientifico=D("33.33"), peso_comite_tecnico=D("66.67"))
    assert pesos.peso_comite_cientifico + pesos.peso_comite_tecnico == 100


@pytest.mark.parametrize(
    ("cientifico", "tecnico"),
    [
        ("50", "49.99"),
        ("60", "60"),
        ("-10", "110"),
        ("101", "-1"),
        ("33.333", "66.667"),
        ("0", "0"),
    ],
)
def test_pesos_invalidos_sao_recusados(cientifico, tecnico):
    with pytest.raises(ValidationError):
        PesosNotaFinalUpdate(peso_comite_cientifico=D(cientifico), peso_comite_tecnico=D(tecnico))


def test_pesos_nao_aceitam_campo_extra():
    with pytest.raises(ValidationError):
        PesosNotaFinalUpdate(
            peso_comite_cientifico=D("50"), peso_comite_tecnico=D("50"), peso_extra=D("1")
        )


# --- composição por projeto -----------------------------------------------------------------


def test_composicao_usa_media_simples_do_comite_tecnico_e_pesos_do_hackathon():
    p = projeto("9")
    (trilha,) = montar([p], {p.submissao_id: tecnicas("8", "7.35")})
    pontuado = trilha.projetos[0]
    assert pontuado.nota_tecnica == D("7.68")  # média de 8 e 7,35, HALF_UP
    assert pontuado.nota_final == D("8.21")  # (9 x 40 + 7,68 x 60) / 100 = 8,208
    assert pontuado.posicao == 1


def test_sem_avaliacao_tecnica_nao_ha_nota_final_nem_posicao():
    p = projeto("9")
    (pontuado,) = pontuar_projetos([p], {}, D("40"), D("60"))
    assert pontuado.nota_final is None
    assert pontuado.posicao is None
    assert montar_trilhas([pontuado]) == []


def test_avaliacao_tecnica_parcial_nao_gera_nota_parcial():
    p = projeto("9")
    notas = {p.submissao_id: tecnicas("10", designados=2)}
    (pontuado,) = pontuar_projetos([p], notas, D("40"), D("60"))
    assert pontuado.nota_tecnica is None
    assert pontuado.nota_final is None
    assert pontuado.classificacao is None
    assert montar_trilhas([pontuado]) == []


# --- ranking por trilha e desempate ---------------------------------------------------------


def test_ranking_e_separado_por_trilha_e_cada_trilha_comeca_na_posicao_1():
    tema_a, tema_b = uuid4(), uuid4()
    a1, a2 = (
        projeto("5", tema=tema_a, titulo_tema="Água"),
        projeto("9", tema=tema_b, titulo_tema="Saúde"),
    )
    b1 = projeto("1", tema=tema_a, titulo_tema="Água")
    notas = {
        a1.submissao_id: tecnicas("5"),
        a2.submissao_id: tecnicas("9"),
        b1.submissao_id: tecnicas("1", classificacao=PRODUTOS),
    }
    ideias, produtos = montar([b1, a1, a2], notas, "50", "50")
    assert (ideias.codigo, produtos.codigo) == (IDEIAS.codigo, PRODUTOS.codigo)
    assert [(p.projeto.submissao_id, p.posicao) for p in ideias.projetos] == [
        (a2.submissao_id, 1),
        (a1.submissao_id, 2),
    ]
    assert [p.posicao for p in produtos.projetos] == [1]


def test_projeto_sem_tema_usa_a_trilha_da_classificacao_tecnica():
    com_tema = projeto("5", tema=uuid4(), titulo_tema="Água")
    sem_tema = projeto("9")
    notas = {com_tema.submissao_id: tecnicas("5"), sem_tema.submissao_id: tecnicas("9")}
    (trilha,) = montar([sem_tema, com_tema], notas)
    assert trilha.codigo == IDEIAS.codigo
    assert trilha.projetos[0].projeto.tema_id is None
    assert trilha.projetos[0].posicao == 1


def test_projeto_pendente_na_edicao_impede_posicionar_os_demais():
    tema = uuid4()
    pendente = projeto("10", tema=tema, titulo_tema="T")
    pronto = projeto("1", tema=tema)
    (trilha,) = montar([pendente, pronto], {pronto.submissao_id: tecnicas("1")})
    assert [p.posicao for p in trilha.projetos] == [None]
    assert trilha.projetos[0].projeto is pronto


def test_desempate_prefere_maior_nota_tecnica():
    # Mesma nota final 7,00 (50/50): 4+10 contra 10+4
    tecnica_alta = projeto("4")
    cientifica_alta = projeto("10")
    notas = {tecnica_alta.submissao_id: tecnicas("10"), cientifica_alta.submissao_id: tecnicas("4")}
    (trilha,) = montar([cientifica_alta, tecnica_alta], notas, "50", "50")
    assert [p.nota_final for p in trilha.projetos] == [D("7.00"), D("7.00")]
    assert posicoes([trilha]) == [[tecnica_alta.submissao_id, cientifica_alta.submissao_id]]


def test_desempate_seguinte_e_a_nota_cientifica():
    # Mesma final (6,00) e mesma técnica (6): decide a científica... com pesos 0/100 a científica
    # não pesa na final, então só ela separa os dois.
    alta, baixa = projeto("9"), projeto("2")
    notas = {alta.submissao_id: tecnicas("6"), baixa.submissao_id: tecnicas("6")}
    (trilha,) = montar([baixa, alta], notas, "0", "100")
    assert posicoes([trilha]) == [[alta.submissao_id, baixa.submissao_id]]


def test_desempate_seguinte_e_quem_enviou_antes_e_por_fim_o_id():
    cedo = projeto("7", enviado_em=INICIO)
    tarde = projeto("7", enviado_em=INICIO + timedelta(hours=1))
    sem_data = projeto("7", enviado_em=None)
    notas = {p.submissao_id: tecnicas("7") for p in (cedo, tarde, sem_data)}
    (trilha,) = montar([sem_data, tarde, cedo], notas)
    assert posicoes([trilha]) == [[cedo.submissao_id, tarde.submissao_id, sem_data.submissao_id]]

    ids = [UUID(int=3), UUID(int=1), UUID(int=2)]
    iguais = [projeto("7", id_=i) for i in ids]
    notas = {p.submissao_id: tecnicas("7") for p in iguais}
    (trilha,) = montar(iguais, notas)
    assert [p.posicao for p in trilha.projetos] == [1, 2, 3]
    assert [p.projeto.submissao_id.int for p in trilha.projetos] == [1, 2, 3]


def test_datas_com_e_sem_fuso_nao_quebram_o_desempate():
    com_fuso = projeto("7", enviado_em=INICIO)
    sem_fuso = projeto("7", enviado_em=INICIO.replace(tzinfo=None) + timedelta(minutes=1))
    notas = {p.submissao_id: tecnicas("7") for p in (com_fuso, sem_fuso)}
    (trilha,) = montar([sem_fuso, com_fuso], notas)
    assert posicoes([trilha]) == [[com_fuso.submissao_id, sem_fuso.submissao_id]]


def test_ranking_e_deterministico_qualquer_que_seja_a_ordem_de_entrada():
    tema = uuid4()
    projetos = [
        projeto(nota, tema=tema, titulo_tema="T", enviado_em=INICIO + timedelta(minutes=i))
        for i, nota in enumerate(["8", "8", "7.5", "9", "8", "6", "9"])
    ]
    notas = {p.submissao_id: tecnicas("8", "7") for p in projetos}
    esperado = posicoes(montar(projetos, notas))
    for semente in range(20):
        embaralhado = projetos[:]
        random.Random(semente).shuffle(embaralhado)
        assert posicoes(montar(embaralhado, notas)) == esperado


def test_posicoes_nunca_se_repetem():
    tema = uuid4()
    projetos = [projeto("7", tema=tema, titulo_tema="T") for _ in range(5)]
    notas = {p.submissao_id: tecnicas("7") for p in projetos}
    (trilha,) = montar(projetos, notas)
    assert sorted(p.posicao for p in trilha.projetos) == [1, 2, 3, 4, 5]
