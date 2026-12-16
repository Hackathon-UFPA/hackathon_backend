import asyncio
from unittest.mock import AsyncMock, call, create_autospec
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Hackathon, SubmissaoFinal, Usuario
from app.services import mentoria
from tests.test_atribuicoes_mentor import headers, s
from tests.test_painel_mentor import calendario
from tests.test_versoes_submissao_final import enviar, final, pdf

__all__ = ["calendario", "final", "s"]


@pytest.mark.unit
def test_confirmacao_grava_entrega_e_submissao_antes_de_notificar():
    db = create_autospec(AsyncSession, instance=True)
    submissao = SubmissaoFinal(
        entrega_id=uuid4(),
        marco_id=uuid4(),
        equipe_id=uuid4(),
        hackathon_id=uuid4(),
        submissao_id=uuid4(),
    )
    antes_do_aviso = [call.flush(), call.add(submissao), call.flush()]

    async def avisar():
        assert db.mock_calls == antes_do_aviso

    asyncio.run(mentoria._confirmar(db, submissao_final=submissao, avisar=avisar))

    assert db.mock_calls == [*antes_do_aviso, call.commit()]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("restricao", "detalhe"),
    [
        (
            "versoes_submissao_final_enviado_por_chave_idempotencia_key",
            "Chave de idempotência reutilizada com outro conteúdo.",
        ),
        ("uq_marcos_mentoria_final", "A edição já possui um marco de entrega final."),
        ("uq_submissoes_finais_proposta", "A equipe já registrou sua submissão final."),
        (
            "fk_entregas_mentoria_marco_edicao",
            "A operação conflita com entregas vinculadas ao marco.",
        ),
    ],
)
def test_confirmacao_da_mentoria_reverte_e_traduz_o_conflito_de_integridade(restricao, detalhe):
    db = create_autospec(AsyncSession, instance=True)
    db.commit.side_effect = IntegrityError("COMMIT", {}, ValueError(restricao))

    with pytest.raises(HTTPException) as erro:
        asyncio.run(mentoria._confirmar(db))

    assert erro.value.status_code == 409
    assert erro.value.detail == detalhe
    db.commit.assert_awaited_once()
    db.rollback.assert_awaited_once()


@pytest.mark.unit
@pytest.mark.parametrize("removido", ["edicao", "equipe"])
def test_envio_interrompe_se_registro_some_antes_da_trava(monkeypatch, removido):
    db = create_autospec(AsyncSession, instance=True)
    equipe_id = uuid4()
    hackathon = Hackathon(nome="Mentoria")
    usuario = Usuario(email="participante@example.com")
    consultar_hackathon = AsyncMock(return_value=None if removido == "edicao" else hackathon)
    consultar_equipe = AsyncMock(return_value=None)
    autorizar_lider = AsyncMock()
    monkeypatch.setattr(
        mentoria, "get_hackathon_id_da_equipe", AsyncMock(return_value=hackathon.id)
    )
    monkeypatch.setattr(mentoria, "get_hackathon_compartilhado", consultar_hackathon)
    monkeypatch.setattr(mentoria, "get_equipe_by_id", consultar_equipe)
    monkeypatch.setattr(mentoria, "exigir_lider", autorizar_lider)

    with pytest.raises(HTTPException) as erro:
        asyncio.run(mentoria._equipe_para_envio(db, usuario, equipe_id))

    assert erro.value.status_code == 404
    consultar_hackathon.assert_awaited_once_with(db, hackathon.id)
    if removido == "equipe":
        consultar_equipe.assert_awaited_once_with(db, equipe_id, para_atualizar=True)
    else:
        consultar_equipe.assert_not_awaited()
    autorizar_lider.assert_not_awaited()
    db.add.assert_not_called()


def test_comite_tecnico_sem_atribuicao_nao_consulta_calendario(client, s, usuario_no_banco):
    tecnico = usuario_no_banco(papel="COMITE_TECNICO", senha=None)
    url = f"/hackathons/{s.h}/mentoria/marcos"
    assert client.get(url, headers=headers(s.organizador)).status_code == 200
    assert client.get(url, headers=headers(tecnico)).status_code == 403


@pytest.mark.parametrize("envio", ["entregas", "submissao-final"])
def test_equipe_inexistente_retorna_404_ao_consultar_e_enviar(client, usuario_no_banco, envio):
    usuario = usuario_no_banco(senha=None)
    url = f"/equipes/{uuid4()}/mentoria/{envio}"
    auth = headers(usuario)
    consulta = client.get(url, headers=auth)
    assert consulta.status_code == 404, consulta.text
    if envio == "entregas":
        resposta = client.post(
            url,
            headers=auth,
            json={"marco_id": str(uuid4()), "descricao": "Entrega", "referencias": []},
        )
    else:
        resposta = client.post(
            url,
            headers=auth | {"Content-Type": "application/pdf"},
            params={"repositorio_url": "https://github.com/equipe/projeto"},
            content=pdf(),
        )
    assert resposta.status_code == 404, resposta.text
    assert resposta.json() == consulta.json()


def test_revalidacao_propaga_erro_inesperado_sem_gravar_verificacao(
    client, final, monkeypatch, sql
):
    envio = enviar(client, final)
    assert envio.status_code == 201, envio.text
    versao_id = envio.json()["versao_id"]
    rota_versao = f"{final.url}/versoes/{versao_id}"
    rota_revalidar = f"{rota_versao}/revalidar-repositorio"
    auth = headers(final.lider)
    antes = client.get(rota_versao, headers=auth).json()

    async def falhar(url):
        raise HTTPException(502, "Erro inesperado na verificação.")

    with monkeypatch.context() as contexto:
        contexto.setattr(mentoria, "validar_repositorio", falhar)
        resposta = client.post(rota_revalidar, headers=auth)
        assert resposta.status_code == 502, resposta.text
        assert resposta.json()["detail"] == "Erro inesperado na verificação."

    assert (
        sql(
            "SELECT versao_id FROM verificacoes_repositorio_final WHERE versao_id = :v", v=versao_id
        )
        == []
    )
    assert client.get(rota_versao, headers=auth).json() == antes
    resposta = client.post(rota_revalidar, headers=auth)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["estado"] == "ACESSIVEL"
