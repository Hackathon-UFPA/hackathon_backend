"""BE-S6-11: pesos por comitê, ranking por trilha e privacidade da nota final (RF50, RF51, RN26).

A avaliação técnica (BE-S6-10) ainda não existe: as notas do Comitê Técnico entram por
`listar_notas_tecnicas`, que estes testes substituem por dados fabricados.
"""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from app.controllers.nota_final import NotasTecnicas, TrilhaTecnica
from tests.test_convites import com_token
from tests.test_painel_mentor import organizacao
from tests.test_resultado import CenarioResultado

__all__ = ["organizacao"]  # fixture reaproveitada

IDEIAS = TrilhaTecnica("IDEIAS_INOVADORAS", "Ideias Inovadoras")
PRODUTOS = TrilhaTecnica("PRODUTOS_STARTUPS", "Produtos e Startups")


class CenarioNotaFinal(CenarioResultado):
    """Três propostas com média científica 9,00 / 7,68 / 5,00, resultado ainda não homologado."""

    @property
    def pesos(self):
        return f"/admin/hackathons/{self.hackathon_id}/nota-final/pesos"

    @property
    def ranking(self):
        return f"/admin/hackathons/{self.hackathon_id}/ranking"

    @property
    def visibilidade(self):
        return f"/admin/hackathons/{self.hackathon_id}/nota-final/visibilidade"

    def definir_pesos(self, client, cientifico="40", tecnico="60", quem=None):
        return client.put(
            self.pesos,
            json={"peso_comite_cientifico": cientifico, "peso_comite_tecnico": tecnico},
            headers=com_token((quem or self.organizador)["id"]),
        )

    def ver_ranking(self, client, quem=None):
        return client.get(self.ranking, headers=com_token((quem or self.organizador)["id"]))

    def liberar(self, client, visivel=True):
        return client.put(
            self.visibilidade,
            json={"visivel_para_equipes": visivel},
            headers=com_token(self.organizador["id"]),
        )

    def homologar_duas_primeiras(self, client):
        """Aprova as propostas de média 9,00 e 7,68; a de 5,00 fica reprovada."""
        self.avaliar_tudo()
        resposta = self.homologar(client, self.propostas[:2])
        assert resposta.status_code == 200, resposta.text

    def lider_da(self, proposta_id):
        return self.sql(
            "SELECT usuario_id FROM membros_equipe WHERE funcao = 'LIDER' AND equipe_id ="
            " (SELECT equipe_id FROM submissoes WHERE id = :s)",
            s=proposta_id,
        )[0]["usuario_id"]

    def equipe_da(self, proposta_id):
        return self.sql("SELECT equipe_id FROM submissoes WHERE id = :s", s=proposta_id)[0][
            "equipe_id"
        ]

    def nota_da_equipe(self, client, proposta_id, quem=None):
        equipe_id = self.equipe_da(proposta_id)
        quem_id = quem["id"] if quem else self.lider_da(proposta_id)
        return client.get(f"/equipes/{equipe_id}/nota-final", headers=com_token(quem_id))


