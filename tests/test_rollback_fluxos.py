import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import DesignacaoAvaliacao, DesignacaoProjetoFinal
from app.services import comprovante_vinculo
from app.services import rubrica as servico_rubrica
from tests.test_avaliacao_designacoes import avaliacao
from tests.test_comprovantes import LINK, fila
from tests.test_convites import com_token
from tests.test_designacao_projetos_finais import tecnico
from tests.test_rubrica import criterios_completos, rubrica

__all__ = ["avaliacao", "fila", "rubrica", "tecnico"]


@pytest.mark.parametrize(
    ("fixture", "modelo"), [("avaliacao", DesignacaoAvaliacao), ("tecnico", DesignacaoProjetoFinal)]
)
def test_distribuicao_reverte_as_designacoes_apos_falha_no_commit(
    request, client, monkeypatch, fixture, modelo
):
    cenario = request.getfixturevalue(fixture)
    primeira, _ = cenario.pronto(2, 3, 2)
    cenario.designar(primeira, cenario.avaliadores[0])
    antes = cenario.designacoes()
    commit = AsyncSession.commit

    async def falhar(db):
        novas = [registro for registro in db.new if isinstance(registro, modelo)]
        if not novas:
            return await commit(db)
        assert len(novas) == 3
        await db.flush()
        raise IntegrityError("registrar designações", {}, ValueError("unique constraint simulada"))

    with monkeypatch.context() as contexto:
        contexto.setattr(AsyncSession, "commit", falhar)
        resposta = cenario.distribuir(client)
        assert resposta.status_code == 400, resposta.text

    assert cenario.designacoes() == antes
    resposta = cenario.distribuir(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["designacoes_criadas"] == 3
    assert len(cenario.designacoes()) == 4


def test_falha_ao_publicar_rubrica_preserva_rascunho_e_criterios(client, rubrica, monkeypatch):
    rubrica.inscricoes_inicio(1)
    assert rubrica.salvar(client, criterios_completos()).status_code == 200
    antes = rubrica.rascunho(client).json()
    salvar = servico_rubrica.salvar_rubrica

    async def falhar(db, registro):
        assert registro.publicada_em is not None
        await salvar(db, registro)
        raise RuntimeError("falha após gravar a publicação")

    with monkeypatch.context() as contexto:
        contexto.setattr(servico_rubrica, "salvar_rubrica", falhar)
        with pytest.raises(RuntimeError, match="falha após gravar a publicação"):
            rubrica.publicar(client)

    assert client.get(rubrica.url).status_code == 404
    assert rubrica.rascunho(client).json() == antes
    resposta = rubrica.publicar(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["criterios"] == antes["criterios"]


def test_falha_na_aprovacao_reverte_comprovante_e_ativacao_da_conta(client, fila, monkeypatch):
    usuario, comprovante = fila.enviar()
    antes = fila.linha(comprovante)

    async def falhar(db, hackathon_id, usuario_id):
        assert (hackathon_id, usuario_id) == (fila.hackathon_id, usuario["id"])
        raise RuntimeError("falha após ativar a conta")

    with monkeypatch.context() as contexto:
        contexto.setattr(comprovante_vinculo, "reavaliar_equipe_do_usuario", falhar)
        with pytest.raises(RuntimeError, match="falha após ativar a conta"):
            fila.decidir(client, comprovante, "aprovar")

    assert fila.linha(comprovante) == antes
    assert fila.conta(usuario) == "PENDENTE"
    resposta = fila.decidir(client, comprovante, "aprovar")
    assert resposta.status_code == 200, resposta.text
    assert fila.conta(usuario) == "ATIVA"


def test_colisao_no_reenvio_de_comprovante_preserva_o_historico(client, fila, monkeypatch):
    usuario, anterior = fila.enviar("RECUSADO")
    ativo = fila.comprovante(usuario)
    antes = fila.linha(anterior), fila.linha(ativo)
    # Simula outra transação gravando o novo comprovante entre a consulta e o INSERT.
    with monkeypatch.context() as contexto:

        async def ler_antes_do_envio_concorrente(*args):
            return None

        contexto.setattr(
            comprovante_vinculo, "get_ultimo_comprovante", ler_antes_do_envio_concorrente
        )
        resposta = client.post(
            "/comprovantes",
            headers=com_token(usuario["id"]),
            json={"hackathon_id": str(fila.hackathon_id), "arquivo_url": LINK},
        )

    assert resposta.status_code == 409, resposta.text
    assert (fila.linha(anterior), fila.linha(ativo)) == antes
    historico = client.get("/comprovantes/meus", headers=com_token(usuario["id"]))
    assert historico.status_code == 200, historico.text
    assert {item["id"] for item in historico.json()} == {anterior, ativo}
