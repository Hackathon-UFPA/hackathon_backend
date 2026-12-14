from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Hackathon
from app.schemas.avaliacao import AvaliacaoRascunho
from app.schemas.avaliacao_tecnica import AvaliacaoTecnicaRascunho
from app.services import avaliacao as avaliador_cientifico
from app.services import avaliacao_tecnica as avaliador_tecnico
from tests.test_avaliacao_cientifica import cientifica
from tests.test_avaliacao_designacoes import avaliacao
from tests.test_avaliacao_tecnica import tecnica
from tests.test_convites import com_token

__all__ = ["avaliacao", "cientifica", "tecnica"]


@pytest.mark.parametrize("fixture", ["cientifica", "tecnica"])
def test_avaliacao_nao_aceita_criterios_repetidos(client, request, fixture):
    cenario = request.getfixturevalue(fixture)
    dados = cenario.completo()
    dados["notas"][1]["criterio_id"] = dados["notas"][0]["criterio_id"]

    resposta = cenario.salvar(client, dados)
    assert resposta.status_code == 422, resposta.text
    assert any("Não repita critérios" in erro["msg"] for erro in resposta.json()["detail"])
    assert cenario.registros() == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("schema", "modulo"),
    [(AvaliacaoRascunho, avaliador_cientifico), (AvaliacaoTecnicaRascunho, avaliador_tecnico)],
)
def test_servico_revalida_notas_alteradas_depois_do_schema(schema, modulo):
    dados = schema(notas=[{"criterio_id": uuid4(), "nota": "8"}])
    dados.notas.append(dados.notas[0])

    with pytest.raises(HTTPException) as erro:
        modulo._validar(dados, [], definitivo=False)

    assert erro.value.status_code == 422
    assert erro.value.detail == "Não repita critérios na avaliação."


def test_enviar_avaliacao_cientifica_sem_corpo_e_sem_rascunho_retorna_404(client, cientifica):
    resposta = cientifica.enviar(client)
    assert resposta.status_code == 404, resposta.text
    assert resposta.json()["detail"] == "Avaliação não encontrada."
    assert cientifica.registros() == []


def test_avaliacao_legada_com_rubrica_de_outra_edicao_preserva_rascunho(client, cientifica, sql):
    assert cientifica.salvar(client).status_code == 200
    edicao = sql("INSERT INTO hackathon (nome) VALUES ('Outra edição') RETURNING id")[0]["id"]
    alterar = "UPDATE avaliacoes SET rubrica_id = :r WHERE submissao_id = :s"
    try:
        outra_rubrica = sql(
            "INSERT INTO rubricas (hackathon_id) VALUES (:h) RETURNING id", h=edicao
        )[0]["id"]
        sql(alterar, r=outra_rubrica, s=cientifica.proposta_id)
        antes = cientifica.registros()

        resposta = cientifica.salvar(client, cientifica.completo())
        assert resposta.status_code == 409, resposta.text
        assert "rubrica publicada" in resposta.json()["detail"]
        assert cientifica.registros() == antes
    finally:
        sql(alterar, r=cientifica.rubrica_id, s=cientifica.proposta_id)
        sql("DELETE FROM rubricas WHERE hackathon_id = :h", h=edicao)
        sql("DELETE FROM hackathon WHERE id = :h", h=edicao)


def test_avaliacao_tecnica_sem_quantidade_configurada_preserva_designacoes(client, tecnica):
    tecnica.configurar(None)
    antes = tecnica.designacoes(vigentes=False)

    resposta = tecnica.salvar(client, tecnica.completo())
    assert resposta.status_code == 409, resposta.text
    assert "quantidade de avaliadores" in resposta.json()["detail"]
    assert tecnica.registros() == []
    assert tecnica.designacoes(vigentes=False) == antes


@pytest.mark.parametrize(
    ("fixture", "modulo", "nome"),
    [
        ("cientifica", avaliador_cientifico, "substituir_notas"),
        ("tecnica", avaliador_tecnico, "substituir_notas_tecnicas"),
    ],
)
def test_falha_ao_gravar_notas_preserva_o_rascunho(
    client, request, monkeypatch, fixture, modulo, nome
):
    cenario = request.getfixturevalue(fixture)
    assert cenario.salvar(client, cenario.completo()).status_code == 200
    antes = cenario.consultar(client).json()
    dados = cenario.completo()
    dados["notas"][0]["nota"] = "8"
    dados["parecer"] = "Parecer atualizado para o envio definitivo."
    substituir = getattr(modulo, nome)

    async def falhar(db, avaliacao_id, notas):
        await substituir(db, avaliacao_id, notas)
        raise IntegrityError("salvar notas", {}, ValueError("check constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(modulo, nome, falhar)
        resposta = cenario.enviar(client, dados)
        assert resposta.status_code == 422, resposta.text

    assert cenario.consultar(client).json() == antes
    assert cenario.enviar(client, dados).status_code == 200


@pytest.mark.parametrize("configuracao", [False, True])
def test_falha_na_configuracao_ou_redistribuicao_cientifica_reverte_gravacao(
    client, avaliacao, sql, monkeypatch, configuracao
):
    (proposta,) = avaliacao.pronto(1, 3, 2)
    primeiro, segundo, terceiro = avaliacao.avaliadores
    avaliacao.designar(proposta, primeiro)
    avaliacao.designar(proposta, segundo)
    antes = avaliacao.designacoes()
    commit = AsyncSession.commit

    async def falhar(db):
        if any(
            isinstance(item, Hackathon) and item.id == avaliacao.hackathon_id
            for item in db.identity_map.values()
        ):
            await db.flush()
            raise IntegrityError("gravar distribuição", {}, ValueError("check constraint simulada"))
        return await commit(db)

    with monkeypatch.context() as contexto:
        contexto.setattr(AsyncSession, "commit", falhar)
        if configuracao:
            resposta = client.patch(
                f"/admin/hackathons/{avaliacao.hackathon_id}/avaliacao/configuracao",
                json={"avaliadores_por_proposta": 3},
                headers=com_token(avaliacao.organizador["id"]),
            )
        else:
            resposta = avaliacao.redistribuir(client, proposta, [segundo, terceiro])
        assert resposta.status_code == 422, resposta.text

    assert avaliacao.designacoes() == antes
    assert (
        sql(
            "SELECT avaliadores_por_proposta AS n FROM hackathon WHERE id = :h",
            h=avaliacao.hackathon_id,
        )[0]["n"]
        == 2
    )
