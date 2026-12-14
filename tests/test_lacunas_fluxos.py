import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import create_autospec
from uuid import uuid4

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.controllers import avaliacao_tecnica, designacao_avaliacao, designacao_projeto_final
from app.controllers.notificacao import inserir_ignorando_repetidas
from app.services import designacao_projeto_final as designacoes
from app.services import submissao
from tests.test_atribuicoes_mentor import headers, s
from tests.test_avaliacao_tecnica import tecnica
from tests.test_convites import com_token
from tests.test_painel_mentor import calendario
from tests.test_versionamento_proposta import versoes

__all__ = ["calendario", "s", "tecnica", "versoes"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("consultar", "esperado"),
    [
        (avaliacao_tecnica.projetos_com_avaliacao_tecnica, set()),
        (designacao_avaliacao.submissoes_com_avaliacao, set()),
        (designacao_avaliacao.listar_usuarios_por_id, {}),
        (designacao_projeto_final.impedidos_por_equipe, {}),
        (designacao_projeto_final.listar_usuarios_por_id, {}),
        (inserir_ignorando_repetidas, 0),
    ],
)
def test_consulta_com_lista_vazia_nao_executa_sql(consultar, esperado):
    db = create_autospec(AsyncSession, instance=True)
    assert asyncio.run(consultar(db, [])) == esperado
    db.exec.assert_not_called()


def test_distribuicao_substitui_inelegivel_so_antes_de_iniciar_avaliacao(client, tecnica, sql):
    iniciada = tecnica.projeto_id
    pendente = tecnica.projeto()
    autor, colega, substituto = tecnica.avaliadores
    tecnica.designar(pendente, autor)
    tecnica.designar(pendente, colega)
    rascunho = tecnica.salvar(client, tecnica.completo())
    assert rascunho.status_code == 200, rascunho.text
    designacoes_iniciadas = tecnica.designacoes(iniciada, vigentes=False)
    registros = tecnica.registros()
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=autor["id"])

    resposta = tecnica.distribuir(client)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["projetos_distribuidos"] == 1
    assert resposta.json()["designacoes_criadas"] == 1
    assert tecnica.avaliadores_do(pendente) == {colega["id"], substituto["id"]}
    removida = next(
        d for d in tecnica.designacoes(pendente, vigentes=False) if d["avaliador_id"] == autor["id"]
    )
    assert removida["removida_em"] is not None
    assert tecnica.designacoes(iniciada, vigentes=False) == designacoes_iniciadas
    assert tecnica.registros() == registros


def test_substituicao_rejeita_inelegivel_impedido_e_designacao_inexistente(
    client, tecnica, sql, usuario_no_banco
):
    autor, _, impedido = tecnica.avaliadores
    tecnica.tornar_integrante(tecnica.projeto_id, impedido)
    inelegivel = usuario_no_banco(senha=None)
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=autor["id"])
    antes = tecnica.designacoes(vigentes=False)

    resposta = tecnica.substituir(client, autor, inelegivel)
    assert resposta.status_code == 409, resposta.text
    resposta = tecnica.substituir(client, autor, impedido)
    assert resposta.status_code == 409, resposta.text
    base = f"/admin/projetos-finais/{tecnica.projeto_id}/designacoes/{uuid4()}"
    resposta = client.post(
        f"{base}/substituir",
        json={"substituto_id": str(impedido["id"]), "motivo": "Perda de elegibilidade"},
        headers=com_token(tecnica.organizador["id"]),
    )
    assert resposta.status_code == 404, resposta.text
    assert tecnica.designacoes(vigentes=False) == antes


def test_falha_ao_confirmar_troca_preserva_designacoes_e_visibilidade(
    client, tecnica, sql, monkeypatch
):
    autor, _, substituto = tecnica.avaliadores
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=autor["id"])
    sql(
        "UPDATE hackathon SET nota_final_visivel_equipes = true, peso_comite_cientifico = 40,"
        " peso_comite_tecnico = 60 WHERE id = :h",
        h=tecnica.hackathon_id,
    )
    antes = tecnica.designacoes(vigentes=False)
    original = designacoes._agrupar

    async def falhar(db, hackathon_id, projetos):
        agrupados = await original(db, hackathon_id, projetos)
        assert substituto["id"] in {a.id for a in agrupados[0].avaliadores}
        raise RuntimeError("falha após persistir a substituição")

    with monkeypatch.context() as contexto:
        contexto.setattr(designacoes, "_agrupar", falhar)
        with pytest.raises(RuntimeError, match="falha após persistir a substituição"):
            tecnica.substituir(client, autor, substituto)

    assert tecnica.designacoes(vigentes=False) == antes
    assert (
        sql(
            "SELECT nota_final_visivel_equipes FROM hackathon WHERE id = :h", h=tecnica.hackathon_id
        )[0]["nota_final_visivel_equipes"]
        is True
    )
    resposta = tecnica.substituir(client, autor, substituto)
    assert resposta.status_code == 200, resposta.text


