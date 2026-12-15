"""BE-S7-02 (RF55, RN21, Q15): catálogo de prêmios por edição e trilha, atribuição a finalistas,
decisão do Organizador, auditoria e sigilo antes da aprovação.

Usa o cenário do resultado final: a primeira proposta fica na trilha Ideias Inovadoras e a
segunda na trilha Produtos e Startups, ambas em 1º lugar. A seleção de finalistas é feita pela
API da BE-S7-01 e os prêmios são cadastrados e atribuídos pelas rotas novas.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

from tests.test_convites import com_token
from tests.test_nota_final import IDEIAS, PRODUTOS, tecnicas
from tests.test_painel_mentor import organizacao
from tests.test_resultado_final import CenarioResultadoFinal

__all__ = ["organizacao", "tecnicas"]  # fixtures reaproveitadas


class CenarioPremiacao(CenarioResultadoFinal):
    def __init__(self, sql, usuario_no_banco):
        super().__init__(sql, usuario_no_banco)
        self.finalistas: dict = {}  # submissao_id -> finalista_id

    # --- rotas ---------------------------------------------------------------------------------

    @property
    def raiz(self):
        return f"/admin/hackathons/{self.hackathon_id}"

    def _h(self, quem=None):
        return com_token((quem or self.organizador)["id"])

    def ver_premiacao(self, client, quem=None):
        return client.get(f"{self.raiz}/premiacao", headers=self._h(quem))

    def ver_historico(self, client, quem=None):
        return client.get(f"{self.raiz}/premiacao/historico", headers=self._h(quem))

    def criar_premio(self, client, trilha=IDEIAS.codigo, nome="Primeiro lugar", quem=None, **extra):
        corpo = {"trilha_codigo": trilha, "nome": nome, **extra}
        return client.post(f"{self.raiz}/premios", json=corpo, headers=self._h(quem))

    def alterar_premio(self, client, premio_id, corpo, quem=None):
        return client.patch(f"{self.raiz}/premios/{premio_id}", json=corpo, headers=self._h(quem))

    def excluir_premio(self, client, premio_id, quem=None):
        return client.delete(f"{self.raiz}/premios/{premio_id}", headers=self._h(quem))

    def atribuir_premio(self, client, premio_id, finalista_id, quem=None):
        return client.put(
            f"{self.raiz}/premios/{premio_id}/atribuicao",
            json={"finalista_id": str(finalista_id)},
            headers=self._h(quem),
        )

    def desatribuir_premio(self, client, premio_id, quem=None):
        return client.delete(f"{self.raiz}/premios/{premio_id}/atribuicao", headers=self._h(quem))

    def aprovar_premiacao(self, client, corpo=None, quem=None):
        return client.post(
            f"{self.raiz}/premiacao/aprovar", json=corpo or {}, headers=self._h(quem)
        )

    # --- preparação ----------------------------------------------------------------------------

    def preparar_finalistas(self, client, tecnicas, *, mesma_trilha=False):
        """Resultado final homologado e finalistas selecionados pela API da BE-S7-01."""
        primeira, segunda, _ = self.propostas
        classificacoes = {primeira: IDEIAS, segunda: IDEIAS if mesma_trilha else PRODUTOS}
        self.preparar(client, tecnicas, classificacoes)
        assert self.homologar_final(client).status_code == 200
        projetos = self.consultar_final(client).json()["projetos"]
        por_trilha: dict[str, list[str]] = {}
        for projeto in sorted(projetos, key=lambda p: p["posicao"]):
            por_trilha.setdefault(projeto["trilha_codigo"], []).append(projeto["submissao_id"])
        futuro = (datetime.now(UTC) + timedelta(days=30)).isoformat()
        corpo = {
            "trilhas": [
                {
                    "codigo": codigo,
                    "quantidade": len(submissoes),
                    "apresentacoes": [
                        {
                            "submissao_id": s,
                            "apresentacao_em": futuro,
                            "local_ou_link": "Auditório A",
                            "formato": "PRESENCIAL",
                        }
                        for s in submissoes
                    ],
                }
                for codigo, submissoes in por_trilha.items()
            ]
        }
        resposta = client.post(
            f"/admin/hackathons/{self.hackathon_id}/finalistas",
            json=corpo,
            headers=self._h(),
        )
        assert resposta.status_code == 200, resposta.text
        for trilha in resposta.json()["trilhas"]:
            for finalista in trilha["finalistas"]:
                self.finalistas[finalista["submissao_id"]] = finalista["finalista_id"]
        return self.finalistas

    def finalista_de(self, proposta_id):
        return self.finalistas[str(proposta_id)]

    def avisos_da_edicao(self):
        return self.sql(
            "SELECT count(*) AS total FROM notificacoes WHERE (dados->>'hackathon_id')::uuid = :h",
            h=self.hackathon_id,
        )[0]["total"]

    def linhas(self, tabela):
        return self.sql(f"SELECT * FROM {tabela} WHERE hackathon_id = :h", h=self.hackathon_id)

    def limpar(self):
        # A ordem respeita as chaves: decisão (que congela) -> atribuições -> prêmios -> seleção.
        # O histórico não aceita exclusão direta: sai em cascata, com a edição.
        for tabela in ("decisoes_premiacao", "atribuicoes_premio", "premios"):
            self.sql(f"DELETE FROM {tabela} WHERE hackathon_id = :h", h=self.hackathon_id)
        self.sql("DELETE FROM selecoes_finalistas WHERE hackathon_id = :h", h=self.hackathon_id)
        super().limpar()


@pytest.fixture
def premiacao(sql, usuario_no_banco):
    cenario = CenarioPremiacao(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        cenario.limpar()


@pytest.fixture
def com_finalistas(client, premiacao, tecnicas):
    premiacao.preparar_finalistas(client, tecnicas)
    return premiacao


def _tipos(resposta):
    return [e["tipo"] for e in resposta.json()["eventos"]]


# --- estado inicial e catálogo ----------------------------------------------------------------


def test_edicao_sem_premios_esta_em_elaboracao(client, premiacao):
    resposta = premiacao.ver_premiacao(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["estado"] == "EM_ELABORACAO"
    assert corpo["selecao_finalistas_concluida"] is False
    assert (corpo["total_premios"], corpo["total_atribuicoes"]) == (0, 0)
    assert corpo["premios"] == []
    assert premiacao.ver_historico(client).json()["eventos"] == []


def test_cria_premio_com_valor_e_registra_auditoria(client, premiacao):
    resposta = premiacao.criar_premio(
        client, nome="  Primeiro lugar  ", descricao="Troféu e bolsa", valor="1500.50"
    )
    assert resposta.status_code == 201, resposta.text
    corpo = resposta.json()
    assert corpo["nome"] == "Primeiro lugar"
    assert corpo["trilha_codigo"] == IDEIAS.codigo
    assert corpo["descricao"] == "Troféu e bolsa"
    assert Decimal(corpo["valor"]) == Decimal("1500.50")
    assert corpo["criado_por"] == str(premiacao.organizador["id"])
    assert corpo["vencedor"] is None

    catalogo = premiacao.ver_premiacao(client).json()
    assert catalogo["total_premios"] == 1
    assert catalogo["premios"][0]["premio_id"] == corpo["premio_id"]

    (evento,) = premiacao.ver_historico(client).json()["eventos"]
    assert evento["tipo"] == "PREMIO_CRIADO"
    assert evento["premio_id"] == corpo["premio_id"]
    assert evento["usuario_id"] == str(premiacao.organizador["id"])
    assert evento["dados"]["nome"] == "Primeiro lugar"
    assert evento["dados"]["valor"] == "1500.50"


def test_valor_e_descricao_sao_opcionais(client, premiacao):
    corpo = premiacao.criar_premio(client, nome="Menção honrosa").json()
    assert corpo["valor"] is None
    assert corpo["descricao"] is None
    assert Decimal(premiacao.criar_premio(client, nome="Gratuito", valor="0").json()["valor"]) == 0


@pytest.mark.parametrize(
    "extra",
    [
        {"trilha": "TRILHA_INEXISTENTE"},
        {"trilha": "NAO_APROVADO"},
        {"trilha": "ideias_inovadoras"},
        {"valor": "-1"},
        {"valor": "10.999"},
        {"nome": "   "},
        {"descricao": "x" * 2001},
    ],
    ids=[
        "trilha-inexistente",
        "nao-aprovado",
        "caixa-errada",
        "negativo",
        "casas",
        "nome",
        "texto",
    ],
)
def test_dados_invalidos_respondem_422_sem_gravar(client, premiacao, extra):
    assert premiacao.criar_premio(client, **extra).status_code == 422
    assert premiacao.linhas("premios") == []
    assert premiacao.linhas("eventos_premiacao") == []


def test_campo_desconhecido_responde_422(client, premiacao):
    corpo = {"trilha_codigo": IDEIAS.codigo, "nome": "Prêmio", "posicao": 1}
    resposta = client.post(f"{premiacao.raiz}/premios", json=corpo, headers=premiacao._h())
    assert resposta.status_code == 422


def test_pedido_identico_e_idempotente(client, premiacao):
    primeiro = premiacao.criar_premio(client, valor="100", descricao="Bolsa")
    repetido = premiacao.criar_premio(
        client, nome="primeiro lugar ", valor="100.00", descricao="Bolsa"
    )
    assert (primeiro.status_code, repetido.status_code) == (201, 200)
    assert repetido.json()["premio_id"] == primeiro.json()["premio_id"]
    assert len(premiacao.linhas("premios")) == 1
    assert _tipos(premiacao.ver_historico(client)) == ["PREMIO_CRIADO"]


def test_mesmo_nome_na_trilha_com_outro_conteudo_responde_409(client, premiacao):
    original = premiacao.criar_premio(client, valor="100").json()
    assert premiacao.criar_premio(client, nome="PRIMEIRO LUGAR", valor="999").status_code == 409
    assert len(premiacao.linhas("premios")) == 1
    assert Decimal(premiacao.ver_premiacao(client).json()["premios"][0]["valor"]) == Decimal("100")
    assert (
        premiacao.ver_premiacao(client).json()["premios"][0]["premio_id"] == original["premio_id"]
    )


def test_mesmo_nome_em_outra_trilha_e_permitido(client, premiacao):
    assert premiacao.criar_premio(client, trilha=IDEIAS.codigo).status_code == 201
    assert premiacao.criar_premio(client, trilha=PRODUTOS.codigo).status_code == 201
    assert len(premiacao.linhas("premios")) == 2


def test_unicidade_do_nome_tambem_vale_no_banco(client, premiacao, sql):
    premio = premiacao.criar_premio(client).json()
    with pytest.raises(IntegrityError, match="uq_premios_nome_por_trilha"):
        sql(
            "INSERT INTO premios (hackathon_id, trilha_codigo, nome, criado_por)"
            " VALUES (:h, :t, '  PRIMEIRO lugar', :u)",
            h=premiacao.hackathon_id,
            t=IDEIAS.codigo,
            u=premio["criado_por"],
        )


def test_atualiza_so_os_campos_enviados(client, premiacao):
    premio = premiacao.criar_premio(client, valor="100", descricao="Antiga").json()
    resposta = premiacao.alterar_premio(client, premio["premio_id"], {"valor": "250.00"})
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert Decimal(corpo["valor"]) == Decimal("250")
    assert corpo["descricao"] == "Antiga"
    assert corpo["nome"] == "Primeiro lugar"

    limpou = premiacao.alterar_premio(
        client, premio["premio_id"], {"valor": None, "descricao": None}
    )
    assert limpou.json()["valor"] is None
    assert limpou.json()["descricao"] is None

    eventos = premiacao.ver_historico(client).json()["eventos"]
    assert [e["tipo"] for e in eventos] == ["PREMIO_CRIADO"] + ["PREMIO_ATUALIZADO"] * 2
    assert eventos[1]["dados"]["antes"]["valor"] == "100.00"
    assert eventos[1]["dados"]["depois"]["valor"] == "250.00"


def test_repetir_a_mesma_alteracao_nao_gera_evento(client, premiacao):
    premio = premiacao.criar_premio(client, valor="100").json()
    primeira = premiacao.alterar_premio(client, premio["premio_id"], {"nome": "Grande prêmio"})
    repetida = premiacao.alterar_premio(client, premio["premio_id"], {"nome": "Grande prêmio"})
    assert primeira.json() == repetida.json()
    assert _tipos(premiacao.ver_historico(client)) == ["PREMIO_CRIADO", "PREMIO_ATUALIZADO"]


@pytest.mark.parametrize(
    "corpo",
    [{}, {"trilha_codigo": PRODUTOS.codigo}, {"nome": None}, {"nome": " "}, {"valor": "-5"}],
    ids=["vazio", "trilha-nao-muda", "nome-nulo", "nome-vazio", "negativo"],
)
def test_alteracao_invalida_responde_422(client, premiacao, corpo):
    premio = premiacao.criar_premio(client).json()
    assert premiacao.alterar_premio(client, premio["premio_id"], corpo).status_code == 422


def test_renomear_para_nome_existente_responde_409(client, premiacao):
    premiacao.criar_premio(client, nome="Primeiro lugar")
    segundo = premiacao.criar_premio(client, nome="Segundo lugar").json()
    assert (
        premiacao.alterar_premio(
            client, segundo["premio_id"], {"nome": "PRIMEIRO LUGAR"}
        ).status_code
        == 409
    )
    # só a caixa do próprio nome pode mudar
    assert (
        premiacao.alterar_premio(
            client, segundo["premio_id"], {"nome": "SEGUNDO LUGAR"}
        ).status_code
        == 200
    )


def test_exclui_premio_sem_vencedor_e_mantem_historico(client, premiacao):
    premio = premiacao.criar_premio(client, valor="80").json()
    assert premiacao.excluir_premio(client, premio["premio_id"]).status_code == 204
    assert premiacao.ver_premiacao(client).json()["premios"] == []
    assert premiacao.excluir_premio(client, premio["premio_id"]).status_code == 404
    eventos = premiacao.ver_historico(client).json()["eventos"]
    assert [e["tipo"] for e in eventos] == ["PREMIO_CRIADO", "PREMIO_REMOVIDO"]
    assert eventos[1]["premio_id"] == premio["premio_id"]
    assert eventos[1]["dados"]["nome"] == "Primeiro lugar"


def test_premio_inexistente_ou_de_outra_edicao_responde_404(client, premiacao):
    inexistente = uuid4()
    assert premiacao.alterar_premio(client, inexistente, {"nome": "X"}).status_code == 404
    assert premiacao.excluir_premio(client, inexistente).status_code == 404
    assert premiacao.desatribuir_premio(client, inexistente).status_code == 404


# --- atribuição a finalistas -------------------------------------------------------------------


def test_atribui_o_premio_a_finalista_da_mesma_trilha(client, com_finalistas):
    primeira, segunda, _ = com_finalistas.propostas
    premio = com_finalistas.criar_premio(client, trilha=IDEIAS.codigo).json()
    resposta = com_finalistas.atribuir_premio(
        client, premio["premio_id"], com_finalistas.finalista_de(primeira)
    )
    assert resposta.status_code == 201, resposta.text
    vencedor = resposta.json()["vencedor"]
    assert vencedor["finalista_id"] == com_finalistas.finalista_de(primeira)
    assert vencedor["submissao_id"] == str(primeira)
    assert vencedor["equipe_id"] == str(com_finalistas.equipe_da(primeira))
    assert vencedor["posicao"] == 1
    assert vencedor["atribuido_por"] == str(com_finalistas.organizador["id"])

    consulta = com_finalistas.ver_premiacao(client).json()
    assert consulta["selecao_finalistas_concluida"] is True
    assert consulta["total_atribuicoes"] == 1
    assert consulta["premios"][0]["vencedor"]["finalista_id"] == vencedor["finalista_id"]
    assert _tipos(com_finalistas.ver_historico(client))[-1] == "PREMIO_ATRIBUIDO"


def test_repetir_a_atribuicao_e_idempotente(client, com_finalistas):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    finalista = com_finalistas.finalista_de(primeira)
    primeiro = com_finalistas.atribuir_premio(client, premio, finalista)
    repetido = com_finalistas.atribuir_premio(client, premio, finalista)
    assert (primeiro.status_code, repetido.status_code) == (201, 200)
    assert repetido.json()["vencedor"] == primeiro.json()["vencedor"]
    assert len(com_finalistas.linhas("atribuicoes_premio")) == 1
    assert _tipos(com_finalistas.ver_historico(client)).count("PREMIO_ATRIBUIDO") == 1


def test_nao_premia_finalista_de_outra_trilha(client, com_finalistas):
    _, segunda, _ = com_finalistas.propostas  # trilha Produtos e Startups
    premio = com_finalistas.criar_premio(client, trilha=IDEIAS.codigo).json()["premio_id"]
    resposta = com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(segunda))
    assert resposta.status_code == 409
    assert "outra trilha" in resposta.json()["detail"]
    assert com_finalistas.linhas("atribuicoes_premio") == []


def test_trilha_tambem_e_garantida_pelo_banco(client, com_finalistas, sql):
    _, segunda, _ = com_finalistas.propostas
    premio = com_finalistas.criar_premio(client, trilha=IDEIAS.codigo).json()["premio_id"]
    with pytest.raises(IntegrityError, match="fk_atribuicao_finalista_trilha"):
        sql(
            "INSERT INTO atribuicoes_premio"
            " (hackathon_id, premio_id, finalista_id, trilha_codigo, atribuido_por)"
            " VALUES (:h, :p, :f, :t, :u)",
            h=com_finalistas.hackathon_id,
            p=premio,
            f=com_finalistas.finalista_de(segunda),
            t=IDEIAS.codigo,
            u=com_finalistas.organizador["id"],
        )


def test_finalista_inexistente_responde_404(client, com_finalistas):
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    assert com_finalistas.atribuir_premio(client, premio, uuid4()).status_code == 404


def test_nao_atribui_antes_da_selecao_de_finalistas(client, premiacao):
    premio = premiacao.criar_premio(client).json()["premio_id"]
    resposta = premiacao.atribuir_premio(client, premio, uuid4())
    assert resposta.status_code == 409
    assert "seleção de finalistas" in resposta.json()["detail"]


def test_um_vencedor_por_premio_e_um_premio_por_finalista(client, premiacao, tecnicas):
    primeira, segunda, _ = premiacao.propostas
    premiacao.preparar_finalistas(client, tecnicas, mesma_trilha=True)
    ouro = premiacao.criar_premio(client, nome="Ouro").json()["premio_id"]
    prata = premiacao.criar_premio(client, nome="Prata").json()["premio_id"]
    assert (
        premiacao.atribuir_premio(client, ouro, premiacao.finalista_de(segunda)).status_code == 201
    )
    # prêmio já tem vencedor
    assert (
        premiacao.atribuir_premio(client, ouro, premiacao.finalista_de(primeira)).status_code == 409
    )
    # finalista já tem outro prêmio
    assert (
        premiacao.atribuir_premio(client, prata, premiacao.finalista_de(segunda)).status_code == 409
    )
    assert (
        premiacao.atribuir_premio(client, prata, premiacao.finalista_de(primeira)).status_code
        == 201
    )
    assert len(premiacao.linhas("atribuicoes_premio")) == 2


def test_remove_a_atribuicao_e_registra_no_historico(client, com_finalistas):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(primeira))
    assert com_finalistas.excluir_premio(client, premio).status_code == 409  # atribuído
    assert com_finalistas.desatribuir_premio(client, premio).status_code == 204
    assert com_finalistas.desatribuir_premio(client, premio).status_code == 404
    assert com_finalistas.ver_premiacao(client).json()["premios"][0]["vencedor"] is None
    assert _tipos(com_finalistas.ver_historico(client))[-2:] == [
        "PREMIO_ATRIBUIDO",
        "ATRIBUICAO_REMOVIDA",
    ]
    # liberado, o prêmio pode ser excluído
    assert com_finalistas.excluir_premio(client, premio).status_code == 204


# --- decisão do Organizador ------------------------------------------------------------------


def test_aprovar_exige_ao_menos_uma_atribuicao(client, com_finalistas):
    com_finalistas.criar_premio(client)
    resposta = com_finalistas.aprovar_premiacao(client)
    assert resposta.status_code == 409
    assert "Atribua ao menos um prêmio" in resposta.json()["detail"]
    assert com_finalistas.linhas("decisoes_premiacao") == []


def test_aprovar_antes_da_selecao_responde_409(client, premiacao):
    premiacao.criar_premio(client)
    assert premiacao.aprovar_premiacao(client).status_code == 409


def test_aprovacao_registra_a_decisao_e_congela_a_premiacao(client, com_finalistas):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    com_finalistas.criar_premio(client, nome="Sem vencedor")
    com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(primeira))

    resposta = com_finalistas.aprovar_premiacao(client, {"observacao": "  Aprovado em reunião  "})
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["estado"] == "APROVADA"
    assert corpo["decidido_por"] == str(com_finalistas.organizador["id"])
    assert corpo["decidido_em"] is not None
    assert corpo["observacao"] == "Aprovado em reunião"
    assert (corpo["total_premios"], corpo["total_atribuicoes"]) == (2, 1)
    (decisao,) = com_finalistas.linhas("decisoes_premiacao")
    assert (decisao["total_premios"], decisao["total_atribuicoes"]) == (2, 1)
    assert _tipos(com_finalistas.ver_historico(client))[-1] == "PREMIACAO_APROVADA"

    # nada mais muda
    assert com_finalistas.criar_premio(client, nome="Novo").status_code == 409
    assert com_finalistas.alterar_premio(client, premio, {"valor": "1"}).status_code == 409
    assert com_finalistas.excluir_premio(client, premio).status_code == 409
    assert com_finalistas.desatribuir_premio(client, premio).status_code == 409
    assert (
        com_finalistas.atribuir_premio(
            client, premio, com_finalistas.finalista_de(com_finalistas.propostas[1])
        ).status_code
        == 409
    )
    assert len(com_finalistas.linhas("premios")) == 2
    assert len(com_finalistas.linhas("atribuicoes_premio")) == 1


def test_repetir_a_aprovacao_devolve_a_decisao_existente(client, com_finalistas):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(primeira))
    primeira_resposta = com_finalistas.aprovar_premiacao(client, {"observacao": "Ok"})
    repetida = com_finalistas.aprovar_premiacao(client, {"observacao": " Ok "})
    assert repetida.status_code == 200
    assert repetida.json() == primeira_resposta.json()
    assert len(com_finalistas.linhas("decisoes_premiacao")) == 1
    assert _tipos(com_finalistas.ver_historico(client)).count("PREMIACAO_APROVADA") == 1

    outra = com_finalistas.aprovar_premiacao(client, {"observacao": "Outra decisão"})
    assert outra.status_code == 409
    assert com_finalistas.ver_premiacao(client).json()["observacao"] == "Ok"


def test_premiacao_aprovada_tambem_e_imutavel_no_banco(client, com_finalistas, sql):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()
    com_finalistas.atribuir_premio(
        client, premio["premio_id"], com_finalistas.finalista_de(primeira)
    )
    assert com_finalistas.aprovar_premiacao(client).status_code == 200
    for comando in (
        "UPDATE premios SET valor = 1 WHERE id = :p",
        "DELETE FROM premios WHERE id = :p",
        "DELETE FROM atribuicoes_premio WHERE premio_id = :p",
    ):
        with pytest.raises(DBAPIError, match="premiacao aprovada nao pode ser alterada"):
            sql(comando, p=premio["premio_id"])
    with pytest.raises(DBAPIError, match="premiacao aprovada nao pode ser alterada"):
        sql(
            "INSERT INTO premios (hackathon_id, trilha_codigo, nome, criado_por)"
            " VALUES (:h, :t, 'Escondido', :u)",
            h=com_finalistas.hackathon_id,
            t=PRODUTOS.codigo,
            u=premio["criado_por"],
        )


def test_eventos_sao_imutaveis_no_banco(client, premiacao, sql):
    premiacao.criar_premio(client)
    with pytest.raises(DBAPIError, match="evento de premiacao e imutavel"):
        sql(
            "UPDATE eventos_premiacao SET tipo = 'PREMIO_REMOVIDO' WHERE hackathon_id = :h",
            h=premiacao.hackathon_id,
        )
    with pytest.raises(DBAPIError, match="evento de premiacao e imutavel"):
        sql("DELETE FROM eventos_premiacao WHERE hackathon_id = :h", h=premiacao.hackathon_id)
    assert len(premiacao.linhas("eventos_premiacao")) == 1


# --- sigilo antes da aprovação ----------------------------------------------------------------


def test_alteracoes_nao_publicam_nem_avisam_ninguem(client, com_finalistas):
    primeira, segunda, _ = com_finalistas.propostas
    avisos_antes = com_finalistas.avisos_da_edicao()
    premio = com_finalistas.criar_premio(client, valor="100").json()["premio_id"]
    com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(primeira))
    com_finalistas.alterar_premio(client, premio, {"valor": "200"})
    com_finalistas.desatribuir_premio(client, premio)
    com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(primeira))
    assert com_finalistas.aprovar_premiacao(client).status_code == 200
    assert com_finalistas.avisos_da_edicao() == avisos_antes

    # Nenhuma rota pública ou da equipe expõe a premiação neste card.
    lider = com_finalistas.lider_da(primeira)
    equipe = com_finalistas.equipe_da(primeira)
    for caminho in (
        f"/hackathons/{com_finalistas.hackathon_id}/premiacao",
        f"/hackathons/{com_finalistas.hackathon_id}/premios",
        f"/equipes/{equipe}/premiacao",
        f"/equipes/{equipe}/premio",
    ):
        assert client.get(caminho).status_code in (401, 404, 405), caminho
        assert client.get(caminho, headers=com_token(lider)).status_code in (404, 405), caminho


# --- permissões e edição cancelada ------------------------------------------------------------


@pytest.mark.parametrize("papel", ["COMITE_CIENTIFICO", "COMITE_TECNICO", "PARTICIPANTE", "MENTOR"])
def test_so_o_organizador_acessa_a_premiacao(client, premiacao, usuario_no_banco, papel):
    intruso = usuario_no_banco(papel=papel, senha=None)
    premio = premiacao.criar_premio(client).json()["premio_id"]
    assert premiacao.ver_premiacao(client, intruso).status_code == 403
    assert premiacao.ver_historico(client, intruso).status_code == 403
    assert premiacao.criar_premio(client, nome="Outro", quem=intruso).status_code == 403
    assert premiacao.alterar_premio(client, premio, {"nome": "X"}, intruso).status_code == 403
    assert premiacao.excluir_premio(client, premio, intruso).status_code == 403
    assert premiacao.atribuir_premio(client, premio, uuid4(), intruso).status_code == 403
    assert premiacao.desatribuir_premio(client, premio, intruso).status_code == 403
    assert premiacao.aprovar_premiacao(client, quem=intruso).status_code == 403
    assert len(premiacao.linhas("premios")) == 1


def test_rotas_exigem_token(client, premiacao):
    premio = uuid4()
    base = premiacao.raiz
    assert client.get(f"{base}/premiacao").status_code == 401
    assert client.get(f"{base}/premiacao/historico").status_code == 401
    assert client.post(f"{base}/premios", json={}).status_code == 401
    assert client.patch(f"{base}/premios/{premio}", json={}).status_code == 401
    assert client.delete(f"{base}/premios/{premio}").status_code == 401
    assert client.put(f"{base}/premios/{premio}/atribuicao", json={}).status_code == 401
    assert client.post(f"{base}/premiacao/aprovar", json={}).status_code == 401


def test_organizador_de_outra_organizacao_nao_acessa(
    client, premiacao, organizacao, sql, usuario_no_banco
):
    org_a, org_b = organizacao(), organizacao()
    intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE hackathon SET organizacao_id = :o WHERE id = :h", o=org_a, h=premiacao.hackathon_id)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org_b, u=intruso["id"])
    assert premiacao.ver_premiacao(client, intruso).status_code == 403
    assert premiacao.criar_premio(client, quem=intruso).status_code == 403
    assert premiacao.linhas("premios") == []


def test_edicao_inexistente_responde_404(client, premiacao):
    base = f"/admin/hackathons/{uuid4()}"
    resposta = client.get(f"{base}/premiacao", headers=premiacao._h())
    assert resposta.status_code == 404


def test_edicao_cancelada_bloqueia_mudancas_mas_permite_consulta(client, com_finalistas, sql):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    sql("UPDATE hackathon SET status = 'CANCELADO' WHERE id = :h", h=com_finalistas.hackathon_id)
    assert com_finalistas.ver_premiacao(client).status_code == 200
    assert com_finalistas.ver_historico(client).status_code == 200
    assert com_finalistas.criar_premio(client, nome="Novo").status_code == 409
    assert com_finalistas.alterar_premio(client, premio, {"nome": "Y"}).status_code == 409
    assert com_finalistas.excluir_premio(client, premio).status_code == 409
    assert (
        com_finalistas.atribuir_premio(
            client, premio, com_finalistas.finalista_de(primeira)
        ).status_code
        == 409
    )
    assert com_finalistas.aprovar_premiacao(client).status_code == 409
    assert len(com_finalistas.linhas("premios")) == 1


# --- concorrência -----------------------------------------------------------------------------


def _simultaneas(chamadas):
    barreira = Barrier(len(chamadas))

    def executar(chamada):
        barreira.wait()
        return chamada()

    with ThreadPoolExecutor(max_workers=len(chamadas)) as pool:
        return [r.status_code for r in pool.map(executar, chamadas)]


def test_cadastros_simultaneos_do_mesmo_premio_geram_um_registro(client, premiacao):
    codigos = _simultaneas([lambda: premiacao.criar_premio(client, valor="10") for _ in range(2)])
    assert sorted(codigos) == [200, 201]
    assert len(premiacao.linhas("premios")) == 1
    assert _tipos(premiacao.ver_historico(client)) == ["PREMIO_CRIADO"]


def test_atribuicoes_simultaneas_do_mesmo_premio_geram_um_vencedor(client, premiacao, tecnicas):
    primeira, segunda, _ = premiacao.propostas
    premiacao.preparar_finalistas(client, tecnicas, mesma_trilha=True)
    premio = premiacao.criar_premio(client).json()["premio_id"]
    codigos = _simultaneas(
        [
            lambda: premiacao.atribuir_premio(client, premio, premiacao.finalista_de(primeira)),
            lambda: premiacao.atribuir_premio(client, premio, premiacao.finalista_de(segunda)),
        ]
    )
    assert sorted(codigos) == [201, 409]
    assert len(premiacao.linhas("atribuicoes_premio")) == 1
    assert _tipos(premiacao.ver_historico(client)).count("PREMIO_ATRIBUIDO") == 1


def test_aprovacoes_simultaneas_geram_uma_decisao(client, com_finalistas):
    primeira = com_finalistas.propostas[0]
    premio = com_finalistas.criar_premio(client).json()["premio_id"]
    com_finalistas.atribuir_premio(client, premio, com_finalistas.finalista_de(primeira))
    codigos = _simultaneas([lambda: com_finalistas.aprovar_premiacao(client) for _ in range(2)])
    assert codigos == [200, 200]  # a segunda devolve a decisão existente
    assert len(com_finalistas.linhas("decisoes_premiacao")) == 1
    assert _tipos(com_finalistas.ver_historico(client)).count("PREMIACAO_APROVADA") == 1
