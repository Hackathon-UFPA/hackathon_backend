"""BE-S6-12 (RF52, RF53, RN14, RN20, RN22, RN26): homologação do resultado técnico definitivo,
divulgação dos resultados autorizados e aviso às equipes pela central de notificações.

A maior parte usa o cenário da nota final, com as notas técnicas fabricadas. Os testes do fim
usam avaliações técnicas reais para conferir pareceres anônimos e os bloqueios da edição.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from app.const.enums import TipoNotificacao
from app.services.notificacao import notificar
from tests.test_avaliacao_tecnica import CenarioAvaliacaoTecnica
from tests.test_convites import com_token
from tests.test_nota_final import IDEIAS, PRODUTOS, CenarioNotaFinal, tecnicas
from tests.test_painel_mentor import organizacao

__all__ = ["organizacao", "tecnicas"]  # fixtures reaproveitadas


class CenarioResultadoFinal(CenarioNotaFinal):
    """Propostas com média científica 9,00 / 7,68 / 5,00; as duas primeiras são aprovadas."""

    @property
    def final(self):
        return f"/admin/hackathons/{self.hackathon_id}/resultado-final"

    def consultar_final(self, client, quem=None):
        return client.get(self.final, headers=com_token((quem or self.organizador)["id"]))

    def homologar_final(self, client, corpo=None, quem=None):
        return client.post(
            f"{self.final}/homologar",
            json=corpo,
            headers=com_token((quem or self.organizador)["id"]),
        )

    def publico_final(self, client, hackathon_id=None):
        return client.get(f"/hackathons/{hackathon_id or self.hackathon_id}/resultado-final")

    def painel(self, client, proposta_id, quem=None):
        quem_id = quem["id"] if quem else self.lider_da(proposta_id)
        return client.get(
            f"/equipes/{self.equipe_da(proposta_id)}/resultado-final", headers=com_token(quem_id)
        )

    def preparar(self, client, tecnicas, classificacoes=None):
        """Pesos 40/60, resultado científico homologado e avaliações técnicas completas:
        primeira = 9,00 e 7,00 -> 7,80; segunda = 7,68 e 10,00 -> 9,07."""
        primeira, segunda, _ = self.propostas
        assert self.definir_pesos(client, "40", "60").status_code == 200
        self.homologar_duas_primeiras(client)
        tecnicas({primeira: (2, ["6", "8"]), segunda: (2, ["10", "10"])}, classificacoes)

    def homologacoes_finais(self):
        return self.sql(
            "SELECT * FROM homologacoes_resultado_final WHERE hackathon_id = :h",
            h=self.hackathon_id,
        )

    def resultados_finais(self):
        return self.sql(
            "SELECT * FROM resultados_projeto_final WHERE hackathon_id = :h ORDER BY posicao",
            h=self.hackathon_id,
        )

    def avisos_finais(self):
        return self.sql(
            "SELECT * FROM notificacoes WHERE tipo = 'RESULTADO_FINAL'"
            " AND (dados->>'hackathon_id')::uuid = :h",
            h=self.hackathon_id,
        )

    def incluir_integrante(self, proposta_id):
        usuario = self.usuario_no_banco(senha=None)
        self.sql(
            "INSERT INTO membros_equipe (equipe_id, usuario_id, hackathon_id, funcao)"
            " VALUES (:e, :u, :h, 'DESENVOLVEDOR')",
            e=self.equipe_da(proposta_id),
            u=usuario["id"],
            h=self.hackathon_id,
        )
        return usuario

    def limpar(self):
        # resultados_projeto_final sai em cascata com a homologação
        self.sql(
            "DELETE FROM homologacoes_resultado_final WHERE hackathon_id = :h", h=self.hackathon_id
        )
        super().limpar()


@pytest.fixture
def final(sql, usuario_no_banco):
    cenario = CenarioResultadoFinal(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        cenario.limpar()


def _codigos(resposta):
    return {p["codigo"] for p in resposta.json()["pendencias"]}


def _minhas(client, usuario_id, tipo="RESULTADO_FINAL"):
    resposta = client.get("/me/notificacoes", params={"tipo": tipo}, headers=com_token(usuario_id))
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


# --- antes da homologação: nada é divulgado ---------------------------------------------------


def test_antes_de_tudo_so_aponta_pendencias_e_nada_e_divulgado(client, final):
    resposta = final.consultar_final(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["homologado"] is False
    assert corpo["pode_homologar"] is False
    assert {"PESOS_NAO_CONFIGURADOS", "RESULTADO_NAO_HOMOLOGADO"} <= _codigos(resposta)
    assert final.homologar_final(client).status_code == 409
    assert final.homologacoes_finais() == []

    publico = final.publico_final(client)
    assert publico.status_code == 200
    assert publico.json()["divulgado"] is False
    assert publico.json()["trilhas"] == []
    painel = final.painel(client, final.propostas[0])
    assert painel.status_code == 200
    assert painel.json()["divulgado"] is False
    assert painel.json()["situacao"] is None
    assert painel.json()["pareceres"] == []


def test_avaliacao_tecnica_incompleta_impede_homologar(client, final, tecnicas):
    primeira, segunda, _ = final.propostas
    final.definir_pesos(client)
    final.homologar_duas_primeiras(client)
    tecnicas({primeira: (2, ["6"]), segunda: (2, ["10", "10"])})

    previa = final.consultar_final(client)
    assert _codigos(previa) == {"AVALIACAO_TECNICA_PENDENTE"}
    assert previa.json()["pode_homologar"] is False
    assert all(p["posicao"] is None for p in previa.json()["projetos"])
    resposta = final.homologar_final(client)
    assert resposta.status_code == 409
    assert "pendência" in resposta.json()["detail"]
    assert final.homologacoes_finais() == []
    assert final.avisos_finais() == []
    assert final.painel(client, primeira).json()["divulgado"] is False


def test_classificacao_tecnica_sem_maioria_impede_homologar(client, final, tecnicas):
    primeira, segunda, _ = final.propostas
    final.preparar(client, tecnicas, {primeira: None})
    assert _codigos(final.consultar_final(client)) == {"CLASSIFICACAO_TECNICA_PENDENTE"}
    assert final.homologar_final(client).status_code == 409
    assert final.homologacoes_finais() == []


def test_sem_projeto_aprovado_nao_ha_o_que_homologar(client, final, tecnicas):
    final.definir_pesos(client)
    final.avaliar_tudo()
    assert final.homologar(client, []).status_code == 200
    tecnicas({})
    assert _codigos(final.consultar_final(client)) == {"SEM_PROJETOS"}
    assert final.homologar_final(client).status_code == 409


def test_hackathon_cancelado_nao_homologa(client, final, tecnicas, sql):
    final.preparar(client, tecnicas)
    sql("UPDATE hackathon SET status = 'CANCELADO' WHERE id = :h", h=final.hackathon_id)
    assert "HACKATHON_CANCELADO" in _codigos(final.consultar_final(client))
    assert final.homologar_final(client).status_code == 409


# --- homologação: retrato, auditoria e imutabilidade -------------------------------------------


def test_homologa_grava_retrato_com_auditoria(client, final, tecnicas):
    primeira, segunda, reprovada = final.propostas
    final.preparar(client, tecnicas)
    previa = final.consultar_final(client).json()
    assert previa["pode_homologar"] is True
    assert [p["submissao_id"] for p in previa["projetos"]] == [str(segunda), str(primeira)]
    assert [p["posicao"] for p in previa["projetos"]] == [1, 2]

    resposta = final.homologar_final(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["homologado"] is True
    assert corpo["pode_homologar"] is False
    assert corpo["homologado_por"] == str(final.organizador["id"])
    assert corpo["homologado_em"] is not None
    assert corpo["divulgar_posicoes"] is False
    assert Decimal(corpo["peso_comite_cientifico"]) == Decimal("40")
    assert Decimal(corpo["peso_comite_tecnico"]) == Decimal("60")
    assert (corpo["total_projetos"], corpo["total_classificados"]) == (2, 2)
    assert corpo["total_nao_aprovados"] == 0
    assert corpo["total_notificacoes"] == 2  # um líder por equipe
    projetos = corpo["projetos"]
    assert [p["submissao_id"] for p in projetos] == [str(segunda), str(primeira)]
    assert [p["posicao"] for p in projetos] == [1, 2]
    assert {p["trilha_codigo"] for p in projetos} == {IDEIAS.codigo}
    assert [Decimal(p["composicao"]["nota_final"]) for p in projetos] == [
        Decimal("9.07"),
        Decimal("7.80"),
    ]
    assert str(reprovada) not in resposta.text
    # O GET devolve o mesmo retrato
    assert final.consultar_final(client).json() == corpo

    (homologacao,) = final.homologacoes_finais()
    assert homologacao["homologado_por"] == final.organizador["id"]
    assert homologacao["total_notificacoes"] == 2
    linhas = final.resultados_finais()
    assert [linha["submissao_id"] for linha in linhas] == [segunda, primeira]
    assert all(linha["situacao"] == "CLASSIFICADO" for linha in linhas)


def test_homologar_de_novo_responde_409_e_nao_muda_nada(client, final, tecnicas):
    final.preparar(client, tecnicas)
    primeira = final.homologar_final(client).json()
    segunda = final.homologar_final(client, {"divulgar_posicoes": True})
    assert segunda.status_code == 409
    assert "já foi homologado" in segunda.json()["detail"]
    assert final.consultar_final(client).json() == primeira
    assert len(final.avisos_finais()) == 2


def test_retrato_e_imutavel_no_banco(client, final, tecnicas, sql):
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200
    with pytest.raises(DBAPIError, match="resultado_final_imutavel"):
        sql(
            "UPDATE homologacoes_resultado_final SET divulgar_posicoes = true"
            " WHERE hackathon_id = :h",
            h=final.hackathon_id,
        )
    with pytest.raises(DBAPIError, match="resultado_final_imutavel"):
        sql(
            "UPDATE resultados_projeto_final SET nota_final = 10 WHERE hackathon_id = :h",
            h=final.hackathon_id,
        )


def test_resultado_divulgado_nao_muda_com_dados_posteriores(client, final, tecnicas):
    primeira, segunda, _ = final.propostas
    final.preparar(client, tecnicas)
    final.nomear(segunda, "Equipe Original")
    # O nome que vale é o do retrato científico; renomear depois não altera a divulgação
    antes = final.homologar_final(client).json()
    publico_antes = final.publico_final(client).json()
    final.nomear(segunda, "Nome Novo")
    tecnicas({primeira: (2, ["0", "0"]), segunda: (2, ["0", "0"])})
    assert final.consultar_final(client).json() == antes
    assert final.publico_final(client).json() == publico_antes
    assert "Nome Novo" not in final.publico_final(client).text


def test_banco_recusa_projeto_fora_do_resultado_cientifico(client, final, tecnicas, sql):
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200
    (homologacao,) = final.homologacoes_finais()
    fks = "resultados_projeto_final_submissao_id_fkey|fk_resultados_projeto_final_submissao"
    with pytest.raises(DBAPIError, match=fks):
        sql(
            "INSERT INTO resultados_projeto_final (homologacao_id, hackathon_id, submissao_id,"
            " equipe_id, situacao, nota_cientifica, nota_tecnica, nota_final,"
            " avaliacoes_tecnicas, pareceres) VALUES (:hom, :h, :s, :e, 'NAO_APROVADO',"
            " 5, 5, 5, 1, '[]')",
            hom=homologacao["id"],
            h=final.hackathon_id,
            s=uuid4(),
            e=final.equipe_da(final.propostas[2]),
        )


@pytest.mark.parametrize(
    ("trilha", "posicao"), [(None, 1), ("IDEIAS_INOVADORAS", None), ("IDEIAS_INOVADORAS", 0)]
)
def test_banco_exige_trilha_e_posicao_coerentes_com_a_situacao(
    client, final, tecnicas, sql, trilha, posicao
):
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200
    sql("DELETE FROM resultados_projeto_final WHERE submissao_id = :s", s=final.propostas[0])
    (homologacao,) = final.homologacoes_finais()
    with pytest.raises(DBAPIError, match="ck_resultados_projeto_final_situacao"):
        sql(
            "INSERT INTO resultados_projeto_final (homologacao_id, hackathon_id, submissao_id,"
            " equipe_id, situacao, trilha_codigo, trilha_titulo, posicao, nota_cientifica,"
            " nota_tecnica, nota_final, avaliacoes_tecnicas, pareceres) VALUES (:hom, :h, :s,"
            " :e, 'CLASSIFICADO', :t, 'Trilha', :p, 9, 7, 7.8, 2, '[]')",
            hom=homologacao["id"],
            h=final.hackathon_id,
            s=final.propostas[0],
            e=final.equipe_da(final.propostas[0]),
            t=trilha,
            p=posicao,
        )


# --- trilhas e situação -----------------------------------------------------------------------


def test_projeto_tecnicamente_nao_aprovado_fica_sem_trilha_e_fora_do_publico(
    client, final, tecnicas
):
    primeira, segunda, _ = final.propostas
    final.preparar(client, tecnicas, {primeira: PRODUTOS, segunda: "NAO_APROVADO"})
    corpo = final.homologar_final(client).json()
    assert (corpo["total_classificados"], corpo["total_nao_aprovados"]) == (1, 1)
    classificado, nao_aprovado = corpo["projetos"]
    assert classificado["submissao_id"] == str(primeira)
    assert (classificado["trilha_codigo"], classificado["posicao"]) == (PRODUTOS.codigo, 1)
    assert nao_aprovado["submissao_id"] == str(segunda)
    assert nao_aprovado["situacao"] == "NAO_APROVADO"
    assert (nao_aprovado["trilha_codigo"], nao_aprovado["posicao"]) == (None, None)

    publico = final.publico_final(client).json()
    assert [t["codigo"] for t in publico["trilhas"]] == [PRODUTOS.codigo]
    assert str(segunda) not in final.publico_final(client).text

    painel = final.painel(client, segunda).json()
    assert painel["situacao"] == "NAO_APROVADO"
    assert painel["trilha_codigo"] is None
    assert Decimal(painel["composicao"]["nota_final"]) == Decimal("9.07")


# --- divulgação pública (sem notas nem pareceres) ---------------------------------------------


def test_publico_lista_classificados_sem_notas_e_sem_posicao_por_padrao(client, final, tecnicas):
    primeira, segunda, _ = final.propostas
    final.nomear(primeira, "Alfa")
    final.nomear(segunda, "Beta")
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200

    resposta = final.publico_final(client)
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["divulgado"] is True
    assert corpo["posicoes_divulgadas"] is False
    (trilha,) = corpo["trilhas"]
    assert set(trilha) == {"codigo", "titulo", "projetos"}
    # Sem posição autorizada, a ordem é alfabética (a 1ª colocada é a Beta)
    assert [p["equipe"] for p in trilha["projetos"]] == ["Alfa", "Beta"]
    for projeto in trilha["projetos"]:
        assert set(projeto) == {"submissao_id", "equipe", "titulo", "tema", "posicao"}
        assert projeto["posicao"] is None
    for proibido in ("nota", "parecer", "composicao", "9.07", "7.80"):
        assert proibido not in resposta.text


def test_posicao_so_aparece_quando_o_organizador_autoriza(client, final, tecnicas):
    primeira, segunda, _ = final.propostas
    final.nomear(primeira, "Alfa")
    final.nomear(segunda, "Beta")
    final.preparar(client, tecnicas)
    assert final.homologar_final(client, {"divulgar_posicoes": True}).status_code == 200

    (trilha,) = final.publico_final(client).json()["trilhas"]
    assert [(p["equipe"], p["posicao"]) for p in trilha["projetos"]] == [("Beta", 1), ("Alfa", 2)]
    assert final.painel(client, segunda).json()["posicao"] == 1
    (aviso,) = _minhas(client, final.lider_da(segunda))
    assert aviso["dados"]["posicao"] == 1
    assert "1º lugar" in aviso["mensagem"]


def test_corpo_com_campo_desconhecido_responde_422(client, final, tecnicas):
    final.preparar(client, tecnicas)
    assert final.homologar_final(client, {"publicar_notas": True}).status_code == 422
    assert final.homologacoes_finais() == []


def test_hackathon_inexistente_responde_404(client, final):
    outro = uuid4()
    assert final.publico_final(client, outro).status_code == 404
    dev = final.usuario_no_banco(papel="DEV", senha=None)
    headers = com_token(dev["id"])
    assert client.get(
        f"/admin/hackathons/{outro}/resultado-final", headers=headers
    ).status_code in (
        403,
        404,
    )


# --- painel privado da equipe -----------------------------------------------------------------


def test_painel_da_equipe_mostra_so_o_proprio_resultado(client, final, tecnicas):
    primeira, segunda, _ = final.propostas
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200

    resposta = final.painel(client, primeira)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["divulgado"] is True
    assert corpo["situacao"] == "CLASSIFICADO"
    assert (corpo["trilha_codigo"], corpo["trilha_titulo"]) == (IDEIAS.codigo, IDEIAS.titulo)
    assert corpo["posicao"] is None  # posições não autorizadas
    composicao = corpo["composicao"]
    assert Decimal(composicao["nota_cientifica"]) == Decimal("9.00")
    assert Decimal(composicao["nota_tecnica"]) == Decimal("7.00")
    assert Decimal(composicao["nota_final"]) == Decimal("7.80")
    assert composicao["avaliacoes_tecnicas"] == 2
    assert str(segunda) not in resposta.text
    assert str(final.equipe_da(segunda)) not in resposta.text


def test_quem_nao_e_da_equipe_nao_ve_o_painel(client, final, tecnicas, usuario_no_banco):
    primeira, segunda, _ = final.propostas
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200
    de_outra_equipe = {"id": final.lider_da(segunda)}
    assert final.painel(client, primeira, quem=de_outra_equipe).status_code == 403
    assert final.painel(client, primeira, quem=usuario_no_banco(senha=None)).status_code == 403
    assert client.get(f"/equipes/{final.equipe_da(primeira)}/resultado-final").status_code == 401
    dev = usuario_no_banco(papel="DEV", senha=None)
    assert final.painel(client, primeira, quem=dev).status_code == 200


def test_equipe_reprovada_no_resultado_cientifico_nao_tem_resultado_final(client, final, tecnicas):
    _, _, reprovada = final.propostas
    final.preparar(client, tecnicas)
    assert final.homologar_final(client).status_code == 200
    assert final.painel(client, reprovada).status_code == 404


# --- notificação na central -------------------------------------------------------------------


def test_avisa_todos_os_integrantes_na_central_sem_nota_nem_parecer(client, final, tecnicas):
    primeira, segunda, reprovada = final.propostas
    colega = final.incluir_integrante(primeira)
    final.preparar(client, tecnicas)
    antes = client.get(
        "/me/notificacoes/nao-lidas/contagem", headers=com_token(colega["id"])
    ).json()["nao_lidas"]
    corpo = final.homologar_final(client).json()
    assert corpo["total_notificacoes"] == 3

    for usuario_id in (final.lider_da(primeira), colega["id"]):
        (aviso,) = _minhas(client, usuario_id)
        assert aviso["tipo"] == "RESULTADO_FINAL"
        assert aviso["titulo"] == "Resultado final do hackathon"
        assert aviso["lida_em"] is None
        assert aviso["referencia"]["tipo"] == "HOMOLOGACAO_RESULTADO_FINAL"
        assert aviso["dados"] == {
            "hackathon_id": str(final.hackathon_id),
            "equipe_id": str(final.equipe_da(primeira)),
            "submissao_id": str(primeira),
            "situacao": "CLASSIFICADO",
            "trilha_codigo": IDEIAS.codigo,
            "trilha_titulo": IDEIAS.titulo,
            "posicao": None,
        }
        assert "Ideias Inovadoras" in aviso["mensagem"]
        assert "/resultado-final" in aviso["mensagem"]
        assert "7.80" not in aviso["mensagem"]
    contagem = client.get("/me/notificacoes/nao-lidas/contagem", headers=com_token(colega["id"]))
    assert contagem.json()["nao_lidas"] == antes + 1
    # A equipe reprovada na fase científica e o Organizador não recebem o aviso final
    assert _minhas(client, final.lider_da(reprovada)) == []
    assert _minhas(client, final.organizador["id"]) == []
    # Uma linha por integrante, com a chave da homologação por equipe
    avisos = final.avisos_finais()
    assert len(avisos) == 3
    assert {a["chave_idempotencia"] for a in avisos} == {
        f"resultado_final:{a['referencia_id']}:{a['dados']['equipe_id']}" for a in avisos
    }


def test_falha_ao_notificar_desfaz_a_homologacao(client, final, tecnicas, monkeypatch):
    final.preparar(client, tecnicas)

    async def falha(*_, **__):
        raise RuntimeError("falha ao notificar")

    monkeypatch.setattr("app.services.resultado_final.criar_notificacoes_do_resultado_final", falha)
    with pytest.raises(RuntimeError):
        final.homologar_final(client)
    assert final.homologacoes_finais() == []
    assert final.resultados_finais() == []
    assert final.publico_final(client).json()["divulgado"] is False


def test_falha_depois_do_aviso_desfaz_tambem_as_notificacoes(client, final, tecnicas, monkeypatch):
    """Rollback da notificação: os avisos já criados na transação somem com a homologação."""
    final.preparar(client, tecnicas)

    async def falha(*_, **__):
        raise RuntimeError("falha ao gravar o retrato")

    monkeypatch.setattr("app.services.resultado_final.adicionar_homologacao_final", falha)
    with pytest.raises(RuntimeError):
        final.homologar_final(client)
    assert final.avisos_finais() == []
    assert final.homologacoes_finais() == []
    assert _minhas(client, final.lider_da(final.propostas[0])) == []

    monkeypatch.undo()
    tecnicas_de_novo = {final.propostas[0]: (2, ["6", "8"]), final.propostas[1]: (2, ["10", "10"])}
    tecnicas(tecnicas_de_novo)
    assert final.homologar_final(client).status_code == 200
    assert len(final.avisos_finais()) == 2


@pytest.mark.unit
def test_notificar_nao_aceita_o_aviso_do_resultado_final():
    with pytest.raises(ValueError, match="criado atomicamente"):
        asyncio.run(
            notificar(None, [uuid4()], TipoNotificacao.RESULTADO_FINAL, "T", "M", chave="x")
        )


# --- permissões -------------------------------------------------------------------------------


@pytest.mark.parametrize("papel", ["COMITE_CIENTIFICO", "COMITE_TECNICO", "PARTICIPANTE", "MENTOR"])
def test_so_o_organizador_consulta_e_homologa(client, final, tecnicas, usuario_no_banco, papel):
    final.preparar(client, tecnicas)
    intruso = usuario_no_banco(papel=papel, senha=None)
    assert final.consultar_final(client, quem=intruso).status_code == 403
    assert final.homologar_final(client, quem=intruso).status_code == 403
    assert final.homologacoes_finais() == []


def test_rotas_do_organizador_exigem_token(client, final):
    assert client.get(final.final).status_code == 401
    assert client.post(f"{final.final}/homologar").status_code == 401


def test_organizador_de_outra_organizacao_nao_homologa(
    client, final, tecnicas, organizacao, sql, usuario_no_banco
):
    final.preparar(client, tecnicas)
    org_a, org_b = organizacao(), organizacao()
    intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE hackathon SET organizacao_id = :o WHERE id = :h", o=org_a, h=final.hackathon_id)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org_b, u=intruso["id"])
    assert final.consultar_final(client, quem=intruso).status_code == 403
    assert final.homologar_final(client, quem=intruso).status_code == 403
    assert final.homologacoes_finais() == []


def test_homologacoes_simultaneas_geram_um_sucesso_e_um_conflito(client, final, tecnicas):
    final.preparar(client, tecnicas)
    barreira = Barrier(2)

    def homologar():
        barreira.wait()
        return final.homologar_final(client).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codigos = sorted(pool.map(lambda _: homologar(), range(2)))
    assert codigos == [200, 409]
    assert len(final.homologacoes_finais()) == 1
    assert len(final.avisos_finais()) == 2


# --- fluxo real: avaliações técnicas, pareceres anônimos e bloqueios ---------------------------


class CenarioFinalReal(CenarioAvaliacaoTecnica):
    """Um projeto final com dois avaliadores técnicos e pesos 40/60."""

    def __init__(self, sql, usuario_no_banco):
        super().__init__(sql, usuario_no_banco)
        sql(
            "UPDATE hackathon SET peso_comite_cientifico = 40, peso_comite_tecnico = 60"
            " WHERE id = :h",
            h=self.hackathon_id,
        )

    @property
    def final(self):
        return f"/admin/hackathons/{self.hackathon_id}/resultado-final"

    def homologar_final(self, client):
        return client.post(f"{self.final}/homologar", headers=com_token(self.organizador["id"]))

    def painel(self, client):
        return client.get(
            f"/equipes/{self.equipe_de[self.projeto_id]}/resultado-final",
            headers=com_token(self.lider_de[self.projeto_id]["id"]),
        )

    def limpar(self):
        self.sql(
            "DELETE FROM homologacoes_resultado_final WHERE hackathon_id = :h", h=self.hackathon_id
        )
        super().limpar()


@pytest.fixture
def real(sql, usuario_no_banco, limpar_avaliacoes_tecnicas):
    cenario = CenarioFinalReal(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        limpar_avaliacoes_tecnicas(cenario.hackathon_id)
        cenario.limpar()


def _avaliacao(real, parecer, classificacao="PRODUTOS_STARTUPS"):
    return real.completo(classificacao) | {"parecer": parecer}


def test_fluxo_real_divulga_pareceres_anonimos_so_para_a_equipe(client, real):
    autor, colega, _ = real.avaliadores
    assert real.enviar(client, _avaliacao(real, "Parecer do primeiro")).status_code == 200
    rascunho_ok = real.salvar(client, quem=colega)
    assert rascunho_ok.status_code == 200
    # Só o rascunho do colega: ainda há avaliação pendente
    assert real.homologar_final(client).status_code == 409
    resposta = real.enviar(client, _avaliacao(real, "Parecer do segundo"), quem=colega)
    assert resposta.status_code == 200, resposta.text

    homologacao = real.homologar_final(client)
    assert homologacao.status_code == 200, homologacao.text
    (projeto,) = homologacao.json()["projetos"]
    assert (projeto["situacao"], projeto["trilha_codigo"]) == ("CLASSIFICADO", PRODUTOS.codigo)
    assert projeto["composicao"]["avaliacoes_tecnicas"] == 2

    painel = real.painel(client)
    assert painel.status_code == 200, painel.text
    corpo = painel.json()
    assert sorted(p["parecer"] for p in corpo["pareceres"]) == [
        "Parecer do primeiro",
        "Parecer do segundo",
    ]
    assert {p["classificacao"] for p in corpo["pareceres"]} == {"PRODUTOS_STARTUPS"}
    for parecer in corpo["pareceres"]:
        assert set(parecer) == {"parecer", "classificacao"}
    for avaliador in (autor, colega):
        assert str(avaliador["id"]) not in painel.text
        assert avaliador["email"] not in painel.text

    publico = client.get(f"/hackathons/{real.hackathon_id}/resultado-final")
    assert publico.json()["divulgado"] is True
    assert "Parecer" not in publico.text
    admin = client.get(real.final, headers=com_token(real.organizador["id"]))
    assert "Parecer" not in admin.text


def test_resultado_final_homologado_bloqueia_a_avaliacao_tecnica(client, real, sql):
    autor, colega, terceiro = real.avaliadores
    assert real.enviar(client, real.completo()).status_code == 200
    assert real.enviar(client, real.completo(), quem=colega).status_code == 200
    assert real.homologar_final(client).status_code == 200

    # Avaliação, designações, conflitos e substituições ficam congelados
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=colega["id"])
    respostas = {
        "salvar": real.salvar(client, quem=autor),
        "distribuir": real.distribuir(client),
        "redistribuir": real.redistribuir(client, real.projeto_id, [autor, terceiro]),
        "conflito": real.conflito(client, real.projeto_id, terceiro),
        "substituir": real.substituir(client, colega, terceiro),
        "configurar": client.patch(
            f"/admin/hackathons/{real.hackathon_id}/avaliacao-tecnica/configuracao",
            json={"avaliadores_por_projeto_final": 3},
            headers=com_token(real.organizador["id"]),
        ),
    }
    sql("UPDATE usuarios SET ativo = true WHERE id = :u", u=colega["id"])
    for operacao, resposta in respostas.items():
        assert resposta.status_code == 409, (operacao, resposta.text)
        assert "resultado final" in resposta.json()["detail"], operacao
    assert len(real.designacoes(real.projeto_id)) == 2
    assert real.sql(
        "SELECT count(*) AS n FROM conflitos_projeto_final WHERE hackathon_id = :h",
        h=real.hackathon_id,
    ) == [{"n": 0}]
