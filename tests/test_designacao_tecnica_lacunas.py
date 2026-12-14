import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Hackathon
from app.services import avaliacao_tecnica
from tests.test_avaliacao_tecnica import tecnica
from tests.test_convites import com_token
from tests.test_designacao_projetos_finais import tecnico

__all__ = ["tecnica", "tecnico"]


@pytest.mark.parametrize(
    ("metodo", "rota"), [("post", "distribuir"), ("get", "designacoes"), ("get", "conflitos")]
)
def test_designacoes_de_edicao_inexistente_retornam_404(client, tecnico, metodo, rota):
    resposta = client.request(
        metodo,
        f"/admin/hackathons/{uuid4()}/avaliacao-tecnica/{rota}",
        headers=com_token(tecnico.organizador["id"]),
    )
    assert resposta.status_code == 404, resposta.text
    assert tecnico.designacoes() == []


def test_distribuicao_ignora_designacao_legada_de_proposta_reprovada(client, tecnico):
    (aprovada,) = tecnico.pronto(1, 3, 2)
    reprovada = tecnico.projeto(aprovada=False)
    avaliador = tecnico.avaliadores[0]
    tecnico.designar(reprovada, avaliador)
    legado = tecnico.designacoes(reprovada, vigentes=False)

    resposta = tecnico.distribuir(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["projetos_distribuidos"] == 1
    assert resposta.json()["designacoes_criadas"] == 2
    assert len(tecnico.avaliadores_do(aprovada)) == 2
    assert tecnico.designacoes(reprovada, vigentes=False) == legado


def test_substituicao_de_proposta_reprovada_retorna_404_sem_mudar_designacao(client, tecnico):
    reprovada = tecnico.projeto(aprovada=False)
    autor, substituto = tecnico.avaliador(), tecnico.avaliador()
    tecnico.designar(reprovada, autor)
    antes = tecnico.designacoes(reprovada, vigentes=False)
    designacao = antes[0]["id"]

    resposta = client.post(
        f"/admin/projetos-finais/{reprovada}/designacoes/{designacao}/substituir",
        json={"substituto_id": str(substituto["id"]), "motivo": "Recomposição"},
        headers=com_token(tecnico.organizador["id"]),
    )
    assert resposta.status_code == 404, resposta.text
    assert tecnico.designacoes(reprovada, vigentes=False) == antes


def test_designacao_antecipada_sem_submissao_final_nao_disponibiliza_pdf(client, tecnico):
    (projeto,) = tecnico.pronto(1, 2, 2)
    avaliador = tecnico.avaliadores[0]
    tecnico.designar(projeto, avaliador)
    rota = f"/comite-tecnico/projetos-finais/{projeto}"
    headers = com_token(avaliador["id"])

    consulta = client.get(rota, headers=headers)
    assert consulta.status_code == 200, consulta.text
    assert consulta.json()["submissao_final"] is None
    relatorio = client.get(f"{rota}/relatorio", headers=headers)
    assert relatorio.status_code == 404, relatorio.text


def test_avaliacao_revalida_designacao_removida_enquanto_aguarda_trava(
    client, tecnica, monkeypatch
):
    autor, colega, substituto = tecnica.avaliadores
    consultar = avaliacao_tecnica.get_projeto_designado
    primeira_consulta = Event()
    pode_prosseguir = Event()

    async def aguardar_redistribuicao(db, submissao_id, avaliador_id):
        designacao = await consultar(db, submissao_id, avaliador_id)
        if not primeira_consulta.is_set():
            assert designacao is not None
            primeira_consulta.set()
            assert await asyncio.to_thread(pode_prosseguir.wait, 15)
        return designacao

    monkeypatch.setattr(avaliacao_tecnica, "get_projeto_designado", aguardar_redistribuicao)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pedido = pool.submit(tecnica.salvar, client, tecnica.completo(), quem=autor)
        try:
            assert primeira_consulta.wait(timeout=15)
            troca = tecnica.redistribuir(client, tecnica.projeto_id, [colega, substituto])
            assert troca.status_code == 200, troca.text
        finally:
            pode_prosseguir.set()
        resposta = pedido.result(timeout=15)

    assert resposta.status_code == 404, resposta.text
    assert tecnica.registros() == []
    assert tecnica.avaliadores_do(tecnica.projeto_id) == {colega["id"], substituto["id"]}


@pytest.mark.parametrize("operacao", ["configurar", "redistribuir", "substituir", "conflito"])
def test_falha_de_integridade_reverte_operacao_de_designacao(
    client, tecnico, sql, monkeypatch, operacao
):
    (projeto,) = tecnico.pronto(1, 3, 2)
    primeiro, segundo, terceiro = tecnico.avaliadores
    tecnico.designar(projeto, primeiro)
    tecnico.designar(projeto, segundo)
    antes = tecnico.designacoes(projeto, vigentes=False)
    admin = f"/admin/hackathons/{tecnico.hackathon_id}/avaliacao-tecnica"
    headers = com_token(tecnico.organizador["id"])
    designacao = next(d for d in antes if d["avaliador_id"] == primeiro["id"])
    original = AsyncSession.commit
    falhas = []

    if operacao == "configurar":
        metodo, url = "patch", f"{admin}/configuracao"
        corpo = {"avaliadores_por_projeto_final": 3}
    elif operacao == "redistribuir":
        metodo, url = "put", f"/admin/projetos-finais/{projeto}/avaliadores"
        corpo = {"avaliador_ids": [str(segundo["id"]), str(terceiro["id"])]}
    elif operacao == "substituir":
        sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=primeiro["id"])
        metodo = "post"
        url = f"/admin/projetos-finais/{projeto}/designacoes/{designacao['id']}/substituir"
        corpo = {"substituto_id": str(terceiro["id"]), "motivo": "Conta desativada"}
    else:
        metodo, url = "post", f"{admin}/conflitos"
        corpo = {
            "equipe_id": str(tecnico.equipe_de[projeto]),
            "avaliador_id": str(terceiro["id"]),
            "motivo": "Orientação acadêmica",
        }

    async def falhar(db):
        if not any(
            isinstance(item, Hackathon) and item.id == tecnico.hackathon_id
            for item in db.identity_map.values()
        ):
            return await original(db)
        await db.flush()
        falhas.append(operacao)
        raise IntegrityError("confirmar operação", {}, ValueError("unique constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(AsyncSession, "commit", falhar)
        resposta = client.request(metodo, url, headers=headers, json=corpo)
        assert resposta.status_code == 400, resposta.text
        assert falhas == [operacao]

    assert tecnico.designacoes(projeto, vigentes=False) == antes
    assert client.get(f"{admin}/conflitos", headers=headers).json() == []
    assert (
        sql(
            "SELECT avaliadores_por_projeto_final AS quantidade FROM hackathon WHERE id = :h",
            h=tecnico.hackathon_id,
        )[0]["quantidade"]
        == 2
    )

    repetida = client.request(metodo, url, headers=headers, json=corpo)
    assert repetida.status_code == (201 if operacao == "conflito" else 200), repetida.text
