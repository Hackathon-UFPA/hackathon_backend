from datetime import UTC, datetime, timedelta
from uuid import uuid4

from tests.test_atribuicoes_mentor import headers, s
from tests.test_painel_mentor import acompanhar, calendario

__all__ = ["s", "calendario"]


def test_calendario_ordena_marcos_e_reserva_ultima_posicao_para_final(client, s, calendario, sql):
    inicial = calendario.marco("Parcial inicial", 3)
    prazo = sql("SELECT data_limite FROM marcos_mentoria WHERE id=:m", m=inicial)[0]["data_limite"]
    url = f"/admin/hackathons/{s.h}/mentoria/marcos"
    auth = headers(s.cientifico)
    dados = {"titulo": "Novo marco", "descricao": "Instruções", "data_limite": prazo.isoformat()}

    final = client.post(url, json=dados | {"tipo": "FINAL"}, headers=auth)
    assert final.status_code == 409
    assert "após todos os marcos parciais" in final.json()["detail"]

    final = client.post(url, json=dados | {"tipo": "FINAL", "ordem": 2}, headers=auth)
    assert final.status_code == 201, final.text
    final_id = final.json()["id"]
    segundo_final = client.post(url, json=dados | {"tipo": "FINAL", "ordem": 3}, headers=auth)
    assert segundo_final.status_code == 409
    assert "já possui um marco" in segundo_final.json()["detail"]

    parcial_tardio = client.post(url, json=dados | {"ordem": 3}, headers=auth)
    assert parcial_tardio.status_code == 409
    assert "antes do marco final" in parcial_tardio.json()["detail"]
    segundo_parcial = client.post(url, json=dados | {"ordem": 1}, headers=auth)
    assert segundo_parcial.status_code == 201, segundo_parcial.text
    segundo_id = segundo_parcial.json()["id"]

    assert client.get(url + f"/{final_id}", headers=auth).json() == final.json()
    assert client.patch(url + f"/{final_id}", json={}, headers=auth).json() == final.json()
    assert client.get(url + f"/{uuid4()}", headers=auth).status_code == 404
    pagina = client.get(url, params={"limite": 2, "deslocamento": 1}, headers=auth)
    assert pagina.status_code == 200, pagina.text
    assert [marco["id"] for marco in pagina.json()] == [segundo_id, final_id]
    assert client.delete(url + f"/{segundo_id}", headers=auth).status_code == 204
    assert client.get(url + f"/{segundo_id}", headers=auth).status_code == 404


def test_calendario_da_edicao_exige_elegibilidade_ou_atribuicao(client, s, calendario, sql):
    marco = calendario.marco("Protótipo", 3)
    aprovado = s.membro(s.equipes[0])
    reprovado = s.membro(s.equipes[2])
    mentor = s.mentor()
    sem_atribuicao = s.mentor()
    acompanhar(client, s, mentor)
    url = f"/hackathons/{s.h}/mentoria/marcos"

    for usuario in (aprovado, mentor, s.organizador):
        resposta = client.get(url, headers=headers(usuario))
        assert resposta.status_code == 200, resposta.text
        assert [item["id"] for item in resposta.json()] == [str(marco)]

    for usuario in (reprovado, sem_atribuicao):
        assert client.get(url, headers=headers(usuario)).status_code == 403

    sql("UPDATE equipes SET situacao='EM_FORMACAO' WHERE id=:e", e=s.equipes[0])
    assert client.get(url, headers=headers(aprovado)).status_code == 403


def test_entrega_parcial_preserva_prazo_original_quando_marco_e_prorrogado(
    client, s, calendario, sql
):
    marco = calendario.marco("Protótipo", 3)
    lider = s.membro()
    colega = s.membro()
    outra_equipe = s.membro(s.equipes[1])
    sql("UPDATE membros_equipe SET funcao='LIDER' WHERE usuario_id=:u", u=lider["id"])
    prazo = sql("SELECT data_limite FROM marcos_mentoria WHERE id=:m", m=marco)[0]["data_limite"]
    url = f"/equipes/{s.equipes[0]}/mentoria/entregas"
    marco_url = f"/admin/hackathons/{s.h}/mentoria/marcos/{marco}"
    gestor = headers(s.cientifico)
    dados = {
        "marco_id": str(marco),
        "descricao": "Protótipo entregue",
        "referencias": ["https://exemplo.com/prototipo"],
    }

    assert client.post(url, json=dados, headers=headers(colega)).status_code == 403
    resposta = client.post(url, json=dados, headers=headers(lider))
    assert resposta.status_code == 201, resposta.text
    entrega = resposta.json()
    assert entrega["enviado_por"] == str(lider["id"])
    assert entrega["referencias"] == dados["referencias"]
    assert datetime.fromisoformat(entrega["data_limite_no_envio"]).astimezone(UTC) == prazo

    assert client.delete(marco_url, headers=gestor).status_code == 409
    assert client.patch(marco_url, json={"tipo": "FINAL"}, headers=gestor).status_code == 409
    antecipado = {"data_limite": (prazo - timedelta(days=1)).isoformat()}
    assert client.patch(marco_url, json=antecipado, headers=gestor).status_code == 409
    prorrogado = {"data_limite": (prazo + timedelta(days=1)).isoformat()}
    alterado = client.patch(marco_url, json=prorrogado, headers=gestor)
    assert alterado.status_code == 200, alterado.text
    assert datetime.fromisoformat(alterado.json()["data_limite"]) == prazo + timedelta(days=1)

    assert client.get(url, headers=headers(colega)).json() == [entrega]
    assert client.get(url + f"/{entrega['id']}", headers=headers(colega)).json() == entrega
    assert client.get(url + f"/{uuid4()}", headers=headers(colega)).status_code == 404
    assert client.get(url, headers=headers(outra_equipe)).status_code == 403
