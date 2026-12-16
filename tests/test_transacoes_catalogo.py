from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.services import hackathon as servico_hackathon
from app.services import rubrica as servico_rubrica
from app.services import tema as servico_tema
from tests.test_convites import com_token
from tests.test_hackathons_admin import hackathons
from tests.test_rubrica import criterios_completos, rubrica
from tests.test_temas import temas

__all__ = ["hackathons", "rubrica", "temas"]


@pytest.mark.parametrize("integridade", [False, True])
def test_falha_ao_criar_hackathon_reverte_cadastro(
    client, hackathons, sql, monkeypatch, integridade
):
    nome = f"Edição {uuid4()}"
    salvar = servico_hackathon.salvar_hackathon

    async def falhar(db, registro):
        await salvar(db, registro)
        if integridade:
            raise IntegrityError("criar edição", {}, ValueError("check constraint simulada"))
        raise RuntimeError("falha após gravar a edição")

    with monkeypatch.context() as contexto:
        contexto.setattr(servico_hackathon, "salvar_hackathon", falhar)
        if integridade:
            resposta = hackathons.cadastrar(client, nome=nome)
            assert resposta.status_code == 422, resposta.text
        else:
            with pytest.raises(RuntimeError, match="falha após gravar a edição"):
                hackathons.cadastrar(client, nome=nome)

    assert sql("SELECT id FROM hackathon WHERE nome = :n", n=nome) == []
    assert hackathons.cadastrar(client, nome=nome).status_code == 201


def test_falha_ao_atualizar_hackathon_reverte_todos_os_campos(client, hackathons, sql, monkeypatch):
    edicao = hackathons.cadastrado(client)
    id_ = edicao["id"]
    antes = sql("SELECT * FROM hackathon WHERE id = :h", h=id_)
    salvar = servico_hackathon.salvar_hackathon

    async def falhar(db, registro):
        await salvar(db, registro)
        raise IntegrityError("atualizar edição", {}, ValueError("check constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(servico_hackathon, "salvar_hackathon", falhar)
        resposta = hackathons.editar(client, id_, {"nome": "Novo nome", "local": "Belém"})
        assert resposta.status_code == 422, resposta.text

    assert sql("SELECT * FROM hackathon WHERE id = :h", h=id_) == antes


def test_edicao_impede_troca_de_quantidade_tecnica_em_hackathon_encerrado(client, hackathons, sql):
    # Encerrar e trocar a quantidade na mesma chamada deixou de existir: o status só muda pela
    # rota de fases (RF59), então o caso que sobra é o da edição que já está encerrada.
    inicial = "FINALIZADO"
    edicao = hackathons.cadastrado(client, status=inicial, avaliadores_por_projeto_final=2)
    corpo = {"avaliadores_por_projeto_final": 3}
    resposta = hackathons.editar(client, edicao["id"], corpo)
    assert resposta.status_code == 409, resposta.text
    linha = sql(
        "SELECT status, avaliadores_por_projeto_final FROM hackathon WHERE id = :h", h=edicao["id"]
    )[0]
    assert (linha["status"], linha["avaliadores_por_projeto_final"]) == (inicial, 2)


def test_rotas_de_rubrica_de_edicao_inexistente_retornam_404(client, rubrica):
    auth = com_token(rubrica.organizador["id"])
    url = f"/hackathons/{uuid4()}/rubrica"
    rascunho = client.get(f"{url}/rascunho", headers=auth)
    publicar = client.post(f"{url}/publicar", headers=auth)
    assert rascunho.status_code == publicar.status_code == 404
    assert rascunho.json() == publicar.json()


@pytest.mark.parametrize("publicacao", [False, True])
def test_conflito_de_integridade_preserva_rubrica_anterior(
    client, rubrica, monkeypatch, publicacao
):
    rubrica.inscricoes_inicio(1)
    criterios = criterios_completos()
    assert rubrica.salvar(client, criterios).status_code == 200
    antes = rubrica.rascunho(client).json()
    if publicacao:
        salvar = servico_rubrica.salvar_rubrica

        async def falhar_publicacao(db, registro):
            await salvar(db, registro)
            raise IntegrityError("publicar", {}, ValueError("check constraint simulada"))

        with monkeypatch.context() as contexto:
            contexto.setattr(servico_rubrica, "salvar_rubrica", falhar_publicacao)
            resposta = rubrica.publicar(client)
            assert resposta.status_code == 422, resposta.text
    else:
        substituir = servico_rubrica.substituir_criterios

        async def falhar_edicao(db, rubrica_id, criterios):
            await substituir(db, rubrica_id, criterios)
            raise IntegrityError("salvar critérios", {}, ValueError("rubrica_publicada_imutavel"))

        with monkeypatch.context() as contexto:
            contexto.setattr(servico_rubrica, "substituir_criterios", falhar_edicao)
            criterios[0]["descricao"] = "Descrição atualizada"
            resposta = rubrica.salvar(client, criterios)
            assert resposta.status_code == 409, resposta.text
            assert "já foi publicada" in resposta.json()["detail"]

    assert rubrica.rascunho(client).json() == antes
    assert rubrica.publicar(client).status_code == 200


@pytest.mark.parametrize("integridade", [False, True])
def test_falha_ao_criar_tema_reverte_insercao(client, temas, monkeypatch, integridade):
    criar = servico_tema.criar_tema

    async def falhar(db, tema):
        await criar(db, tema)
        if integridade:
            raise IntegrityError("criar tema", {}, ValueError("check constraint simulada"))
        raise RuntimeError("falha após criar tema")

    with monkeypatch.context() as contexto:
        contexto.setattr(servico_tema, "criar_tema", falhar)
        if integridade:
            assert temas.cadastrar(client).status_code == 422
        else:
            with pytest.raises(RuntimeError, match="falha após criar tema"):
                temas.cadastrar(client)

    assert temas.listar(client).json() == []
    assert temas.cadastrar(client).status_code == 201


def test_exclusao_traduz_a_restricao_de_tema_referenciado(client, temas, monkeypatch):
    tema = temas.cadastrado(client)
    proposta = temas.requisitar(client, dados={"tema_id": tema["id"]})
    assert proposta.status_code == 201, proposta.text
    with monkeypatch.context() as contexto:
        contexto.setattr(servico_tema, "tema_tem_propostas", AsyncMock(return_value=False))
        resposta = temas.excluir(client, tema["id"])
    assert resposta.status_code == 409, resposta.text
    assert temas.listar(client).json()[0]["id"] == tema["id"]
    assert str(temas.linhas()[0]["tema_id"]) == proposta.json()["tema_id"]


def test_edicao_do_tema_deduplica_e_ordena_ods(client, temas):
    tema = temas.cadastrado(client)
    resposta = temas.editar(client, tema["id"], {"ods": [17, 1, 13, 1, 17]})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["ods"] == [1, 13, 17]
    assert temas.listar(client).json()[0]["ods"] == [1, 13, 17]
