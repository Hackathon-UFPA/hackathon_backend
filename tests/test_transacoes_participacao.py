from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import ComprovanteVinculo
from app.services import autodeclaracao, comprovante_vinculo, submissao
from app.services import inscricao as servico_inscricao
from tests.helpers_email import emails_de
from tests.test_autodeclaracao import ESTUDANTE, PROFISSIONAL, decl
from tests.test_comprovantes import LINK, fila
from tests.test_convites import com_token
from tests.test_inscricao import inscricao
from tests.test_versionamento_proposta import versoes

__all__ = ["decl", "fila", "inscricao", "versoes"]


@pytest.mark.parametrize("operacao", ["consultar", "concluir"])
def test_inscricao_de_equipe_cuja_edicao_sumiu_retorna_404(
    client, inscricao, monkeypatch, operacao
):
    obter_edicao = AsyncMock(return_value=None)
    monkeypatch.setattr(servico_inscricao, "get_hackathon_by_id", obter_edicao)
    antes = inscricao.equipe()
    resposta = inscricao.painel(client) if operacao == "consultar" else inscricao.concluir(client)
    assert resposta.status_code == 404, resposta.text
    assert "Hackathon não encontrado" in resposta.json()["detail"]
    obter_edicao.assert_awaited_once()
    assert inscricao.equipe() == antes


