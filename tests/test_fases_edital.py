"""BE-S7-05 (RF59, RN07, RN09, RN14, RN15, RNF13): fases do edital.

Cobre a consulta da situação de cada fase, o fluxo fechado de status, a reabertura das
inscrições, a prorrogação de prazos, o histórico e a auditoria, os bloqueios do `PATCH` da edição,
a atomicidade, a concorrência e a autorização. Os testes usam edições criadas por SQL, com datas
relativas ao momento do teste."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from app.const.enums import StatusHackathon
from app.const.fases import REABERTURAS, STATUS_COM_ENVIO_DE_PROPOSTA, TRANSICOES
from app.models import Hackathon
from app.services import auditoria
from app.validations.submissao import propostas_abertas
from tests.conftest import limpar_mudancas_de_fase
from tests.test_convites import com_token

JUSTIFICATIVA = "Solicitado pela coordenação do evento."
ROTAS_GET = ["", "/historico"]


def em(dias: float) -> datetime:
    return datetime.now(UTC) + timedelta(days=dias)


def iso(dias: float) -> str:
    return em(dias).isoformat()


# --- Cenário ---


@pytest.fixture
def cenario(sql, usuario_no_banco):
    """Organização, Organizador e uma fábrica de edições da organização.

    Linha do tempo padrão, em dias a partir de agora: inscrições de -10 a +10, homologação das
    equipes até +15, propostas de -5 a +20, evento de +25 a +30."""
    org = sql(
        "INSERT INTO organizacoes(nome, tipo) VALUES ('Org das fases', 'EMPRESA') RETURNING id"
    )[0]["id"]
    organizador = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org, u=organizador["id"])
    edicoes: list = []
    organizacoes = [org]

    def criar(status="INSCRICOES", **campos):
        padrao = {
            "inscricoes_inicio": em(-10),
            "inscricoes_fim": em(10),
            "homologacao_fim": em(15),
            "propostas_inicio": em(-5),
            "propostas_fim": em(20),
            "data_inicio": em(25),
            "data_fim": em(30),
        }
        valores = {**padrao, **campos}
        id_ = sql(
            "INSERT INTO hackathon(nome, status, organizacao_id, inscricoes_inicio,"
            " inscricoes_fim, homologacao_fim, propostas_inicio, propostas_fim, data_inicio,"
            " data_fim) VALUES ('Edição das fases', CAST(:s AS status_hackathon), :o, :ii,"
            " :ifim, :hf, :pi, :pf, :di, :df) RETURNING id",
            s=status,
            o=org,
            ii=_naive(valores["inscricoes_inicio"]),
            ifim=_naive(valores["inscricoes_fim"]),
            hf=_naive(valores["homologacao_fim"]),
            pi=_naive(valores["propostas_inicio"]),
            pf=_naive(valores["propostas_fim"]),
            di=_naive(valores["data_inicio"]),
            df=_naive(valores["data_fim"]),
        )[0]["id"]
        edicoes.append(id_)
        return id_

    def outra_organizacao():
        organizacoes.append(
            sql(
                "INSERT INTO organizacoes(nome, tipo) VALUES ('Outra org', 'EMPRESA') RETURNING id"
            )[0]["id"]
        )
        intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
        sql(
            "UPDATE usuarios SET organizacao_id = :o WHERE id = :u",
            o=organizacoes[-1],
            u=intruso["id"],
        )
        return intruso

    yield SimpleNamespace(
        sql=sql,
        org=org,
        organizador=organizador,
        criar=criar,
        outra_organizacao=outra_organizacao,
    )

    if edicoes:
        limpar_mudancas_de_fase(edicoes)
        sql("DELETE FROM marcos_mentoria WHERE hackathon_id = ANY(:hs)", hs=edicoes)
        sql("DELETE FROM resultados_proposta WHERE hackathon_id = ANY(:hs)", hs=edicoes)
        sql("DELETE FROM homologacoes_resultado WHERE hackathon_id = ANY(:hs)", hs=edicoes)
        sql("DELETE FROM hackathon WHERE id = ANY(:hs)", hs=edicoes)
    sql("UPDATE usuarios SET organizacao_id = NULL WHERE organizacao_id = ANY(:o)", o=organizacoes)
    sql("DELETE FROM organizacoes WHERE id = ANY(:o)", o=organizacoes)


def _naive(momento: datetime | None):
    return None if momento is None else momento.astimezone(UTC).replace(tzinfo=None)


def url(h, caminho=""):
    return f"/admin/hackathons/{h}/fases{caminho}"


def chamar(client, metodo, h, caminho="", *, quem, json=None, params=None):
    return client.request(
        metodo, url(h, caminho), headers=com_token(quem["id"]), json=json, params=params
    )


def transicionar(client, c, h, destino, quem=None, **extras):
    return chamar(
        client,
        "POST",
        h,
        "/transicoes",
        quem=quem or c.organizador,
        json={"status_destino": destino, **extras},
    )


def prorrogar(client, c, h, fase, novo_fim, justificativa=JUSTIFICATIVA, quem=None):
    return chamar(
        client,
        "POST",
        h,
        f"/{fase}/prorrogacoes",
        quem=quem or c.organizador,
        json={"novo_fim": novo_fim, "justificativa": justificativa},
    )


def consultar(client, c, h):
    resposta = chamar(client, "GET", h, quem=c.organizador)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def historico(client, c, h, **params):
    resposta = chamar(client, "GET", h, "/historico", quem=c.organizador, params=params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def linha_da_edicao(sql, h):
    return sql(
        "SELECT status::text AS status, inscricoes_fim, homologacao_fim, propostas_fim"
        " FROM hackathon WHERE id = :h",
        h=h,
    )[0]


def registros(sql, h):
    return sql("SELECT * FROM mudancas_de_fase WHERE hackathon_id = :h ORDER BY criada_em", h=h)


def eventos(sql, h, acao=None):
    return sql(
        "SELECT acao, fluxo::text AS fluxo, antes, depois FROM eventos_auditoria"
        " WHERE hackathon_id = :h AND (CAST(:a AS text) IS NULL OR acao = :a) ORDER BY sequencia",
        h=h,
        a=acao,
    )


def homologar_resultado(c, h):
    c.sql(
        "INSERT INTO homologacoes_resultado(hackathon_id, homologado_por, total_propostas,"
        " total_aprovadas) VALUES (:h, :u, 0, 0)",
        h=h,
        u=c.organizador["id"],
    )


# --- Consulta ---


def test_consulta_mostra_a_situacao_de_cada_fase(client, cenario):
    h = cenario.criar("INSCRICOES")

    corpo = consultar(client, cenario, h)

    assert corpo["hackathon_id"] == str(h)
    assert corpo["status"] == "INSCRICOES"
    assert corpo["resultado_cientifico_homologado"] is False
    situacoes = {f["fase"]: (f["situacao"], f["prorrogavel"]) for f in corpo["fases"]}
    assert situacoes == {
        "INSCRICOES": ("EM_ANDAMENTO", True),
        "HOMOLOGACAO": ("NAO_INICIADA", True),
        "PROPOSTAS": ("EM_ANDAMENTO", True),
    }
    inscricoes = corpo["fases"][0]
    assert inscricoes["inicio"].endswith(("Z", "+00:00"))
    assert [(t["status_destino"], t["tipo"]) for t in corpo["transicoes"]] == [
        ("CANCELADO", "TRANSICAO"),
        ("INSCRICOES_ENCERRADAS", "TRANSICAO"),
    ]


def test_situacao_pelas_datas_e_sem_prazo(client, cenario):
    h = cenario.criar(
        "ATIVO",
        inscricoes_inicio=em(-30),
        inscricoes_fim=em(-20),
        homologacao_fim=em(-15),
        propostas_inicio=em(5),
        propostas_fim=None,
    )

    fases = {f["fase"]: f for f in consultar(client, cenario, h)["fases"]}

    assert fases["INSCRICOES"]["situacao"] == "ENCERRADA"
    assert fases["HOMOLOGACAO"]["situacao"] == "ENCERRADA"
    assert fases["PROPOSTAS"]["situacao"] == "SEM_PRAZO"
    assert fases["PROPOSTAS"]["prorrogavel"] is False  # sem fim definido
    assert fases["INSCRICOES"]["prorrogavel"] is False  # só com a edição em INSCRICOES


def test_transicoes_permitidas_em_cada_status(client, cenario, sql):
    h = cenario.criar()
    for status in StatusHackathon:
        sql(
            "UPDATE hackathon SET status = CAST(:s AS status_hackathon) WHERE id = :h",
            s=status,
            h=h,
        )

        oferecidas = {
            (t["status_destino"], t["tipo"]) for t in consultar(client, cenario, h)["transicoes"]
        }

        esperadas = {(d.value, "TRANSICAO") for d in TRANSICOES[status]}
        if status in REABERTURAS:
            esperadas.add((REABERTURAS[status].value, "REABERTURA"))
        assert oferecidas == esperadas, status


def test_reabertura_exige_justificativa_e_novo_prazo_na_consulta(client, cenario):
    h = cenario.criar("INSCRICOES_ENCERRADAS", inscricoes_fim=em(-1))

    reabertura = next(
        t for t in consultar(client, cenario, h)["transicoes"] if t["tipo"] == "REABERTURA"
    )

    assert reabertura == {
        "status_destino": "INSCRICOES",
        "tipo": "REABERTURA",
        "exige_justificativa": True,
        "exige_novo_fim_inscricoes": True,
    }


# --- Transições ---


def test_fluxo_completo_do_rascunho_ate_a_finalizacao(client, cenario, sql):
    h = cenario.criar("RASCUNHO")
    sequencia = [
        "INSCRICOES",
        "INSCRICOES_ENCERRADAS",
        "ATIVO",
        "EM_AVALIACAO",
        "FINALIZADO",
    ]

    for destino in sequencia:
        resposta = transicionar(client, cenario, h, destino)
        assert resposta.status_code == 200, (destino, resposta.text)
        assert resposta.json()["status"] == destino

    assert linha_da_edicao(sql, h)["status"] == "FINALIZADO"
    corpo = historico(client, cenario, h)
    assert corpo["total"] == 5
    mais_recente = corpo["itens"][0]
    assert mais_recente["tipo"] == "TRANSICAO"
    assert (mais_recente["status_anterior"], mais_recente["status_novo"]) == (
        "EM_AVALIACAO",
        "FINALIZADO",
    )
    assert mais_recente["usuario_id"] == str(cenario.organizador["id"])
    assert mais_recente["fase"] is None
    assert mais_recente["criada_em"].endswith(("Z", "+00:00"))
    novos = [(i["status_anterior"], i["status_novo"]) for i in reversed(corpo["itens"])]
    assert novos == list(zip(["RASCUNHO", *sequencia[:-1]], sequencia, strict=True))
    # Cada passo também entra na auditoria, no fluxo FASE
    trilha = eventos(sql, h, "STATUS_DA_EDICAO_ALTERADO")
    assert len(trilha) == 5
    assert {e["fluxo"] for e in trilha} == {"FASE"}
    assert trilha[-1]["antes"] == {"status": "EM_AVALIACAO"}
    assert trilha[-1]["depois"] == {"status": "FINALIZADO"}


def test_justificativa_opcional_fica_no_historico(client, cenario):
    h = cenario.criar("INSCRICOES")

    resposta = transicionar(
        client, cenario, h, "INSCRICOES_ENCERRADAS", justificativa=JUSTIFICATIVA
    )

    assert resposta.status_code == 200
    assert historico(client, cenario, h)["itens"][0]["justificativa"] == JUSTIFICATIVA


@pytest.mark.parametrize(
    ("origem", "destino"),
    [
        ("RASCUNHO", "ATIVO"),  # pula etapas
        ("INSCRICOES", "ATIVO"),
        ("INSCRICOES", "EM_AVALIACAO"),
        ("INSCRICOES_ENCERRADAS", "EM_AVALIACAO"),
        ("ATIVO", "FINALIZADO"),
        ("ATIVO", "INSCRICOES_ENCERRADAS"),  # retrocesso
        ("ATIVO", "INSCRICOES"),
        ("EM_AVALIACAO", "ATIVO"),
        ("INSCRICOES", "RASCUNHO"),
        ("INSCRICOES", "INSCRICOES"),  # mesmo status
        ("FINALIZADO", "ATIVO"),  # estados finais
        ("FINALIZADO", "CANCELADO"),
        ("CANCELADO", "INSCRICOES"),
        ("CANCELADO", "CANCELADO"),
    ],
)
def test_transicao_fora_do_fluxo_responde_409_e_nao_grava(client, cenario, sql, origem, destino):
    h = cenario.criar(origem)

    resposta = transicionar(client, cenario, h, destino)

    assert resposta.status_code == 409
    assert f"de {origem} para {destino}" in resposta.json()["detail"]
    assert linha_da_edicao(sql, h)["status"] == origem
    assert registros(sql, h) == []
    assert eventos(sql, h) == []


@pytest.mark.parametrize(
    "origem", ["RASCUNHO", "INSCRICOES", "INSCRICOES_ENCERRADAS", "ATIVO", "EM_AVALIACAO"]
)
def test_cancelamento_vale_de_qualquer_estado_que_nao_terminou(client, cenario, sql, origem):
    h = cenario.criar(origem)

    resposta = transicionar(client, cenario, h, "CANCELADO", justificativa=JUSTIFICATIVA)

    assert resposta.status_code == 200, resposta.text
    assert linha_da_edicao(sql, h)["status"] == "CANCELADO"
    assert consultar(client, cenario, h)["transicoes"] == []


def test_edicao_sem_status_responde_409(client, cenario, sql):
    h = cenario.criar()
    sql("UPDATE hackathon SET status = NULL WHERE id = :h", h=h)

    resposta = transicionar(client, cenario, h, "INSCRICOES")

    assert resposta.status_code == 409
    assert "não tem status" in resposta.json()["detail"]


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"status_destino": "INEXISTENTE"},
        {"status_destino": None},
        {"status_destino": "ATIVO", "campo_novo": 1},
        {"status_destino": "ATIVO", "justificativa": "curta"},
        {"status_destino": "ATIVO", "justificativa": "x" * 1001},
        {"status_destino": "INSCRICOES", "novo_fim_inscricoes": "2099-01-01T00:00:00"},  # sem fuso
    ],
)
def test_corpo_invalido_da_transicao_responde_422(client, cenario, corpo):
    h = cenario.criar("INSCRICOES_ENCERRADAS", inscricoes_fim=em(-1))

    resposta = chamar(client, "POST", h, "/transicoes", quem=cenario.organizador, json=corpo)

    assert resposta.status_code == 422


def test_novo_fim_so_vale_na_reabertura(client, cenario):
    h = cenario.criar("INSCRICOES")

    resposta = transicionar(client, cenario, h, "INSCRICOES_ENCERRADAS", novo_fim_inscricoes=iso(5))

    assert resposta.status_code == 422
    assert "só vale na reabertura" in resposta.json()["detail"]


# --- Reabertura das inscrições ---


def test_reabertura_das_inscricoes_estende_o_prazo_e_registra(client, cenario, sql):
    h = cenario.criar("INSCRICOES_ENCERRADAS", inscricoes_fim=em(-1))
    antes = linha_da_edicao(sql, h)["inscricoes_fim"]
    novo_fim = em(5)

    resposta = transicionar(
        client,
        cenario,
        h,
        "INSCRICOES",
        justificativa=JUSTIFICATIVA,
        novo_fim_inscricoes=novo_fim.isoformat(),
    )

    assert resposta.status_code == 200, resposta.text
    depois = linha_da_edicao(sql, h)
    assert depois["status"] == "INSCRICOES"
    assert abs(depois["inscricoes_fim"] - _naive(novo_fim)) < timedelta(seconds=1)
    (registro,) = registros(sql, h)
    assert registro["tipo"] == "REABERTURA"
    assert (registro["status_anterior"], registro["status_novo"]) == (
        "INSCRICOES_ENCERRADAS",
        "INSCRICOES",
    )
    assert registro["fase"] == "INSCRICOES"
    assert registro["fim_anterior"] == antes
    assert abs(registro["fim_novo"] - _naive(novo_fim)) < timedelta(seconds=1)
    assert registro["justificativa"] == JUSTIFICATIVA
    (evento,) = eventos(sql, h, "INSCRICOES_REABERTAS")
    assert evento["fluxo"] == "FASE"
    assert evento["antes"]["status"] == "INSCRICOES_ENCERRADAS"
    assert evento["depois"]["status"] == "INSCRICOES"
    assert "justificativa" not in str(evento["depois"])


def test_reabertura_sem_justificativa_ou_sem_novo_prazo(client, cenario, sql):
    h = cenario.criar("INSCRICOES_ENCERRADAS", inscricoes_fim=em(-1))

    sem_justificativa = transicionar(client, cenario, h, "INSCRICOES", novo_fim_inscricoes=iso(5))
    sem_prazo = transicionar(client, cenario, h, "INSCRICOES", justificativa=JUSTIFICATIVA)
    prazo_passado = transicionar(
        client, cenario, h, "INSCRICOES", justificativa=JUSTIFICATIVA, novo_fim_inscricoes=iso(-0.5)
    )

    assert sem_justificativa.status_code == 422
    assert "justificativa" in sem_justificativa.json()["detail"]
    assert sem_prazo.status_code == 422
    assert prazo_passado.status_code == 422
    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES_ENCERRADAS"
    assert registros(sql, h) == []


def test_reabertura_respeita_a_homologacao_das_equipes_e_o_evento(client, cenario, sql):
    h = cenario.criar("INSCRICOES_ENCERRADAS", inscricoes_fim=em(-1), homologacao_fim=em(2))
    depois_da_homologacao = transicionar(
        client, cenario, h, "INSCRICOES", justificativa=JUSTIFICATIVA, novo_fim_inscricoes=iso(5)
    )
    evento_curto = cenario.criar(
        "INSCRICOES_ENCERRADAS",
        inscricoes_fim=em(-1),
        homologacao_fim=em(20),
        data_inicio=em(1),
        data_fim=em(3),
    )
    depois_do_evento = transicionar(
        client,
        cenario,
        evento_curto,
        "INSCRICOES",
        justificativa=JUSTIFICATIVA,
        novo_fim_inscricoes=iso(5),
    )

    assert depois_da_homologacao.status_code == 422
    assert "homologacao_fim" in depois_da_homologacao.json()["detail"]
    assert depois_do_evento.status_code == 409
    assert "fim do evento" in depois_do_evento.json()["detail"]
    assert registros(sql, h) == [] and registros(sql, evento_curto) == []


def test_reabertura_depois_do_resultado_homologado_responde_409(client, cenario, sql):
    h = cenario.criar("INSCRICOES_ENCERRADAS", inscricoes_fim=em(-1))
    homologar_resultado(cenario, h)

    resposta = transicionar(
        client, cenario, h, "INSCRICOES", justificativa=JUSTIFICATIVA, novo_fim_inscricoes=iso(5)
    )

    assert resposta.status_code == 409
    assert "homologado" in resposta.json()["detail"]
    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES_ENCERRADAS"
    corpo = consultar(client, cenario, h)
    assert corpo["resultado_cientifico_homologado"] is True
    assert all(t["tipo"] != "REABERTURA" for t in corpo["transicoes"])


# --- Prorrogações ---


@pytest.mark.parametrize(
    ("fase", "campo", "status", "atual", "novo"),
    [
        ("INSCRICOES", "inscricoes_fim", "INSCRICOES", 10, 12),
        ("HOMOLOGACAO", "homologacao_fim", "INSCRICOES", 15, 17),
        ("HOMOLOGACAO", "homologacao_fim", "INSCRICOES_ENCERRADAS", 15, 17),
        ("PROPOSTAS", "propostas_fim", "INSCRICOES", 20, 23),
        ("PROPOSTAS", "propostas_fim", "INSCRICOES_ENCERRADAS", 20, 23),
        ("PROPOSTAS", "propostas_fim", "ATIVO", 20, 23),
    ],
)
def test_prorrogacao_estende_o_prazo_e_registra(
    client, cenario, sql, fase, campo, status, atual, novo
):
    h = cenario.criar(status)
    antes = linha_da_edicao(sql, h)[campo]
    novo_fim = em(novo)

    resposta = prorrogar(client, cenario, h, fase, novo_fim.isoformat())

    assert resposta.status_code == 200, resposta.text
    assert abs(linha_da_edicao(sql, h)[campo] - _naive(novo_fim)) < timedelta(seconds=1)
    assert linha_da_edicao(sql, h)["status"] == status
    (registro,) = registros(sql, h)
    assert registro["tipo"] == "PRORROGACAO"
    assert (registro["status_anterior"], registro["status_novo"]) == (status, status)
    assert registro["fase"] == fase
    assert registro["fim_anterior"] == antes
    assert registro["fim_novo"] > registro["fim_anterior"]
    assert registro["justificativa"] == JUSTIFICATIVA
    prorrogada = next(f for f in resposta.json()["fases"] if f["fase"] == fase)
    assert prorrogada["fim"] is not None
    (evento,) = eventos(sql, h, "FASE_PRORROGADA")
    assert evento["fluxo"] == "FASE"
    assert set(evento["depois"]) == {campo}
    item = historico(client, cenario, h)["itens"][0]
    assert (item["tipo"], item["fase"], item["justificativa"]) == (
        "PRORROGACAO",
        fase,
        JUSTIFICATIVA,
    )


def test_varias_prorrogacoes_ficam_em_ordem(client, cenario):
    h = cenario.criar("ATIVO")

    for dias in (22, 24, 26):
        assert prorrogar(client, cenario, h, "PROPOSTAS", iso(dias)).status_code == 200

    corpo = historico(client, cenario, h)
    assert corpo["total"] == 3
    fins = [item["fim_novo"] for item in corpo["itens"]]
    assert fins == sorted(fins, reverse=True)
    pagina = historico(client, cenario, h, limite=1, deslocamento=1)
    assert (pagina["total"], len(pagina["itens"])) == (3, 1)
    assert pagina["itens"][0]["id"] == corpo["itens"][1]["id"]


def test_prorrogacao_nao_encurta_nem_repete_nem_vai_ao_passado(client, cenario, sql):
    h = cenario.criar("ATIVO", propostas_fim=em(20))
    atual = linha_da_edicao(sql, h)["propostas_fim"]
    vencida = cenario.criar("ATIVO", propostas_inicio=em(-30), propostas_fim=em(-10))

    mais_cedo = prorrogar(client, cenario, h, "PROPOSTAS", iso(15))
    igual = prorrogar(client, cenario, h, "PROPOSTAS", atual.replace(tzinfo=UTC).isoformat())
    no_passado = prorrogar(client, cenario, vencida, "PROPOSTAS", iso(-5))

    assert mais_cedo.status_code == 422
    assert "só estende" in mais_cedo.json()["detail"]
    assert igual.status_code == 422
    assert no_passado.status_code == 422
    assert "futuro" in no_passado.json()["detail"]
    assert linha_da_edicao(sql, h)["propostas_fim"] == atual
    assert registros(sql, h) == [] and registros(sql, vencida) == []


def test_prorrogar_uma_fase_vencida_para_o_futuro_reabre_o_prazo(client, cenario, sql):
    h = cenario.criar("ATIVO", propostas_inicio=em(-30), propostas_fim=em(-1))

    resposta = prorrogar(client, cenario, h, "PROPOSTAS", iso(3))

    assert resposta.status_code == 200
    fase = next(f for f in resposta.json()["fases"] if f["fase"] == "PROPOSTAS")
    assert fase["situacao"] == "EM_ANDAMENTO"


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"novo_fim": "2099-01-01T00:00:00Z"},  # sem justificativa
        {"novo_fim": "2099-01-01T00:00:00Z", "justificativa": ""},
        {"novo_fim": "2099-01-01T00:00:00Z", "justificativa": "   "},
        {"novo_fim": "2099-01-01T00:00:00Z", "justificativa": "curta"},
        {"novo_fim": "2099-01-01T00:00:00Z", "justificativa": "x" * 1001},
        {"novo_fim": "2099-01-01T00:00:00", "justificativa": JUSTIFICATIVA},  # sem fuso
        {"novo_fim": "ontem", "justificativa": JUSTIFICATIVA},
        {"justificativa": JUSTIFICATIVA},
        {"novo_fim": "2099-01-01T00:00:00Z", "justificativa": JUSTIFICATIVA, "extra": 1},
    ],
)
def test_corpo_invalido_da_prorrogacao_responde_422(client, cenario, sql, corpo):
    h = cenario.criar("ATIVO")

    resposta = chamar(
        client, "POST", h, "/PROPOSTAS/prorrogacoes", quem=cenario.organizador, json=corpo
    )

    assert resposta.status_code == 422
    assert registros(sql, h) == []


def test_fase_desconhecida_responde_422(client, cenario):
    h = cenario.criar("ATIVO")

    resposta = prorrogar(client, cenario, h, "AVALIACAO", iso(30))

    assert resposta.status_code == 422


@pytest.mark.parametrize(
    ("fase", "status"),
    [
        ("INSCRICOES", "ATIVO"),  # inscrições só se prorrogam abertas
        ("INSCRICOES", "INSCRICOES_ENCERRADAS"),
        ("INSCRICOES", "RASCUNHO"),
        ("HOMOLOGACAO", "ATIVO"),
        ("PROPOSTAS", "RASCUNHO"),
        ("PROPOSTAS", "EM_AVALIACAO"),
    ],
)
def test_fase_que_nao_aceita_prorrogacao_no_status_responde_409(client, cenario, sql, fase, status):
    h = cenario.criar(status)

    resposta = prorrogar(client, cenario, h, fase, iso(28))

    assert resposta.status_code == 409
    assert "não aceita prorrogação" in resposta.json()["detail"]
    assert registros(sql, h) == []


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_edicao_terminada_nao_aceita_prorrogacao(client, cenario, sql, status):
    h = cenario.criar(status)

    resposta = prorrogar(client, cenario, h, "PROPOSTAS", iso(28))

    assert resposta.status_code == 409
    assert "FINALIZADA ou CANCELADA" in resposta.json()["detail"]
    assert registros(sql, h) == []


def test_prorrogacao_depois_da_homologacao_do_resultado_responde_409(client, cenario, sql):
    h = cenario.criar("ATIVO")
    homologar_resultado(cenario, h)

    resposta = prorrogar(client, cenario, h, "PROPOSTAS", iso(28))

    assert resposta.status_code == 409
    assert "homologado" in resposta.json()["detail"]
    assert registros(sql, h) == []
    assert all(f["prorrogavel"] is False for f in consultar(client, cenario, h)["fases"])


def test_fase_sem_prazo_responde_409(client, cenario):
    h = cenario.criar("ATIVO", propostas_inicio=None, propostas_fim=None)

    resposta = prorrogar(client, cenario, h, "PROPOSTAS", iso(28))

    assert resposta.status_code == 409
    assert "ainda não tem prazo" in resposta.json()["detail"]


def test_prorrogacao_nao_passa_do_fim_do_evento(client, cenario, sql):
    h = cenario.criar("ATIVO", data_fim=em(30))

    alem = prorrogar(client, cenario, h, "PROPOSTAS", iso(31))
    limite = prorrogar(client, cenario, h, "PROPOSTAS", iso(29))

    assert alem.status_code == 409
    assert "fim do evento" in alem.json()["detail"]
    assert limite.status_code == 200
    assert len(registros(sql, h)) == 1


def test_prorrogacao_das_propostas_nao_passa_de_um_marco_da_mentoria(client, cenario, sql):
    h = cenario.criar("INSCRICOES_ENCERRADAS", propostas_fim=em(20))
    sql(
        "INSERT INTO marcos_mentoria(id, hackathon_id, titulo, descricao, data_limite, tipo)"
        " VALUES (:id, :h, 'Primeira entrega', 'Instruções', :prazo, 'PARCIAL')",
        id=uuid4(),
        h=h,
        prazo=em(22),
    )

    alem = prorrogar(client, cenario, h, "PROPOSTAS", iso(23))
    antes = prorrogar(client, cenario, h, "PROPOSTAS", iso(21))
    outra_fase = prorrogar(client, cenario, h, "HOMOLOGACAO", iso(23))

    assert alem.status_code == 409
    assert "marco da mentoria" in alem.json()["detail"]
    assert antes.status_code == 200
    assert outra_fase.status_code == 200  # só as propostas têm ligação com a mentoria


def test_prorrogar_inscricoes_alem_da_homologacao_responde_422(client, cenario):
    h = cenario.criar("INSCRICOES", inscricoes_fim=em(10), homologacao_fim=em(15))

    resposta = prorrogar(client, cenario, h, "INSCRICOES", iso(16))

    assert resposta.status_code == 422
    assert "homologacao_fim" in resposta.json()["detail"]


# --- Bloqueios do PATCH da edição ---


def editar(client, c, h, corpo, quem=None):
    return client.patch(
        f"/admin/hackathons/{h}", headers=com_token((quem or c.organizador)["id"]), json=corpo
    )


def test_patch_nao_muda_o_status_mas_aceita_o_mesmo_valor(client, cenario, sql):
    h = cenario.criar("INSCRICOES")

    muda = editar(client, cenario, h, {"status": "ATIVO"})
    igual = editar(client, cenario, h, {"status": "INSCRICOES", "nome": "Novo nome"})

    assert muda.status_code == 409
    assert "/fases/transicoes" in muda.json()["detail"]
    assert igual.status_code == 200
    assert igual.json()["nome"] == "Novo nome"
    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES"


def test_patch_define_o_status_de_uma_edicao_sem_status(client, cenario, sql):
    h = cenario.criar()
    sql("UPDATE hackathon SET status = NULL WHERE id = :h", h=h)

    resposta = editar(client, cenario, h, {"status": "INSCRICOES"})

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "INSCRICOES"


def test_patch_nao_muda_o_fim_de_uma_fase_que_ja_comecou(client, cenario, sql):
    h = cenario.criar("INSCRICOES")
    atual = linha_da_edicao(sql, h)

    inscricoes = editar(client, cenario, h, {"inscricoes_fim": iso(11)})
    propostas = editar(client, cenario, h, {"propostas_fim": iso(21)})

    assert inscricoes.status_code == 409
    assert "INSCRICOES" in inscricoes.json()["detail"]
    assert "prorrogação" in inscricoes.json()["detail"]
    assert propostas.status_code == 409
    assert "PROPOSTAS" in propostas.json()["detail"]
    assert linha_da_edicao(sql, h) == atual


def test_patch_ainda_ajusta_o_prazo_de_fases_que_nao_comecaram(client, cenario, sql):
    h = cenario.criar("INSCRICOES", propostas_inicio=em(3))
    # A homologação das equipes só começa quando as inscrições terminam (+10)

    homologacao = editar(client, cenario, h, {"homologacao_fim": iso(16)})
    propostas = editar(client, cenario, h, {"propostas_fim": iso(21)})
    gravado = linha_da_edicao(sql, h)["inscricoes_fim"].replace(tzinfo=UTC).isoformat()
    mesmo_valor = editar(client, cenario, h, {"inscricoes_fim": gravado, "nome": "Mesmo prazo"})

    assert homologacao.status_code == 200, homologacao.text
    assert propostas.status_code == 200, propostas.text
    # Reenviar o prazo igual ao gravado não é mudança: vale mesmo com a fase em andamento
    assert mesmo_valor.status_code == 200, mesmo_valor.text


def test_patch_mantem_a_edicao_dos_demais_campos_em_qualquer_fase(client, cenario):
    for status in StatusHackathon:
        h = cenario.criar(status.value)

        resposta = editar(client, cenario, h, {"nome": f"Edição em {status.value}"})

        assert resposta.status_code == 200, (status, resposta.text)


def test_patch_nao_muda_prazo_depois_da_homologacao_do_resultado(client, cenario, sql):
    h = cenario.criar("EM_AVALIACAO", propostas_inicio=em(3))
    homologar_resultado(cenario, h)
    atual = linha_da_edicao(sql, h)

    prazo = editar(client, cenario, h, {"homologacao_fim": iso(18)})
    nome = editar(client, cenario, h, {"nome": "Ainda editável"})

    assert prazo.status_code == 409
    assert "homologado" in prazo.json()["detail"]
    assert nome.status_code == 200
    assert linha_da_edicao(sql, h) == atual


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_patch_nao_muda_prazo_de_edicao_terminada(client, cenario, sql, status):
    h = cenario.criar(status, propostas_inicio=em(3))

    prazo = editar(client, cenario, h, {"propostas_fim": iso(25)})

    assert prazo.status_code == 409
    assert "FINALIZADA ou CANCELADA" in prazo.json()["detail"]


# --- Envio de proposta por status ---


@pytest.mark.unit
@pytest.mark.parametrize("status", [*StatusHackathon, None])
def test_proposta_so_com_a_edicao_em_status_que_aceita(status):
    hackathon = Hackathon(status=status, propostas_inicio=em(-1), propostas_fim=em(1))

    esperado = status is None or status in STATUS_COM_ENVIO_DE_PROPOSTA

    assert propostas_abertas(hackathon) is esperado


@pytest.mark.unit
def test_proposta_continua_exigindo_a_janela_de_datas():
    dentro = Hackathon(status="ATIVO", propostas_inicio=em(-1), propostas_fim=em(1))
    antes = Hackathon(status="ATIVO", propostas_inicio=em(1), propostas_fim=em(2))
    depois = Hackathon(status="ATIVO", propostas_inicio=em(-2), propostas_fim=em(-1))
    sem_fim = Hackathon(status="ATIVO", propostas_inicio=em(-1), propostas_fim=None)

    assert propostas_abertas(dentro) is True
    assert not any(propostas_abertas(h) for h in (antes, depois, sem_fim))


# --- Atomicidade, concorrência e histórico imutável ---


def test_falha_na_auditoria_desfaz_a_transicao_e_o_historico(client, cenario, sql, monkeypatch):
    h = cenario.criar("INSCRICOES")

    def falhar(*args, **kwargs):
        raise RuntimeError("falha ao gravar o evento")

    monkeypatch.setattr(auditoria, "registrar_alteracao", falhar)

    with pytest.raises(RuntimeError):
        transicionar(client, cenario, h, "INSCRICOES_ENCERRADAS")
    with pytest.raises(RuntimeError):
        prorrogar(client, cenario, h, "PROPOSTAS", iso(23))

    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES"
    assert registros(sql, h) == []


def test_transicoes_simultaneas_gravam_uma_so(client, cenario, sql):
    h = cenario.criar("INSCRICOES")
    largada = Barrier(2)

    def pedir():
        largada.wait()
        return transicionar(client, cenario, h, "INSCRICOES_ENCERRADAS").status_code

    with ThreadPoolExecutor(2) as pool:
        codigos = sorted(f.result() for f in [pool.submit(pedir), pool.submit(pedir)])

    assert codigos == [200, 409]
    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES_ENCERRADAS"
    assert len(registros(sql, h)) == 1
    assert len(eventos(sql, h, "STATUS_DA_EDICAO_ALTERADO")) == 1


def test_prorrogacoes_simultaneas_nao_perdem_nenhuma(client, cenario, sql):
    h = cenario.criar("ATIVO", propostas_fim=em(20))
    largada = Barrier(2)

    def pedir(dias):
        largada.wait()
        return prorrogar(client, cenario, h, "PROPOSTAS", iso(dias)).status_code

    with ThreadPoolExecutor(2) as pool:
        codigos = sorted(f.result() for f in [pool.submit(pedir, 22), pool.submit(pedir, 24)])

    # Quem chega depois confere contra o prazo já estendido: ou os dois passam em ordem, ou o
    # de prazo menor é recusado por não estender
    assert codigos in ([200, 200], [200, 422])
    fins = [r["fim_novo"] for r in registros(sql, h)]
    assert fins == sorted(fins)
    assert linha_da_edicao(sql, h)["propostas_fim"] == max(fins)


def test_historico_nao_aceita_alteracao_nem_remocao(cenario, sql):
    h = cenario.criar("INSCRICOES")
    sql(
        "INSERT INTO mudancas_de_fase(hackathon_id, usuario_id, tipo, status_anterior,"
        " status_novo) VALUES (:h, :u, 'TRANSICAO', 'INSCRICOES', 'INSCRICOES_ENCERRADAS')",
        h=h,
        u=cenario.organizador["id"],
    )

    for comando in (
        "UPDATE mudancas_de_fase SET justificativa = 'outra' WHERE hackathon_id = :h",
        "UPDATE mudancas_de_fase SET status_novo = 'ATIVO' WHERE hackathon_id = :h",
        "DELETE FROM mudancas_de_fase WHERE hackathon_id = :h",
    ):
        with pytest.raises(DBAPIError):
            sql(comando, h=h)
    assert len(registros(sql, h)) == 1


@pytest.mark.parametrize(
    ("tipo", "anterior", "novo", "fase", "fim_anterior", "fim_novo", "justificativa"),
    [
        # transição que não muda de status, ou que mexe em prazo
        ("TRANSICAO", "ATIVO", "ATIVO", None, None, None, None),
        ("TRANSICAO", "INSCRICOES", "ATIVO", "PROPOSTAS", None, None, None),
        ("TRANSICAO", "INSCRICOES", "ATIVO", None, -1, 1, None),
        # prorrogação sem justificativa, que encurta, que não muda o prazo ou que muda de status
        ("PRORROGACAO", "ATIVO", "ATIVO", "PROPOSTAS", 1, 2, None),
        ("PRORROGACAO", "ATIVO", "ATIVO", "PROPOSTAS", 2, 1, "Motivo válido"),
        ("PRORROGACAO", "ATIVO", "ATIVO", "PROPOSTAS", 1, 1, "Motivo válido"),
        ("PRORROGACAO", "ATIVO", "ATIVO", None, 1, 2, "Motivo válido"),
        ("PRORROGACAO", "ATIVO", "EM_AVALIACAO", "PROPOSTAS", 1, 2, "Motivo válido"),
        # reabertura sem justificativa, sem novo prazo, de outra fase ou fora do par de status
        ("REABERTURA", "INSCRICOES_ENCERRADAS", "INSCRICOES", "INSCRICOES", None, 1, None),
        ("REABERTURA", "INSCRICOES_ENCERRADAS", "INSCRICOES", "INSCRICOES", None, None, "Motivo"),
        ("REABERTURA", "INSCRICOES_ENCERRADAS", "INSCRICOES", "PROPOSTAS", None, 1, "Motivo"),
        ("REABERTURA", "ATIVO", "INSCRICOES", "INSCRICOES", None, 1, "Motivo"),
        # justificativa em branco ou grande demais
        ("TRANSICAO", "INSCRICOES", "ATIVO", None, None, None, "   "),
        ("TRANSICAO", "INSCRICOES", "ATIVO", None, None, None, "x" * 1001),
    ],
)
def test_banco_recusa_registro_incoerente(
    cenario, sql, tipo, anterior, novo, fase, fim_anterior, fim_novo, justificativa
):
    h = cenario.criar("INSCRICOES")
    base = em(0)  # um só instante: prazos "iguais" têm de ser iguais de fato

    with pytest.raises(DBAPIError):
        sql(
            "INSERT INTO mudancas_de_fase(hackathon_id, usuario_id, tipo, status_anterior,"
            " status_novo, fase, fim_anterior, fim_novo, justificativa) VALUES (:h, :u,"
            " CAST(:tipo AS tipo_mudanca_de_fase), CAST(:sa AS status_hackathon),"
            " CAST(:sn AS status_hackathon), CAST(:fase AS fase_do_edital), :fa, :fn, :j)",
            h=h,
            u=cenario.organizador["id"],
            tipo=tipo,
            sa=anterior,
            sn=novo,
            fase=fase,
            fa=None if fim_anterior is None else base + timedelta(days=fim_anterior),
            fn=None if fim_novo is None else base + timedelta(days=fim_novo),
            j=justificativa,
        )
    assert registros(sql, h) == []


# --- Autorização ---


def test_sem_token_responde_401(client, cenario):
    h = cenario.criar()

    for metodo, caminho, corpo in (
        ("GET", "", None),
        ("GET", "/historico", None),
        ("POST", "/transicoes", {"status_destino": "ATIVO"}),
        ("POST", "/PROPOSTAS/prorrogacoes", {"novo_fim": iso(23), "justificativa": JUSTIFICATIVA}),
    ):
        resposta = client.request(metodo, url(h, caminho), json=corpo)
        assert resposta.status_code == 401, (metodo, caminho)


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "COMITE_CIENTIFICO", "COMITE_TECNICO", "MENTOR"])
def test_perfis_sem_permissao_respondem_403(client, cenario, usuario_no_banco, sql, papel):
    h = cenario.criar("INSCRICOES")
    quem = usuario_no_banco(papel=papel, senha=None)
    sql(
        "UPDATE usuarios SET organizacao_id = :o, mentor_perfil_concluido_em = now(),"
        " mentor_ativado_em = now() WHERE id = :u",
        o=cenario.org,
        u=quem["id"],
    )

    respostas = [
        chamar(client, "GET", h, quem=quem),
        chamar(client, "GET", h, "/historico", quem=quem),
        transicionar(client, cenario, h, "INSCRICOES_ENCERRADAS", quem=quem),
        prorrogar(client, cenario, h, "PROPOSTAS", iso(23), quem=quem),
    ]

    assert [r.status_code for r in respostas] == [403, 403, 403, 403]
    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES"
    assert registros(sql, h) == []


def test_organizador_de_outra_organizacao_responde_403(client, cenario, sql):
    h = cenario.criar("INSCRICOES")
    intruso = cenario.outra_organizacao()

    respostas = [
        chamar(client, "GET", h, quem=intruso),
        chamar(client, "GET", h, "/historico", quem=intruso),
        transicionar(client, cenario, h, "INSCRICOES_ENCERRADAS", quem=intruso),
        prorrogar(client, cenario, h, "PROPOSTAS", iso(23), quem=intruso),
    ]

    assert [r.status_code for r in respostas] == [403, 403, 403, 403]
    assert respostas[0].json()["detail"] == "Este hackathon pertence a outra organização."
    assert linha_da_edicao(sql, h)["status"] == "INSCRICOES"


def test_dev_muda_a_fase_e_fica_registrado(client, cenario, usuario_no_banco):
    h = cenario.criar("INSCRICOES")
    dev = usuario_no_banco(papel="DEV", senha=None)

    resposta = transicionar(client, cenario, h, "INSCRICOES_ENCERRADAS", quem=dev)

    assert resposta.status_code == 200
    assert historico(client, cenario, h)["itens"][0]["usuario_id"] == str(dev["id"])


def test_edicao_inexistente_responde_404(client, cenario):
    inexistente = uuid4()

    respostas = [
        chamar(client, "GET", inexistente, quem=cenario.organizador),
        chamar(client, "GET", inexistente, "/historico", quem=cenario.organizador),
        transicionar(client, cenario, inexistente, "INSCRICOES_ENCERRADAS"),
        prorrogar(client, cenario, inexistente, "PROPOSTAS", iso(23)),
    ]

    assert [r.status_code for r in respostas] == [404, 404, 404, 404]


@pytest.mark.parametrize(
    "params", [{"limite": 0}, {"limite": 101}, {"deslocamento": -1}, {"limite": "x"}]
)
def test_historico_com_paginacao_invalida_responde_422(client, cenario, params):
    h = cenario.criar()

    resposta = chamar(client, "GET", h, "/historico", quem=cenario.organizador, params=params)

    assert resposta.status_code == 422


def test_historico_de_uma_edicao_nao_mostra_o_de_outra(client, cenario):
    primeira = cenario.criar("INSCRICOES")
    segunda = cenario.criar("INSCRICOES")
    transicionar(client, cenario, primeira, "INSCRICOES_ENCERRADAS")

    assert historico(client, cenario, primeira)["total"] == 1
    assert historico(client, cenario, segunda) == {
        "total": 0,
        "limite": 50,
        "deslocamento": 0,
        "itens": [],
    }