@pytest.fixture
def nota_final(sql, usuario_no_banco):
    cenario = CenarioNotaFinal(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        cenario.limpar()


@pytest.fixture
def tecnicas(monkeypatch):
    """Substitui a fonte das notas técnicas: {submissao_id: (designados, [notas])}."""

    def definir(dados, classificacoes=None):
        classificacoes = classificacoes or {}

        async def fake(db, hackathon_id):
            return {
                submissao_id: NotasTecnicas(
                    designados,
                    [Decimal(n) for n in notas],
                    classificacoes.get(submissao_id, IDEIAS),
                )
                for submissao_id, (designados, notas) in dados.items()
            }

        monkeypatch.setattr("app.services.nota_final.listar_notas_tecnicas", fake)

    return definir


def _codigos(resposta):
    return [p["codigo"] for p in resposta.json()["pendencias"]]


# --- pesos ----------------------------------------------------------------------------------


def test_pesos_nascem_sem_valor_padrao(client, nota_final):
    resposta = client.get(nota_final.pesos, headers=com_token(nota_final.organizador["id"]))
    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == {
        "hackathon_id": str(nota_final.hackathon_id),
        "peso_comite_cientifico": None,
        "peso_comite_tecnico": None,
        "travados": False,
    }


def test_organizador_define_os_pesos(client, nota_final, sql):
    resposta = nota_final.definir_pesos(client, "33.33", "66.67")
    assert resposta.status_code == 200, resposta.text
    assert Decimal(resposta.json()["peso_comite_cientifico"]) == Decimal("33.33")
    linha = sql(
        "SELECT peso_comite_cientifico, peso_comite_tecnico FROM hackathon WHERE id = :h",
        h=nota_final.hackathon_id,
    )[0]
    assert (linha["peso_comite_cientifico"], linha["peso_comite_tecnico"]) == (
        Decimal("33.33"),
        Decimal("66.67"),
    )


@pytest.mark.parametrize(
    ("cientifico", "tecnico"), [("50", "49"), ("60", "60"), ("-5", "105"), ("33.333", "66.667")]
)
def test_pesos_que_nao_somam_cem_ou_invalidos_dao_422(client, nota_final, cientifico, tecnico):
    assert nota_final.definir_pesos(client, cientifico, tecnico).status_code == 422


@pytest.mark.parametrize(
    ("cientifico", "tecnico"),
    [("70", "40"), ("-1", "101"), (None, "0"), (None, "100"), ("0", None), ("100", None)],
)
def test_banco_recusa_pesos_invalidos(nota_final, sql, cientifico, tecnico):
    with pytest.raises(DBAPIError, match="ck_hackathon_pesos_nota_final"):
        sql(
            "UPDATE hackathon SET peso_comite_cientifico = :cientifico,"
            " peso_comite_tecnico = :tecnico WHERE id = :h",
            h=nota_final.hackathon_id,
            cientifico=Decimal(cientifico) if cientifico is not None else None,
            tecnico=Decimal(tecnico) if tecnico is not None else None,
        )


@pytest.mark.parametrize("papel", ["COMITE_CIENTIFICO", "COMITE_TECNICO", "PARTICIPANTE", "MENTOR"])
def test_so_o_organizador_mexe_nos_pesos_e_no_ranking(client, nota_final, usuario_no_banco, papel):
    intruso = usuario_no_banco(papel=papel, senha=None)
    assert nota_final.definir_pesos(client, quem=intruso).status_code == 403
    assert nota_final.ver_ranking(client, quem=intruso).status_code == 403
    assert client.get(nota_final.pesos, headers=com_token(intruso["id"])).status_code == 403
    resposta = client.put(
        nota_final.visibilidade,
        json={"visivel_para_equipes": True},
        headers=com_token(intruso["id"]),
    )
    assert resposta.status_code == 403


def test_pesos_exigem_token(client, nota_final):
    assert client.put(nota_final.pesos, json={}).status_code == 401
    assert client.get(nota_final.ranking).status_code == 401


def test_organizador_de_outra_organizacao_nao_acessa_nota_final(
    client, nota_final, organizacao, sql, usuario_no_banco
):
    org_a, org_b = organizacao(), organizacao()
    intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql(
        "UPDATE hackathon SET organizacao_id = :o WHERE id = :h", o=org_a, h=nota_final.hackathon_id
    )
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org_b, u=intruso["id"])
    headers = com_token(intruso["id"])

    assert nota_final.ver_ranking(client, quem=intruso).status_code == 403
    assert nota_final.definir_pesos(client, quem=intruso).status_code == 403
    assert client.get(nota_final.pesos, headers=headers).status_code == 403
    assert (
        client.put(
            nota_final.visibilidade, json={"visivel_para_equipes": True}, headers=headers
        ).status_code
        == 403
    )