def test_falha_ao_concluir_inscricao_reverte_equipe_e_protocolo(client, inscricao, monkeypatch):
    inscricao.montar(client, vinculos=True)
    equipe = inscricao.equipe()
    notificar = servico_inscricao.notificar_inscricao_concluida

    async def falhar(db, equipe, protocolo):
        await notificar(db, equipe, protocolo)
        await db.flush()
        raise IntegrityError("confirmar inscrição", {}, ValueError("check constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(servico_inscricao, "notificar_inscricao_concluida", falhar)
        resposta = inscricao.concluir(client)
        assert resposta.status_code == 422, resposta.text

    assert inscricao.equipe() == equipe
    assert inscricao.protocolos() == []
    resposta = inscricao.concluir(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["situacao"] == "HOMOLOGADA"


def test_falha_apos_registrar_autodeclaracao_preserva_historico(client, decl, monkeypatch):
    titular = decl.lider
    resposta = decl.declarar(client, titular, **ESTUDANTE)
    assert resposta.status_code == 200, resposta.text
    antes = decl.declaracoes(titular)

    async def falhar(db, hackathon_id, usuario_id):
        assert (hackathon_id, usuario_id) == (decl.hackathon_id, titular["id"])
        raise RuntimeError("falha ao reavaliar a equipe")

    with monkeypatch.context() as contexto:
        contexto.setattr(autodeclaracao, "reavaliar_equipe_do_usuario", falhar)
        with pytest.raises(RuntimeError, match="falha ao reavaliar a equipe"):
            decl.declarar(client, titular, **PROFISSIONAL)

    assert decl.declaracoes(titular) == antes
    assert decl.declarar(client, titular, **PROFISSIONAL).status_code == 200
    assert [item["tipo"] for item in decl.declaracoes(titular)] == ["ESTUDANTE", "PROFISSIONAL"]


def test_falha_ao_recusar_comprovante_preserva_documento_e_conta(client, sql, fila, monkeypatch):
    usuario, comprovante = fila.enviar()
    antes = fila.linha(comprovante)
    commit = AsyncSession.commit

    async def falhar(db):
        # A recusa e os avisos já foram enviados ao banco, mas ainda não confirmados
        if any(isinstance(item, ComprovanteVinculo) and str(item.id) == comprovante for item in db):
            raise IntegrityError("recusar comprovante", {}, ValueError("check constraint simulada"))
        return await commit(db)

    with monkeypatch.context() as contexto:
        contexto.setattr(AsyncSession, "commit", falhar)
        resposta = fila.decidir(client, comprovante, "recusar", motivo_recusa="Documento ilegível")
        assert resposta.status_code == 422, resposta.text

    assert fila.linha(comprovante) == antes
    assert fila.conta(usuario) == "PENDENTE"
    # RF21: recusa desfeita não deixa aviso para trás
    assert emails_de(sql, usuario["email"]) == []
    assert sql("SELECT 1 FROM notificacoes WHERE usuario_id = :u", u=usuario["id"]) == []
    assert (
        fila.decidir(client, comprovante, "recusar", motivo_recusa="Documento ilegível").status_code
        == 200
    )
    assert len(emails_de(sql, usuario["email"])) == 1


def test_reenvio_de_comprovante_trata_falha_de_integridade_sem_gravar(client, fila, monkeypatch):
    usuario, anterior = fila.enviar("RECUSADO")
    criar = comprovante_vinculo.criar_comprovante

    async def falhar(db, comprovante):
        await criar(db, comprovante)
        raise IntegrityError("reenviar comprovante", {}, ValueError("check constraint simulada"))

    headers = com_token(usuario["id"])
    corpo = {"hackathon_id": str(fila.hackathon_id), "arquivo_url": LINK}
    with monkeypatch.context() as contexto:
        contexto.setattr(comprovante_vinculo, "criar_comprovante", falhar)
        resposta = client.post("/comprovantes", headers=headers, json=corpo)
        assert resposta.status_code == 422, resposta.text

    historico = client.get("/comprovantes/meus", headers=headers)
    assert historico.status_code == 200, historico.text
    assert [item["id"] for item in historico.json()] == [anterior]
    assert client.post("/comprovantes", headers=headers, json=corpo).status_code == 201


def test_falha_no_rascunho_da_proposta_reverte_a_criacao(client, versoes, monkeypatch):
    criar = submissao.criar_submissao

    async def falhar(db, proposta):
        await criar(db, proposta)
        raise IntegrityError("criar rascunho", {}, ValueError("check constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(submissao, "criar_submissao", falhar)
        resposta = versoes.requisitar(client, dados={"titulo": "Proposta"})
        assert resposta.status_code == 422, resposta.text

    assert versoes.linhas() == []
    assert versoes.requisitar(client, dados={"titulo": "Proposta"}).status_code == 201


def test_envio_de_proposta_com_edicao_inexistente_retorna_404(client, versoes, monkeypatch):
    versoes.preparar(client)
    antes = versoes.linhas()
    obter_edicao = AsyncMock(return_value=None)
    monkeypatch.setattr(submissao, "get_hackathon_compartilhado", obter_edicao)

    resposta = versoes.enviar(client)
    assert resposta.status_code == 404, resposta.text
    obter_edicao.assert_awaited_once()
    assert versoes.linhas() == antes
    assert versoes.protocolos() == []


@pytest.mark.parametrize("reenvio", [False, True])
def test_falha_apos_gravar_versao_e_protocolo_da_proposta(client, versoes, monkeypatch, reenvio):
    if reenvio:
        versoes.enviada(client)
    else:
        versoes.preparar(client)
    antes = versoes.linhas(), versoes.protocolos(), versoes.emails_de_protocolo()
    operacao = versoes.reenviar if reenvio else versoes.enviar
    notificar = submissao.notificar_protocolo_proposta

    async def falhar(db, equipe, proposta, protocolo):
        await notificar(db, equipe, proposta, protocolo)
        await db.flush()
        if reenvio:
            raise RuntimeError("falha após gravar a nova versão")
        raise IntegrityError("enviar proposta", {}, ValueError("check constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(submissao, "notificar_protocolo_proposta", falhar)
        if reenvio:
            with pytest.raises(RuntimeError, match="falha após gravar a nova versão"):
                operacao(client)
        else:
            resposta = operacao(client)
            assert resposta.status_code == 422, resposta.text

    assert (versoes.linhas(), versoes.protocolos()) == antes[:2]
    # O worker pode mudar o estado de entrega de um e-mail já existente.
    assert {linha["id"] for linha in versoes.emails_de_protocolo()} == {
        linha["id"] for linha in antes[2]
    }
    resposta = operacao(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["versao"] == (2 if reenvio else 1)


def test_proposta_enviada_legada_sem_protocolo_retorna_404(client, versoes):
    versoes.preparar(client)
    versoes.sql(
        "UPDATE submissoes SET status = 'ENVIADA', enviado_em = now() WHERE equipe_id = :e",
        e=versoes.equipe_id,
    )

    resposta = versoes.consultar(client)
    assert resposta.status_code == 404, resposta.text
    assert versoes.protocolos() == []