def test_mentoria_recusa_prazo_alem_da_edicao_e_permite_prorrogar_marco_final(
    client, s, calendario, sql
):
    marco = calendario.marco("Entrega final", 2, tipo="FINAL")
    agora = datetime.now(UTC)
    fim = agora + timedelta(days=5)
    sql("UPDATE hackathon SET data_fim = :f WHERE id = :h", f=fim.replace(tzinfo=None), h=s.h)
    url = f"/admin/hackathons/{s.h}/mentoria/marcos/{marco}"
    gestor = headers(s.cientifico)
    antes = client.get(url, headers=gestor).json()

    fora = client.patch(
        url, json={"data_limite": (fim + timedelta(days=1)).isoformat()}, headers=gestor
    )
    assert fora.status_code == 409, fora.text
    assert "posterior ao fim da edição" in fora.json()["detail"]
    assert client.get(url, headers=gestor).json() == antes

    prorrogado = agora + timedelta(days=4)
    dentro = client.patch(url, json={"data_limite": prorrogado.isoformat()}, headers=gestor)
    assert dentro.status_code == 200, dentro.text
    assert datetime.fromisoformat(dentro.json()["data_limite"]) == prorrogado


@pytest.mark.parametrize(
    ("caso", "mensagem"),
    [
        ("sem-treinamento", "treinamento concluído"),
        ("antes-do-inicio", "mentoria ainda não começou"),
        ("marco-final", "apenas marcos parciais"),
        ("equipe-inelegivel", "equipe precisa estar homologada"),
    ],
)
def test_entrega_parcial_recusa_cenario_invalido_sem_gravar(
    client, s, calendario, sql, caso, mensagem
):
    equipe = s.equipes[2] if caso == "equipe-inelegivel" else s.equipes[0]
    lider = s.membro(equipe)
    sql("UPDATE membros_equipe SET funcao = 'LIDER' WHERE usuario_id = :u", u=lider["id"])
    marco = calendario.marco("Entrega", 3, tipo="FINAL" if caso == "marco-final" else "PARCIAL")
    if caso == "sem-treinamento":
        sql(
            "UPDATE hackathon SET treinamento_concluido_em = NULL,"
            " treinamento_concluido_por = NULL WHERE id = :h",
            h=s.h,
        )
    if caso == "antes-do-inicio":
        sql(
            "UPDATE hackathon SET data_inicio = (now() AT TIME ZONE 'utc') + interval '1 day'"
            " WHERE id = :h",
            h=s.h,
        )

    resposta = client.post(
        f"/equipes/{equipe}/mentoria/entregas",
        json={"marco_id": str(marco), "descricao": "Protótipo", "referencias": []},
        headers=headers(lider),
    )
    assert resposta.status_code == 409, resposta.text
    assert mensagem in resposta.json()["detail"]
    assert sql("SELECT id FROM entregas_mentoria WHERE marco_id = :m", m=marco) == []


def test_participante_sem_equipe_nao_consulta_calendario(client, s, calendario, usuario_no_banco):
    calendario.marco("Protótipo", 3)
    participante = usuario_no_banco(senha=None)
    resposta = client.get(f"/hackathons/{s.h}/mentoria/marcos", headers=headers(participante))
    assert resposta.status_code == 403, resposta.text


def test_colisao_do_numero_de_reenvio_preserva_conteudo_protocolo_e_historico(
    client, versoes, monkeypatch
):
    original = versoes.enviada(client)
    consulta = versoes.consultar(client).json()
    protocolos = versoes.protocolos()
    historico = versoes.versoes(client).json()

    async def numero_ja_usado(db, submissao_id):
        assert str(submissao_id) == original["id"]
        return 1

    with monkeypatch.context() as contexto:
        contexto.setattr(submissao, "proximo_numero", numero_ja_usado)
        resposta = versoes.reenviar(client)
        assert resposta.status_code == 409, resposta.text
        assert "Proposta já enviada" in resposta.json()["detail"]

    assert versoes.consultar(client).json() == consulta
    assert versoes.versoes(client).json() == historico
    assert versoes.protocolos() == protocolos
    novo_envio = versoes.reenviar(client)
    assert novo_envio.status_code == 200, novo_envio.text
    assert novo_envio.json()["versao"] == 2