def test_pesos_travam_com_avaliacao_iniciada(client, nota_final):
    assert nota_final.definir_pesos(client, "40", "60").status_code == 200
    nota_final.avaliar_tudo()
    # Mudar é recusado; reenviar o mesmo valor é idempotente
    mudanca = nota_final.definir_pesos(client, "50", "50")
    assert mudanca.status_code == 409
    mesmo = nota_final.definir_pesos(client, "40", "60")
    assert mesmo.status_code == 200
    assert mesmo.json()["travados"] is True


def test_rascunho_de_avaliacao_tambem_trava_os_pesos(client, nota_final):
    nota_final.avaliar(nota_final.propostas[0], nota_final.avaliadores[0], "5", status="RASCUNHO")
    assert nota_final.definir_pesos(client).status_code == 409
    corpo = client.get(nota_final.pesos, headers=com_token(nota_final.organizador["id"])).json()
    assert corpo["travados"] is True
    assert corpo["peso_comite_cientifico"] is None
    assert corpo["peso_comite_tecnico"] is None
    assert "PESOS_NAO_CONFIGURADOS" in _codigos(nota_final.ver_ranking(client))
    assert nota_final.liberar(client).status_code == 409


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_hackathon_encerrado_trava_os_pesos(client, nota_final, status):
    nota_final.definir_status(status)
    assert nota_final.definir_pesos(client).status_code == 409


def test_pesos_de_hackathon_inexistente_dao_404(client, nota_final):
    resposta = client.put(
        f"/admin/hackathons/{uuid4()}/nota-final/pesos",
        json={"peso_comite_cientifico": "50", "peso_comite_tecnico": "50"},
        headers=com_token(nota_final.organizador["id"]),
    )
    assert resposta.status_code == 404


# --- ranking --------------------------------------------------------------------------------


def test_ranking_antes_de_tudo_so_aponta_pendencias(client, nota_final):
    resposta = nota_final.ver_ranking(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["pode_liberar_para_equipes"] is False
    assert corpo["trilhas"] == []
    assert _codigos(resposta) == ["PESOS_NAO_CONFIGURADOS", "RESULTADO_NAO_HOMOLOGADO"]


def test_ranking_sem_nota_tecnica_deixa_projetos_sem_posicao(client, nota_final):
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    resposta = nota_final.ver_ranking(client)
    corpo = resposta.json()
    assert corpo["homologado"] is True
    assert _codigos(resposta) == ["AVALIACAO_TECNICA_PENDENTE"] * 2
    assert corpo["trilhas"] == []
    assert corpo["projetos_nao_aprovados"] == []
    pendentes = corpo["projetos_pendentes"]
    assert {p["submissao_id"] for p in pendentes} == set(map(str, nota_final.propostas[:2]))
    assert all(p["posicao"] is None for p in pendentes)
    assert all(p["composicao"]["nota_final"] is None for p in pendentes)
    assert {p["tema_titulo"] for p in pendentes} == {"Tema"}


def test_ranking_com_notas_tecnicas_compoe_e_ordena(client, nota_final, tecnicas):
    primeira, segunda, reprovada = nota_final.propostas
    nota_final.definir_pesos(client, "40", "60")
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"]), reprovada: (2, ["10", "10"])})

    resposta = nota_final.ver_ranking(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["pendencias"] == []
    assert corpo["pode_liberar_para_equipes"] is True
    (trilha,) = corpo["trilhas"]
    ids = [p["submissao_id"] for p in trilha["projetos"]]
    # segunda: (7,68 x 40 + 10 x 60) / 100 = 9,072 -> 9,07; primeira: (9 x 40 + 7 x 60) / 100 = 7,80
    assert ids == [str(segunda), str(primeira)]
    assert [p["posicao"] for p in trilha["projetos"]] == [1, 2]
    composicoes = [p["composicao"] for p in trilha["projetos"]]
    assert [Decimal(c["nota_final"]) for c in composicoes] == [Decimal("9.07"), Decimal("7.80")]
    assert [Decimal(c["nota_cientifica"]) for c in composicoes] == [
        Decimal("7.68"),
        Decimal("9.00"),
    ]
    assert [Decimal(c["nota_tecnica"]) for c in composicoes] == [Decimal("10.00"), Decimal("7.00")]
    assert str(reprovada) not in resposta.text  # só quem foi aprovado entra no ranking


def test_ranking_agrupa_na_mesma_trilha_projetos_de_temas_distintos(
    client, nota_final, tecnicas, sql
):
    primeira, segunda, _ = nota_final.propostas
    outro_tema = sql(
        "INSERT INTO temas (hackathon_id, titulo, ativo) VALUES (:h, 'Água', true) RETURNING id",
        h=nota_final.hackathon_id,
    )[0]["id"]
    nota_final.definir_pesos(client, "50", "50")
    sql("UPDATE submissoes SET tema_id = :t WHERE id = :s", t=outro_tema, s=segunda)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["1", "1"]), segunda: (2, ["1", "1"])})

    (trilha,) = nota_final.ver_ranking(client).json()["trilhas"]
    assert trilha["codigo"] == IDEIAS.codigo
    assert trilha["titulo"] == IDEIAS.titulo
    assert [p["tema_titulo"] for p in trilha["projetos"]] == ["Tema", "Água"]
    assert [p["posicao"] for p in trilha["projetos"]] == [1, 2]


