"""BE-S6-10 (RF16, RF48, RF49, RN10 a RN13, RN20): avaliação técnica dos projetos finais."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from tests.test_convites import com_token
from tests.test_designacao_projetos_finais import CenarioTecnico

CLASSIFICACOES = ["IDEIAS_INOVADORAS", "PRODUTOS_STARTUPS", "NAO_APROVADO"]


class CenarioAvaliacaoTecnica(CenarioTecnico):
    """Um projeto final designado ao `autor`, com submissão final válida e rubrica publicada."""

    def __init__(self, sql, usuario_no_banco):
        super().__init__(sql, usuario_no_banco)
        (self.projeto_id,) = self.pronto(1, 3, 2)
        self.autor = self.avaliadores[0]
        self.designar(self.projeto_id, self.autor)
        self.rubrica_id, self.criterios = self.rubrica("PROJETO_FINAL", [(60, 0, 10), (40, 1, 5)])
        self.publicar(self.rubrica_id)
        self.marco_id = None
        self.enviar_submissao_final()

    def rubrica(self, fase, criterios):
        rubrica_id = self.sql(
            "INSERT INTO rubricas (hackathon_id, fase) VALUES (:h, CAST(:f AS fase_rubrica))"
            " RETURNING id",
            h=self.hackathon_id,
            f=fase,
        )[0]["id"]
        ids = [
            self.sql(
                "INSERT INTO criterios_rubrica"
                " (rubrica_id, nome, descricao, peso, escala_min, escala_max, ordem)"
                " VALUES (:r, :n, 'Descrição', :p, :mi, :ma, :o) RETURNING id",
                r=rubrica_id,
                n=f"Critério {ordem}",
                p=peso,
                mi=minimo,
                ma=maximo,
                o=ordem,
            )[0]["id"]
            for ordem, (peso, minimo, maximo) in enumerate(criterios, start=1)
        ]
        return rubrica_id, ids

    def publicar(self, rubrica_id):
        self.sql("UPDATE rubricas SET publicada_em = now() WHERE id = :r", r=rubrica_id)

    def enviar_submissao_final(self):
        """Marco FINAL, entrega e submissão final validada, direto no banco."""
        if self.marco_id is None:
            self.marco_id = self.sql(
                "INSERT INTO marcos_mentoria(id, hackathon_id, titulo, descricao, data_limite,"
                " tipo) VALUES (:id, :h, 'Final', 'Instruções', :prazo, 'FINAL') RETURNING id",
                id=uuid4(),
                h=self.hackathon_id,
                prazo=datetime.now(UTC) + timedelta(days=5),
            )[0]["id"]
        entrega_id = uuid4()
        self.sql(
            "INSERT INTO entregas_mentoria(id, marco_id, equipe_id, hackathon_id, enviado_por,"
            " enviado_em, data_limite_no_envio, descricao, referencias)"
            " SELECT :id, m.id, :e, m.hackathon_id, :autor, now(), m.data_limite, 'Final',"
            " '{https://github.com/a/b}' FROM marcos_mentoria m WHERE m.id = :m",
            id=entrega_id,
            m=self.marco_id,
            e=self.equipe_de[self.projeto_id],
            autor=self.lider_de[self.projeto_id]["id"],
        )
        self.sql(
            "INSERT INTO submissoes_finais(entrega_id, marco_id, equipe_id, hackathon_id,"
            " submissao_id, tipo_marco, repositorio_url, repositorio_validado_em, relatorio_pdf)"
            " VALUES (:en, :m, :e, :h, :p, 'FINAL', 'https://github.com/a/b', now(),"
            " '\\x25504446')",
            en=entrega_id,
            m=self.marco_id,
            e=self.equipe_de[self.projeto_id],
            h=self.hackathon_id,
            p=self.projeto_id,
        )

    def remover_submissao_final(self):
        self.sql("DELETE FROM submissoes_finais WHERE hackathon_id = :h", h=self.hackathon_id)

    @property
    def url(self):
        return f"/comite-tecnico/projetos-finais/{self.projeto_id}/avaliacao"

    def completo(self, classificacao="PRODUTOS_STARTUPS"):
        return {
            "notas": [
                {"criterio_id": str(c), "nota": n}
                for c, n in zip(self.criterios, ["7.35", "4"], strict=True)
            ],
            "parecer": "Arquitetura consistente, testes automatizados e deploy documentado.",
            "classificacao": classificacao,
        }

    def salvar(self, client, dados=None, quem=None):
        return client.put(
            f"{self.url}/rascunho",
            json={} if dados is None else dados,
            headers=com_token((quem or self.autor)["id"]),
        )

    def enviar(self, client, dados=None, quem=None):
        return client.post(
            f"{self.url}/enviar", json=dados, headers=com_token((quem or self.autor)["id"])
        )

    def consultar(self, client, quem=None):
        return client.get(self.url, headers=com_token((quem or self.autor)["id"]))

    def registros(self):
        return self.sql(
            "SELECT * FROM avaliacoes_tecnicas WHERE submissao_id = :s", s=self.projeto_id
        )

    def limpar(self):
        h = self.hackathon_id
        # As notas saem em cascata com as avaliações.
        self.sql("DELETE FROM avaliacoes_tecnicas WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM submissoes_finais WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM entregas_mentoria WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM marcos_mentoria WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM rubricas WHERE hackathon_id = :h", h=h)
        super().limpar()


@pytest.fixture
def tecnica(sql, usuario_no_banco):
    cenario = CenarioAvaliacaoTecnica(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        cenario.limpar()


# ---------- rascunho ----------


def test_salva_rascunho_incompleto_e_substitui_o_conteudo(client, tecnica):
    assert tecnica.consultar(client).status_code == 404
    primeira = tecnica.salvar(client)
    assert primeira.status_code == 200, primeira.text
    corpo = primeira.json()
    assert corpo["status"] == "RASCUNHO"
    assert corpo["nota_final"] is None
    assert corpo["notas"] == []
    assert corpo["enviada_em"] is None
    assert corpo["rubrica_id"] == str(tecnica.rubrica_id)

    dados = tecnica.completo()
    dados["notas"] = dados["notas"][:1]
    editada = tecnica.salvar(client, dados)
    assert editada.status_code == 200, editada.text
    assert editada.json()["id"] == corpo["id"]
    assert len(editada.json()["notas"]) == 1
    assert editada.json()["classificacao"] == "PRODUTOS_STARTUPS"
    assert tecnica.consultar(client).json() == editada.json()

    limpa = tecnica.salvar(client).json()
    assert limpa["notas"] == []
    assert limpa["parecer"] is limpa["classificacao"] is None
    assert len(tecnica.registros()) == 1


def test_avaliacao_tecnica_nao_toca_na_cientifica(client, tecnica, sql):
    assert tecnica.salvar(client, tecnica.completo()).status_code == 200
    assert sql("SELECT 1 FROM avaliacoes WHERE submissao_id = :s", s=tecnica.projeto_id) == []


# ---------- envio ----------


@pytest.mark.parametrize("classificacao", CLASSIFICACOES)
def test_envia_com_nota_ponderada_e_classificacao_unica(client, tecnica, classificacao):
    resposta = tecnica.enviar(client, tecnica.completo(classificacao))
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["status"] == "ENVIADA"
    # 7,35 (0 a 10, peso 60) e 4 (1 a 5, peso 40): 4,41 + 3,00 = 7,41
    assert corpo["nota_final"] == "7.41"
    assert corpo["classificacao"] == classificacao
    assert corpo["enviada_em"] is not None
    assert tecnica.consultar(client).json() == corpo


def test_envio_sem_corpo_usa_o_rascunho_salvo(client, tecnica):
    assert tecnica.enviar(client).status_code == 404
    assert tecnica.salvar(client, tecnica.completo("IDEIAS_INOVADORAS")).status_code == 200
    resposta = tecnica.enviar(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["classificacao"] == "IDEIAS_INOVADORAS"
    assert resposta.json()["nota_final"] == "7.41"


@pytest.mark.parametrize(
    "ajuste",
    [
        pytest.param(lambda d: d.update(notas=d["notas"][:1]), id="falta-nota"),
        pytest.param(lambda d: d.update(parecer="   "), id="parecer-vazio"),
        pytest.param(lambda d: d.pop("parecer"), id="sem-parecer"),
        pytest.param(lambda d: d.pop("classificacao"), id="sem-classificacao"),
    ],
)
def test_envio_incompleto_e_recusado(client, tecnica, ajuste):
    dados = tecnica.completo()
    ajuste(dados)
    assert tecnica.enviar(client, dados).status_code == 422
    assert tecnica.registros() == []


@pytest.mark.parametrize("classificacao", ["APROVADO", "APROVACAO", ["IDEIAS_INOVADORAS"]])
def test_classificacao_fora_das_tres_opcoes_e_recusada(client, tecnica, classificacao):
    dados = tecnica.completo()
    dados["classificacao"] = classificacao
    assert tecnica.salvar(client, dados).status_code == 422
    assert tecnica.enviar(client, dados).status_code == 422


def test_campos_calculados_pelo_servidor_nao_sao_aceitos(client, tecnica):
    for campo, valor in [("nota_final", "10"), ("status", "ENVIADA"), ("avaliador_id", "x")]:
        dados = tecnica.completo()
        dados[campo] = valor
        assert tecnica.salvar(client, dados).status_code == 422


@pytest.mark.parametrize("nota", ["10.01", "-1", "NaN", "Infinity"])
def test_nota_fora_da_escala_e_recusada_mesmo_no_rascunho(client, tecnica, nota):
    dados = tecnica.completo()
    dados["notas"][0]["nota"] = nota
    assert tecnica.salvar(client, dados).status_code == 422
    assert tecnica.registros() == []


def test_criterio_de_outra_rubrica_ou_repetido_e_recusado(client, tecnica):
    _, (criterio_cientifico,) = tecnica.rubrica("PROPOSTA", [(100, 0, 10)])
    dados = tecnica.completo()
    dados["notas"][0]["criterio_id"] = str(criterio_cientifico)
    assert tecnica.salvar(client, dados).status_code == 422
    dados = tecnica.completo()
    dados["notas"][1]["criterio_id"] = dados["notas"][0]["criterio_id"]
    assert tecnica.salvar(client, dados).status_code == 422
    assert tecnica.registros() == []


def test_avaliacao_enviada_e_imutavel(client, tecnica, sql):
    assert tecnica.enviar(client, tecnica.completo()).status_code == 200
    assert tecnica.salvar(client, tecnica.completo("NAO_APROVADO")).status_code == 409
    assert tecnica.enviar(client, tecnica.completo("NAO_APROVADO")).status_code == 409
    assert tecnica.enviar(client).status_code == 409
    assert tecnica.consultar(client).json()["classificacao"] == "PRODUTOS_STARTUPS"

    # O banco também recusa, mesmo fora da API.
    avaliacao_id = tecnica.registros()[0]["id"]
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_imutavel"):
        sql(
            "UPDATE avaliacoes_tecnicas SET classificacao = 'NAO_APROVADO' WHERE id = :a",
            a=avaliacao_id,
        )
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_imutavel"):
        sql(
            "UPDATE notas_criterio_avaliacao_tecnica SET nota = 0 WHERE avaliacao_id = :a",
            a=avaliacao_id,
        )
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_imutavel"):
        sql("DELETE FROM notas_criterio_avaliacao_tecnica WHERE avaliacao_id = :a", a=avaliacao_id)


def test_envios_simultaneos_geram_um_sucesso_e_um_conflito(client, tecnica):
    barreira = Barrier(2)

    def enviar():
        barreira.wait()
        return tecnica.enviar(client, tecnica.completo()).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codigos = sorted(pool.map(lambda _: enviar(), range(2)))
    assert codigos == [200, 409]
    assert len(tecnica.registros()) == 1


# ---------- autorização e sigilo ----------


@pytest.mark.parametrize("operacao", ["salvar", "enviar", "consultar"])
def test_avaliador_nao_designado_recebe_404(client, tecnica, operacao):
    resposta = getattr(tecnica, operacao)(client, quem=tecnica.avaliadores[1])
    assert resposta.status_code == 404
    assert tecnica.registros() == []


def test_avaliador_nao_ve_a_avaliacao_do_colega(client, tecnica):
    colega = tecnica.avaliadores[1]
    tecnica.designar(tecnica.projeto_id, colega)
    assert tecnica.salvar(client, tecnica.completo()).status_code == 200
    assert tecnica.consultar(client, quem=colega).status_code == 404


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "MENTOR", "COMITE_CIENTIFICO", "ORGANIZADOR"])
def test_perfis_fora_do_comite_tecnico_nao_avaliam(client, tecnica, papel):
    usuario = tecnica.usuario_no_banco(papel=papel, senha=None)
    assert tecnica.salvar(client, quem=usuario).status_code == 403
    assert tecnica.consultar(client, quem=usuario).status_code == 403


def test_sem_token_recebe_401(client, tecnica):
    assert client.put(f"{tecnica.url}/rascunho", json={}).status_code == 401


def test_designacao_removida_tira_o_acesso(client, tecnica, sql):
    sql(
        "UPDATE designacoes_projeto_final SET removida_em = now(), removida_por = :o"
        " WHERE submissao_id = :s",
        o=tecnica.organizador["id"],
        s=tecnica.projeto_id,
    )
    assert tecnica.salvar(client).status_code == 404


def test_mentor_da_equipe_fica_impedido_rn13(client, tecnica):
    tecnica.mentorar(tecnica.projeto_id, tecnica.autor, encerrada=True)
    assert tecnica.salvar(client).status_code == 404
    assert tecnica.registros() == []


def test_avaliador_desativado_perde_o_acesso(client, tecnica, sql):
    sql("UPDATE usuarios SET situacao_conta = 'PENDENTE' WHERE id = :u", u=tecnica.autor["id"])
    assert tecnica.salvar(client).status_code in (403, 404)
    assert tecnica.registros() == []


# ---------- pré-condições ----------


def test_projeto_sem_submissao_final_valida_responde_409(client, tecnica):
    tecnica.remover_submissao_final()
    assert tecnica.salvar(client).status_code == 409
    assert tecnica.enviar(client, tecnica.completo()).status_code == 409
    assert tecnica.registros() == []


def test_rubrica_do_projeto_final_nao_publicada_responde_409(client, tecnica, sql):
    sql("DELETE FROM rubricas WHERE id = :r", r=tecnica.rubrica_id)
    tecnica.rubrica_id, tecnica.criterios = tecnica.rubrica("PROJETO_FINAL", [(100, 0, 10)])
    assert tecnica.salvar(client).status_code == 409
    assert tecnica.registros() == []


def test_rubrica_da_proposta_nao_serve_para_o_projeto_final(client, tecnica, sql):
    sql("DELETE FROM rubricas WHERE id = :r", r=tecnica.rubrica_id)
    rubrica_proposta, _ = tecnica.rubrica("PROPOSTA", [(100, 0, 10)])
    tecnica.publicar(rubrica_proposta)
    assert tecnica.salvar(client).status_code == 409


def test_banco_recusa_avaliacao_com_rubrica_da_proposta(tecnica, sql):
    rubrica_proposta, _ = tecnica.rubrica("PROPOSTA", [(100, 0, 10)])
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_rubrica"):
        sql(
            "INSERT INTO avaliacoes_tecnicas (submissao_id, equipe_id, hackathon_id,"
            " avaliador_id, rubrica_id) VALUES (:s, :e, :h, :a, :r)",
            s=tecnica.projeto_id,
            e=tecnica.equipe_de[tecnica.projeto_id],
            h=tecnica.hackathon_id,
            a=tecnica.autor["id"],
            r=rubrica_proposta,
        )


@pytest.mark.parametrize("status", ["FINALIZADO", "CANCELADO"])
def test_hackathon_encerrado_bloqueia_a_avaliacao(client, tecnica, status):
    tecnica.definir_status(status)
    assert tecnica.salvar(client).status_code == 409
    assert tecnica.registros() == []


# ---------- integração com a designação (BE-S6-09) ----------


def test_redistribuir_projeto_com_avaliacao_iniciada_responde_409(client, tecnica):
    assert tecnica.salvar(client).status_code == 200
    outros = tecnica.avaliadores[1:3]
    resposta = tecnica.redistribuir(client, tecnica.projeto_id, outros)
    assert resposta.status_code == 409
    assert tecnica.avaliadores_do(tecnica.projeto_id) == {tecnica.autor["id"]}


def test_distribuicao_pula_projeto_com_avaliacao_iniciada(client, tecnica):
    assert tecnica.salvar(client).status_code == 200
    resposta = tecnica.distribuir(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["designacoes_criadas"] == 0
    assert tecnica.avaliadores_do(tecnica.projeto_id) == {tecnica.autor["id"]}
