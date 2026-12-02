"""BE-S6-11: pesos por comitê, ranking por trilha e privacidade da nota final (RF50, RF51, RN26).

A avaliação técnica (BE-S6-10) ainda não existe: as notas do Comitê Técnico entram por
`listar_notas_tecnicas`, que estes testes substituem por dados fabricados.
"""

from decimal import Decimal
from uuid import uuid4

import pytest

from tests.test_convites import com_token
from tests.test_resultado import CenarioResultado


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

    def nota_da_equipe(self, client, proposta_id, quem=None):
        equipe_id = self.sql("SELECT equipe_id FROM submissoes WHERE id = :s", s=proposta_id)[0][
            "equipe_id"
        ]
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
    from app.controllers.nota_final import NotasTecnicas

    def definir(dados):
        async def fake(db, hackathon_id):
            return {
                submissao_id: NotasTecnicas(designados, [Decimal(n) for n in notas])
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


def test_banco_recusa_pesos_que_nao_somam_cem(nota_final, sql):
    from sqlalchemy.exc import DBAPIError

    with pytest.raises(DBAPIError, match="ck_hackathon_pesos_nota_final"):
        sql(
            "UPDATE hackathon SET peso_comite_cientifico = 70, peso_comite_tecnico = 40"
            " WHERE id = :h",
            h=nota_final.hackathon_id,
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
    (trilha,) = corpo["trilhas"]
    assert len(trilha["projetos"]) == 2  # a reprovada não participa
    assert all(p["posicao"] is None for p in trilha["projetos"])
    assert all(p["composicao"]["nota_final"] is None for p in trilha["projetos"])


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


def test_ranking_separa_as_trilhas_por_tema(client, nota_final, tecnicas, sql):
    primeira, segunda, _ = nota_final.propostas
    outro_tema = sql(
        "INSERT INTO temas (hackathon_id, titulo, ativo) VALUES (:h, 'Água', true) RETURNING id",
        h=nota_final.hackathon_id,
    )[0]["id"]
    nota_final.definir_pesos(client, "50", "50")
    sql("UPDATE submissoes SET tema_id = :t WHERE id = :s", t=outro_tema, s=segunda)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (1, ["1"]), segunda: (1, ["1"])})

    trilhas = nota_final.ver_ranking(client).json()["trilhas"]
    assert len(trilhas) == 2
    assert [t["tema_titulo"] for t in trilhas] == ["Água", "Tema"]
    assert [[p["posicao"] for p in t["projetos"]] for t in trilhas] == [[1], [1]]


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
    from sqlalchemy.exc import DBAPIError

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
    assert corpo["visivel"] is True
    assert corpo["submissao_id"] == str(primeira)
    assert Decimal(corpo["composicao"]["nota_final"]) == Decimal("7.80")
    assert Decimal(corpo["composicao"]["peso_tecnico"]) == Decimal("60")
    # Sem posição nem nada das outras equipes ou dos avaliadores
    assert "posicao" not in resposta.text
    assert str(segunda) not in resposta.text
    for avaliador in nota_final.avaliadores:
        assert str(avaliador["id"]) not in resposta.text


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


def test_nota_incompleta_nunca_aparece_para_a_equipe(client, nota_final, tecnicas):
    """Mesmo liberada antes, uma nota que voltou a ter pendência não é mostrada pela metade."""
    primeira, segunda, _ = nota_final.propostas
    nota_final.definir_pesos(client)
    nota_final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])})
    nota_final.liberar(client)
    tecnicas({primeira: (3, ["6", "8"]), segunda: (2, ["10", "10"])})
    corpo = nota_final.nota_da_equipe(client, primeira).json()
    assert corpo["visivel"] is False
    assert corpo["composicao"] is None