def test_classificacao_tecnica_pendente_bloqueia_posicoes_e_liberacao(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])}, {segunda: None})

    resposta = nota_final.ver_ranking(client)
    assert _codigos(resposta) == ["CLASSIFICACAO_TECNICA_PENDENTE"]
    corpo = resposta.json()
    (trilha,) = corpo["trilhas"]
    assert trilha["projetos"][0]["posicao"] is None
    (pendente,) = corpo["projetos_pendentes"]
    assert pendente["submissao_id"] == str(segunda)
    assert pendente["composicao"]["nota_final"] is None
    assert corpo["pode_liberar_para_equipes"] is False
    assert nota_final.liberar(client).status_code == 409


def test_projeto_tecnicamente_nao_aprovado_fica_fora_da_trilha(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas(
        {primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])},
        {primeira: PRODUTOS, segunda: "NAO_APROVADO"},
    )
    corpo = nota_final.ver_ranking(client).json()
    assert corpo["pendencias"] == []
    (trilha,) = corpo["trilhas"]
    assert trilha["codigo"] == PRODUTOS.codigo
    assert [p["submissao_id"] for p in trilha["projetos"]] == [str(primeira)]
    (nao_aprovado,) = corpo["projetos_nao_aprovados"]
    assert nao_aprovado["submissao_id"] == str(segunda)
    assert nao_aprovado["posicao"] is None
    assert nota_final.liberar(client).status_code == 200
    assert nota_final.nota_da_equipe(client, segunda).json()["visivel"] is True


