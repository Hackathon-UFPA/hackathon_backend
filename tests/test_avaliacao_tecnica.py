"""BE-S6-10 (RF16, RF48, RF49, RN10 a RN13, RN20): avaliação técnica dos projetos finais."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import event
from sqlalchemy.exc import DBAPIError

from app.db.db import async_engine
from tests.conftest import limpar_versoes_finais
from tests.test_convites import com_token
from tests.test_designacao_projetos_finais import CenarioTecnico

CLASSIFICACOES = ["IDEIAS_INOVADORAS", "PRODUTOS_STARTUPS", "NAO_APROVADO"]


def test_avaliacao_tecnica_aguarda_encerramento_do_prazo(client, tecnica, sql):
    sql(
        "UPDATE marcos_mentoria SET data_limite=now()+interval '1 day' WHERE id=:m",
        m=tecnica.marco_id,
    )
    resposta = tecnica.salvar(client)
    assert resposta.status_code == 409
    assert tecnica.registros() == []


def test_avaliadores_fixam_ultima_versao_e_impedem_reabertura(client, tecnica, sql):
    segunda = sql(
        "INSERT INTO versoes_submissao_final(entrega_id, submissao_id, numero, repositorio_url,"
        " repositorio_validado_em, relatorio_pdf, enviado_por, enviado_em, data_limite_no_envio,"
        " conteudo_hash) SELECT entrega_id, submissao_id, 2, repositorio_url,"
        " repositorio_validado_em, decode('2550444632','hex'), enviado_por, enviado_em,"
        " data_limite_no_envio, 'segunda' FROM versoes_submissao_final WHERE id=:v RETURNING id",
        v=tecnica.versao_id,
    )[0]["id"]
    primeira = tecnica.salvar(client)
    assert primeira.status_code == 200, primeira.text
    assert primeira.json()["versao_id"] == str(segunda)
    outra = tecnica.salvar(client, quem=tecnica.avaliadores[1])
    assert outra.status_code == 200, outra.text
    assert outra.json()["versao_id"] == str(segunda)
    projeto = client.get(
        f"/comite-tecnico/projetos-finais/{tecnica.projeto_id}",
        headers=com_token(tecnica.autor["id"]),
    )
    assert projeto.json()["submissao_final"]["versao_id"] == str(segunda)
    arquivo = client.get(
        f"/comite-tecnico/projetos-finais/{tecnica.projeto_id}/relatorio",
        headers=com_token(tecnica.autor["id"]),
    )
    assert arquivo.content == b"%PDF2"
    with pytest.raises(DBAPIError, match="fk_avaliacao_tecnica_versao_fixada"):
        sql(
            "UPDATE avaliacoes_tecnicas SET versao_id=:v WHERE id=:a",
            v=tecnica.versao_id,
            a=primeira.json()["id"],
        )
    resposta = client.patch(
        f"/admin/hackathons/{tecnica.hackathon_id}/mentoria/marcos/{tecnica.marco_id}",
        headers=com_token(tecnica.organizador["id"]),
        json={"data_limite": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
    )
    assert resposta.status_code == 409, resposta.text


@pytest.mark.parametrize("estado", ["ACESSIVEL", "INDISPONIVEL_RESTRITO", "FALHA_TEMPORARIA"])
def test_avaliador_designado_revalida_repositorio(client, tecnica, monkeypatch, estado):
    from fastapi import HTTPException

    from app.services import mentoria

    async def validar(url):
        if estado != "ACESSIVEL":
            raise HTTPException(422 if estado == "INDISPONIVEL_RESTRITO" else 503, estado)

    monkeypatch.setattr(mentoria, "validar_repositorio", validar)
    projeto_url = f"/comite-tecnico/projetos-finais/{tecnica.projeto_id}"
    auth = com_token(tecnica.autor["id"])
    consulta = client.get(projeto_url, headers=auth)
    assert consulta.status_code == 200, consulta.text
    original = consulta.json()["submissao_final"]
    assert original["repositorio"]["estado_revalidacao"] is None
    assert original["repositorio"]["revalidado_em"] is None
    # A consulta técnica deve continuar usando a versão fixada para avaliação.
    assert tecnica.salvar(client).status_code == 200
    equipe = tecnica.equipe_de[tecnica.projeto_id]
    caminho = (
        f"/equipes/{equipe}/mentoria/submissao-final/versoes/"
        f"{tecnica.versao_id}/revalidar-repositorio"
    )
    resposta = client.post(caminho, headers=com_token(tecnica.autor["id"]))
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["estado"] == estado

    async def nao_consultar(url):
        pytest.fail("Consultas de projeto técnico não podem acessar o GitHub")

    monkeypatch.setattr(mentoria, "validar_repositorio", nao_consultar)
    detalhe = client.get(projeto_url, headers=auth).json()["submissao_final"]
    consultas = []

    def registrar(conn, cursor, statement, parameters, context, executemany):
        consultas.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", registrar)
    try:
        lista = client.get("/comite-tecnico/projetos-finais", headers=auth).json()
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", registrar)
    assert sum("verificacoes_repositorio_final" in consulta for consulta in consultas) == 1
    assert all("versoes_submissao_final.relatorio_pdf" not in consulta for consulta in consultas)
    assert lista[0]["submissao_final"] == detalhe
    assert detalhe == original | {
        "repositorio": original["repositorio"]
        | {
            "estado_revalidacao": estado,
            "revalidado_em": resposta.json()["verificado_em"],
        }
    }


def test_reenvio_bloqueado_mesmo_com_prazo_reaberto_fora_da_api(client, tecnica, sql):
    from tests.test_versoes_submissao_final import pdf

    assert tecnica.salvar(client).status_code == 200
    sql(
        "UPDATE marcos_mentoria SET data_limite=now()+interval '1 day' WHERE id=:m",
        m=tecnica.marco_id,
    )
    sql(
        "UPDATE hackathon SET treinamento_concluido_em=now()-interval '10 days',"
        " treinamento_concluido_por=:u, data_inicio=now()-interval '20 days' WHERE id=:h",
        h=tecnica.hackathon_id,
        u=tecnica.organizador["id"],
    )
    equipe = tecnica.equipe_de[tecnica.projeto_id]
    sql("UPDATE equipes SET situacao='HOMOLOGADA' WHERE id=:e", e=equipe)
    resposta = client.post(
        f"/equipes/{equipe}/mentoria/submissao-final/reenviar",
        params={"repositorio_url": "https://github.com/equipe/projeto"},
        content=pdf(),
        headers=com_token(tecnica.lider_de[tecnica.projeto_id]["id"])
        | {"Content-Type": "application/pdf"},
    )
    assert resposta.status_code == 409, resposta.text
    assert "avaliação técnica" in resposta.json()["detail"]


def test_download_da_equipe_acompanha_designacao_tecnica(client, tecnica):
    equipe = tecnica.equipe_de[tecnica.projeto_id]
    url = f"/equipes/{equipe}/mentoria/submissao-final"
    autor, colega, substituto = tecnica.avaliadores

    def consultar(avaliador, status):
        auth = com_token(avaliador["id"])
        detalhe = client.get(url, headers=auth)
        arquivo = client.get(url + "/relatorio", headers=auth)
        assert detalhe.status_code == arquivo.status_code == status
        if status == 200:
            assert detalhe.json()["versao_id"] == str(tecnica.versao_id)
            assert arquivo.content == b"%PDF"

    consultar(autor, 200)
    consultar(substituto, 403)
    troca = tecnica.redistribuir(client, tecnica.projeto_id, [colega, substituto])
    assert troca.status_code == 200, troca.text
    consultar(autor, 403)
    consultar(substituto, 200)


class CenarioAvaliacaoTecnica(CenarioTecnico):
    """Um projeto final designado ao `autor`, com submissão final válida e rubrica publicada."""

    def __init__(self, sql, usuario_no_banco):
        super().__init__(sql, usuario_no_banco)
        (self.projeto_id,) = self.pronto(1, 3, 2)
        self.autor = self.avaliadores[0]
        self.designar(self.projeto_id, self.autor)
        self.designar(self.projeto_id, self.avaliadores[1])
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
                prazo=datetime.now(UTC) - timedelta(seconds=1),
            )[0]["id"]
        entrega_id = uuid4()
        self.sql(
            "INSERT INTO entregas_mentoria(id, marco_id, equipe_id, hackathon_id, enviado_por,"
            " enviado_em, data_limite_no_envio, descricao, referencias)"
            " SELECT :id, m.id, :e, m.hackathon_id, :autor, m.data_limite, m.data_limite, 'Final',"
            " '{https://github.com/a/b}' FROM marcos_mentoria m WHERE m.id = :m",
            id=entrega_id,
            m=self.marco_id,
            e=self.equipe_de[self.projeto_id],
            autor=self.lider_de[self.projeto_id]["id"],
        )
        self.sql(
            "INSERT INTO submissoes_finais(entrega_id, marco_id, equipe_id, hackathon_id,"
            " submissao_id, tipo_marco) VALUES (:en, :m, :e, :h, :p, 'FINAL')",
            en=entrega_id,
            m=self.marco_id,
            e=self.equipe_de[self.projeto_id],
            h=self.hackathon_id,
            p=self.projeto_id,
        )
        self.versao_id = self.sql(
            "INSERT INTO versoes_submissao_final(entrega_id, submissao_id, numero,"
            " repositorio_url, repositorio_validado_em, relatorio_pdf, enviado_por,"
            " enviado_em, data_limite_no_envio, conteudo_hash)"
            " SELECT :e, :s, 1, 'https://github.com/a/b', now(), '\\x25504446',"
            " enviado_por, enviado_em, data_limite_no_envio, 'fixture'"
            " FROM entregas_mentoria WHERE id=:e RETURNING id",
            e=entrega_id,
            s=self.projeto_id,
        )[0]["id"]

    def remover_submissao_final(self):
        limpar_versoes_finais(self.hackathon_id)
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

    def designacao_de(self, avaliador):
        return next(
            d for d in self.designacoes(self.projeto_id) if d["avaliador_id"] == avaliador["id"]
        )

    def substituir(self, client, atual, substituto, quem=None, motivo="Perda de elegibilidade"):
        designacao = self.designacao_de(atual)
        url = f"/admin/projetos-finais/{self.projeto_id}/designacoes/{designacao['id']}/substituir"
        return client.post(
            url,
            json={"substituto_id": str(substituto["id"]), "motivo": motivo},
            headers=com_token((quem or self.organizador)["id"]),
        )

    def limpar(self):
        h = self.hackathon_id
        limpar_versoes_finais(h)
        self.sql("DELETE FROM submissoes_finais WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM entregas_mentoria WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM marcos_mentoria WHERE hackathon_id = :h", h=h)
        self.sql("DELETE FROM rubricas WHERE hackathon_id = :h", h=h)
        super().limpar()


@pytest.fixture
def tecnica(sql, usuario_no_banco, limpar_avaliacoes_tecnicas):
    cenario = CenarioAvaliacaoTecnica(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        limpar_avaliacoes_tecnicas(cenario.hackathon_id)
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
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_imutavel"):
        sql("DELETE FROM avaliacoes_tecnicas WHERE id = :a", a=avaliacao_id)
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_imutavel"):
        sql("TRUNCATE notas_criterio_avaliacao_tecnica")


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
    resposta = getattr(tecnica, operacao)(client, quem=tecnica.avaliadores[2])
    assert resposta.status_code == 404
    assert tecnica.registros() == []


def test_avaliador_nao_ve_a_avaliacao_do_colega(client, tecnica):
    colega = tecnica.avaliadores[1]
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
            " avaliador_id, rubrica_id, designacao_id) VALUES (:s, :e, :h, :a, :r, :d)",
            s=tecnica.projeto_id,
            e=tecnica.equipe_de[tecnica.projeto_id],
            h=tecnica.hackathon_id,
            a=tecnica.autor["id"],
            r=rubrica_proposta,
            d=tecnica.designacao_de(tecnica.autor)["id"],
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
    assert tecnica.avaliadores_do(tecnica.projeto_id) == {a["id"] for a in tecnica.avaliadores[:2]}


def test_distribuicao_pula_projeto_com_avaliacao_iniciada(client, tecnica):
    assert tecnica.salvar(client).status_code == 200
    resposta = tecnica.distribuir(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["designacoes_criadas"] == 0
    assert tecnica.avaliadores_do(tecnica.projeto_id) == {a["id"] for a in tecnica.avaliadores[:2]}


def test_aumentar_quantidade_exige_regularizar_distribuicao_antes_do_rascunho(client, tecnica):
    configuracao = client.patch(
        f"/admin/hackathons/{tecnica.hackathon_id}/avaliacao-tecnica/configuracao",
        json={"avaliadores_por_projeto_final": 3},
        headers=com_token(tecnica.organizador["id"]),
    )
    assert configuracao.status_code == 200, configuracao.text
    assert len(tecnica.designacoes()) == 2

    resposta = tecnica.salvar(client)
    assert resposta.status_code == 409, resposta.text
    assert "regularize a distribuição antes da primeira avaliação" in resposta.json()["detail"]
    assert tecnica.registros() == []

    distribuicao = tecnica.distribuir(client)
    assert distribuicao.status_code == 200, distribuicao.text
    assert distribuicao.json()["designacoes_criadas"] == 1
    assert len(tecnica.designacoes()) == 3
    rascunho = tecnica.salvar(client)
    assert rascunho.status_code == 200, rascunho.text
    assert rascunho.json()["status"] == "RASCUNHO"


@pytest.mark.parametrize("especifica", [True, False])
@pytest.mark.parametrize(
    ("persistida", "solicitada", "codigo"),
    [(2, 3, 409), (2, None, 409), (None, 2, 409), (2, 2, 200), (None, None, 200)],
)
def test_rascunho_trava_quantidade(client, tecnica, especifica, persistida, solicitada, codigo):
    assert tecnica.salvar(client).status_code == 200
    tecnica.configurar(persistida)
    url = f"/admin/hackathons/{tecnica.hackathon_id}"
    headers = com_token(tecnica.organizador["id"])
    if especifica:
        url += "/avaliacao-tecnica/configuracao"
    resposta = client.patch(
        url, json={"avaliadores_por_projeto_final": solicitada}, headers=headers
    )
    assert resposta.status_code == codigo, resposta.text
    if codigo == 409:
        assert "já tem avaliação técnica" in resposta.json()["detail"]
    alteracao = client.patch(
        f"/admin/hackathons/{tecnica.hackathon_id}",
        json={"nome": "Nome atualizado", "avaliadores_por_projeto_final": persistida},
        headers=headers,
    )
    assert alteracao.status_code == 200, alteracao.text
    assert alteracao.json()["nome"] == "Nome atualizado"
    assert alteracao.json()["avaliadores_por_projeto_final"] == persistida


def test_substituicao_preserva_rascunho_e_nao_o_reutiliza(client, tecnica, sql):
    autor, colega, substituto = tecnica.avaliadores
    antiga = tecnica.designacao_de(autor)
    assert tecnica.salvar(client, tecnica.completo()).status_code == 200
    assert tecnica.enviar(client, tecnica.completo(), quem=colega).status_code == 200
    registros_originais = {a["id"]: dict(a) for a in tecnica.registros()}
    assert tecnica.substituir(client, autor, substituto).status_code == 409

    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=autor["id"])
    assert tecnica.substituir(client, autor, colega).status_code == 409
    assert tecnica.substituir(client, autor, substituto, quem=colega).status_code == 403
    resposta = tecnica.substituir(client, autor, substituto, motivo="Conta desativada")
    assert resposta.status_code == 200, resposta.text
    nova = tecnica.designacao_de(substituto)
    assert nova["substitui_designacao_id"] == antiga["id"]
    retirada = next(d for d in tecnica.designacoes(vigentes=False) if d["id"] == antiga["id"])
    assert retirada["removida_em"] is not None
    assert retirada["removida_por"] == tecnica.organizador["id"]
    assert retirada["motivo_substituicao"] == "Conta desativada"
    assert {a["id"]: dict(a) for a in tecnica.registros()} == registros_originais
    assert tecnica.consultar(client, quem=substituto).status_code == 404

    sql("UPDATE usuarios SET ativo = true WHERE id = :u", u=autor["id"])
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=substituto["id"])
    assert tecnica.substituir(client, substituto, autor).status_code == 200
    assert tecnica.consultar(client).status_code == 404
    assert tecnica.salvar(client).status_code == 200
    designacoes_avaliadas = {a["designacao_id"] for a in tecnica.registros()}
    assert antiga["id"] in designacoes_avaliadas
    assert tecnica.designacao_de(autor)["id"] in designacoes_avaliadas


def test_conflito_declarado_apos_rascunho_permite_substituicao(client, tecnica):
    autor, impedido, substituto = tecnica.avaliadores
    assert tecnica.salvar(client).status_code == 200
    assert tecnica.conflito(client, tecnica.projeto_id, autor).status_code == 201
    assert tecnica.consultar(client).status_code == 404
    tecnica.mentorar(tecnica.projeto_id, impedido, encerrada=True)
    assert tecnica.substituir(client, autor, impedido).status_code == 409
    dev = tecnica.usuario_no_banco(papel="DEV", senha=None)
    assert tecnica.substituir(client, autor, substituto, quem=dev).status_code == 200


def test_ranking_ignora_avaliacao_removida_mesmo_com_nova_designacao(client, tecnica, sql):
    autor, colega, substituto = tecnica.avaliadores
    sql(
        "UPDATE hackathon SET peso_comite_cientifico = 40, peso_comite_tecnico = 60 WHERE id = :h",
        h=tecnica.hackathon_id,
    )
    assert tecnica.enviar(client, tecnica.completo()).status_code == 200
    assert tecnica.enviar(client, tecnica.completo(), quem=colega).status_code == 200
    url = f"/admin/hackathons/{tecnica.hackathon_id}"
    headers = com_token(tecnica.organizador["id"])
    assert client.get(f"{url}/ranking", headers=headers).json()["pode_liberar_para_equipes"]

    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=autor["id"])
    recusa = tecnica.substituir(client, autor, substituto)
    assert recusa.status_code == 409
    assert "regularização administrativa" in recusa.json()["detail"]
    assert not client.get(f"{url}/ranking", headers=headers).json()["pode_liberar_para_equipes"]

    # Simula histórico removido por uma operação administrativa externa à API.
    sql("UPDATE usuarios SET ativo = true WHERE id = :u", u=autor["id"])
    sql(
        "UPDATE designacoes_projeto_final SET removida_em = now(), removida_por = :u WHERE id = :d",
        d=tecnica.designacao_de(autor)["id"],
        u=tecnica.organizador["id"],
    )
    tecnica.designar(tecnica.projeto_id, autor)
    ranking = client.get(f"{url}/ranking", headers=headers).json()
    assert not ranking["pode_liberar_para_equipes"]
    assert ranking["projetos_pendentes"][0]["composicao"]["avaliacoes_tecnicas"] == 1
    liberacao = client.put(
        f"{url}/nota-final/visibilidade", json={"visivel_para_equipes": True}, headers=headers
    )
    assert liberacao.status_code == 409, liberacao.text
    assert tecnica.enviar(client, tecnica.completo()).status_code == 200
    assert client.get(f"{url}/ranking", headers=headers).json()["pode_liberar_para_equipes"]


@pytest.mark.parametrize(
    ("nota", "parecer", "classificacao", "data"),
    [
        ("8", None, "PRODUTOS_STARTUPS", True),
        ("8", " \t\n", "PRODUTOS_STARTUPS", True),
        (None, "Parecer", "PRODUTOS_STARTUPS", True),
        ("10.01", "Parecer", "PRODUTOS_STARTUPS", True),
        ("-0.01", "Parecer", "PRODUTOS_STARTUPS", True),
        ("8", "Parecer", None, True),
        ("8", "Parecer", "PRODUTOS_STARTUPS", False),
    ],
)
def test_banco_exige_campos_validos_no_envio(
    client, tecnica, sql, nota, parecer, classificacao, data
):
    assert tecnica.salvar(client, tecnica.completo()).status_code == 200
    with pytest.raises(DBAPIError, match="ck_avaliacoes_tecnicas_envio"):
        sql(
            "UPDATE avaliacoes_tecnicas SET status = 'ENVIADA', nota_final = CAST(:n AS numeric),"
            " parecer = :p, classificacao = CAST(:c AS classificacao_projeto_final),"
            " enviada_em = CASE WHEN :data THEN now() END WHERE id = :a",
            n=nota,
            p=parecer,
            c=classificacao,
            data=data,
            a=tecnica.registros()[0]["id"],
        )


def test_banco_exige_criterios_da_rubrica_com_notas_validas(client, tecnica, sql):
    assert tecnica.salvar(client).status_code == 200
    avaliacao_id = tecnica.registros()[0]["id"]
    _, (externo,) = tecnica.rubrica("PROPOSTA", [(100, 0, 10)])
    inserir = (
        "INSERT INTO notas_criterio_avaliacao_tecnica (avaliacao_id, criterio_id, nota)"
        " VALUES (:a, :c, :n)"
    )
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_criterio"):
        sql(inserir, a=avaliacao_id, c=externo, n=5)
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_criterio"):
        sql(inserir, a=avaliacao_id, c=tecnica.criterios[1], n=6)
    sql(inserir, a=avaliacao_id, c=tecnica.criterios[0], n=9)
    with pytest.raises(DBAPIError, match="uq_notas_avaliacao_tecnica_criterio"):
        sql(inserir, a=avaliacao_id, c=tecnica.criterios[0], n=9)
    with pytest.raises(DBAPIError, match="avaliacao_tecnica_notas"):
        sql(
            "UPDATE avaliacoes_tecnicas SET status = 'ENVIADA', nota_final = 8,"
            " parecer = 'Parecer', classificacao = 'IDEIAS_INOVADORAS',"
            " enviada_em = now() WHERE id = :a",
            a=avaliacao_id,
        )