def test_ranking_nao_expoe_avaliadores_nem_notas_individuais(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    texto = nota_final.ver_ranking(client).text
    for avaliador in nota_final.avaliadores:
        assert str(avaliador["id"]) not in texto
        assert avaliador["email"] not in texto
    for chave in ("avaliador", "comentarios", "parecer", "recomendacao"):
        assert chave not in texto


def test_ranking_de_hackathon_inexistente_da_404(client, nota_final):
    resposta = client.get(
        f"/admin/hackathons/{uuid4()}/ranking", headers=com_token(nota_final.organizador["id"])
    )
    assert resposta.status_code == 404


# --- visibilidade para as equipes (RN26) ----------------------------------------------------


def test_equipe_nao_ve_nada_antes_da_liberacao(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    corpo = nota_final.nota_da_equipe(client, primeira).json()
    assert corpo["visivel"] is False
    assert corpo["composicao"] is None
    assert corpo["submissao_id"] is None


def test_liberar_exige_pesos_e_nenhuma_pendencia(client, nota_final, tecnicas):
    assert nota_final.liberar(client).status_code == 409  # sem pesos
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    assert nota_final.liberar(client).status_code == 409  # técnica pendente
    primeira, segunda, _ = nota_final.propostas
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    assert nota_final.liberar(client).status_code == 200


def test_banco_recusa_liberar_sem_pesos(nota_final, sql):
    with pytest.raises(DBAPIError, match="ck_hackathon_nota_final_visivel"):
        sql(
            "UPDATE hackathon SET nota_final_visivel_equipes = true WHERE id = :h",
            h=nota_final.hackathon_id,
        )


def test_equipe_ve_so_a_composicao_da_propria_nota(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client, "40", "60")
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    assert nota_final.liberar(client).status_code == 200

    resposta = nota_final.nota_da_equipe(client, primeira)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert set(corpo) == {
        "equipe_id",
        "hackathon_id",
        "visivel",
        "submissao_id",
        "titulo",
        "composicao",
    }
    assert corpo["equipe_id"] == str(nota_final.equipe_da(primeira))
    assert corpo["hackathon_id"] == str(nota_final.hackathon_id)
    assert corpo["visivel"] is True
    assert corpo["submissao_id"] == str(primeira)
    composicao = corpo["composicao"]
    assert set(composicao) == {
        "nota_cientifica",
        "peso_cientifico",
        "nota_tecnica",
        "peso_tecnico",
        "avaliacoes_tecnicas",
        "nota_final",
    }
    assert Decimal(composicao["nota_final"]) == Decimal("7.80")
    assert Decimal(composicao["peso_tecnico"]) == Decimal("60")
    assert str(nota_final.equipe_da(segunda)) not in resposta.text
    assert str(segunda) not in resposta.text
    for avaliador in nota_final.avaliadores:
        assert str(avaliador["id"]) not in resposta.text
        assert avaliador["email"] not in resposta.text


def test_equipe_nao_aprovada_nao_ve_nota_final(client, nota_final, tecnicas):
    primeira, segunda, reprovada = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    assert nota_final.liberar(client).status_code == 200
    assert nota_final.nota_da_equipe(client, reprovada).json()["visivel"] is False


def test_quem_nao_e_da_equipe_nao_consulta_a_nota(client, nota_final, usuario_no_banco, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    nota_final.liberar(client)
    de_outra_equipe = {"id": nota_final.lider_da(segunda)}
    estranho = usuario_no_banco(senha=None)
    assert nota_final.nota_da_equipe(client, primeira, quem=de_outra_equipe).status_code == 403
    assert nota_final.nota_da_equipe(client, primeira, quem=estranho).status_code == 403
    equipe_id = nota_final.sql("SELECT equipe_id FROM submissoes WHERE id = :s", s=primeira)[0][
        "equipe_id"
    ]
    assert client.get(f"/equipes/{equipe_id}/nota-final").status_code == 401


def test_ocultar_de_novo_esconde_a_nota(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    nota_final.liberar(client)
    assert nota_final.nota_da_equipe(client, primeira).json()["visivel"] is True
    assert nota_final.liberar(client, visivel=False).status_code == 200
    assert nota_final.nota_da_equipe(client, primeira).json()["visivel"] is False


def test_pendencia_reaberta_bloqueia_divulgacao_para_todas_equipes(client, nota_final, tecnicas):
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    assert nota_final.liberar(client).status_code == 200
    tecnicas({primeira: (3, ["6", "8"]), segunda: (2, ["10", "10"])})
    assert nota_final.liberar(client).status_code == 409
    assert nota_final.ver_ranking(client).json()["visivel_para_equipes"] is False
    for proposta in (primeira, segunda):
        corpo = nota_final.nota_da_equipe(client, proposta).json()
        assert corpo["visivel"] is False
        assert corpo["composicao"] is None
