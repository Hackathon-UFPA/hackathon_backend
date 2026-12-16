"""BE-S7-14: critérios de aceite que faltavam em requisitos já definidos.

RF07: a gestão de contas fica na trilha de auditoria. RF08: o cadastro no comitê manda o convite
por e-mail. RF21: a pessoa é avisada da conferência do comprovante.
"""

import json
import re
from uuid import uuid4

import pytest

from tests.conftest import SENHA_PADRAO
from tests.helpers_email import emails_de
from tests.test_auditoria import CAMPOS_SECRETOS, acoes, chaves, conferir, eventos
from tests.test_comprovantes import fila
from tests.test_convites import com_token

# fixtures reaproveitadas dos testes de cada módulo
__all__ = ["eventos", "fila"]

USUARIOS = "/admin/usuarios"
SENHA_NOVA = "minhasenha123"


@pytest.fixture
def organizador(usuario_no_banco):
    return usuario_no_banco(papel="ORGANIZADOR")


@pytest.fixture
def cadastrar(client, novo_email):
    """Cadastra uma conta pela rota administrativa, como `quem`."""

    def _cadastrar(quem, papel="COMITE_TECNICO", **extras):
        corpo = {"email": novo_email(), "papel": papel, "nome": "Nome Pessoal", **extras}
        return client.post(USUARIOS, json=corpo, headers=com_token(quem["id"]))

    return _cadastrar


def criada(resposta) -> dict:
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def entrar(client, email, senha):
    return client.post("/auth/login", json={"email": email, "senha": senha}).status_code


def token_do_convite(email: dict) -> str:
    return re.search(r"/redefinir-senha#token=([\w-]+)", email["corpo_texto"]).group(1)


# --- RF07: histórico da gestão de contas ---


def test_gestao_de_contas_fica_na_trilha_sem_dados_pessoais(
    client, organizador, cadastrar, eventos
):
    conta = criada(cadastrar(organizador, senha=SENHA_PADRAO))
    url, auth = f"{USUARIOS}/{conta['id']}", com_token(organizador["id"])
    mudancas = {"nome": "Outro Nome", "papel": "COMITE_CIENTIFICO"}
    # Repetir um pedido que não muda nada não gera evento
    for _ in range(2):
        assert client.patch(url, json=mudancas, headers=auth).status_code == 200
    for acao in ("desativar", "desativar", "reativar", "reativar"):
        assert client.post(f"{url}/{acao}", headers=auth).status_code == 200

    linhas = eventos(referencia_id=conta["id"])
    assert acoes(linhas) == [
        "USUARIO_CADASTRADO",
        "USUARIO_ALTERADO",
        "USUARIO_DESATIVADO",
        "USUARIO_REATIVADO",
    ]
    for evento in linhas:
        conferir(evento, evento["acao"], organizador, "USUARIO", conta["id"])
    cadastro, alteracao, desativacao, reativacao = linhas
    assert cadastro["depois"] == {"papel": "COMITE_TECNICO", "ativo": True}
    assert alteracao["antes"] == {"papel": "COMITE_TECNICO"}
    assert alteracao["depois"] == {
        "papel": "COMITE_CIENTIFICO",
        "campos_alterados": ["papel", "nome"],
    }
    assert (desativacao["antes"], desativacao["depois"]) == ({"ativo": True}, {"ativo": False})
    assert (reativacao["antes"], reativacao["depois"]) == ({"ativo": False}, {"ativo": True})
    gravado = json.dumps([dict(e) for e in linhas], default=str)
    for valor in ("Nome Pessoal", "Outro Nome", conta["email"], SENHA_PADRAO):
        assert valor not in gravado


def test_mudanca_so_de_dado_pessoal_diz_qual_campo_sem_o_valor(
    client, organizador, cadastrar, eventos
):
    conta = criada(cadastrar(organizador, senha=SENHA_PADRAO))
    resposta = client.patch(
        f"{USUARIOS}/{conta['id']}",
        json={"instituicao": "UFRA"},
        headers=com_token(organizador["id"]),
    )
    assert resposta.status_code == 200

    (evento,) = eventos(referencia_id=conta["id"], acao="USUARIO_ALTERADO")
    assert evento["antes"] is None
    assert evento["depois"] == {"campos_alterados": ["instituicao"]}
    assert not chaves(evento["depois"]) & CAMPOS_SECRETOS


def test_operacao_recusada_na_gestao_de_contas_nao_gera_evento(
    client, organizador, usuario_no_banco, cadastrar, eventos
):
    participante = usuario_no_banco()
    url, auth = f"{USUARIOS}/{participante['id']}", com_token(organizador["id"])
    recusas = [
        client.patch(url, json={"papel": "ORGANIZADOR"}, headers=auth),
        client.post(f"{USUARIOS}/{organizador['id']}/desativar", headers=auth),
        cadastrar(organizador, papel="DEV", senha=SENHA_PADRAO),
    ]
    assert all(r.status_code in (403, 404, 409) for r in recusas), [r.text for r in recusas]
    assert eventos(referencia_id=participante["id"]) == []
    assert eventos(referencia_id=organizador["id"]) == []


def test_organizador_consulta_o_historico_de_contas_da_propria_organizacao(
    client, sql, usuario_no_banco, cadastrar
):
    org = {}
    for nome in ("a", "b"):
        org[nome] = usuario_no_banco(papel="ORGANIZADOR")
        organizacao = sql(
            "INSERT INTO organizacoes (nome, tipo) VALUES (:n, 'OUTRO') RETURNING id",
            n=f"Org {uuid4().hex[:8]}",
        )[0]["id"]
        sql(
            "UPDATE usuarios SET organizacao_id = :o WHERE id = :u",
            o=organizacao,
            u=org[nome]["id"],
        )
    conta = criada(cadastrar(org["a"], senha=SENHA_PADRAO))

    def ver(quem):
        resposta = client.get(
            "/admin/auditoria",
            params={"fluxo": "USUARIO", "referencia_id": conta["id"]},
            headers=com_token(quem["id"]),
        )
        assert resposta.status_code == 200, resposta.text
        return [e["acao"] for e in resposta.json()["itens"]]

    assert ver(org["a"]) == ["USUARIO_CADASTRADO"]
    assert ver(org["b"]) == []


# --- RF08: convite por e-mail ao comitê ---


def test_comite_cientifico_convida_comite_tecnico_que_define_a_propria_senha(
    client, sql, usuario_no_banco, cadastrar
):
    conta = criada(cadastrar(usuario_no_banco(papel="COMITE_CIENTIFICO")))
    assert (conta["papel"], conta["ativo"]) == ("COMITE_TECNICO", True)
    assert entrar(client, conta["email"], SENHA_NOVA) == 401

    (email,) = emails_de(sql, conta["email"])
    assert email["tipo"] == "DEFINICAO_SENHA"
    assert "Comitê Técnico" in email["corpo_texto"]
    token = token_do_convite(email)
    corpo = {"token": token, "senha_nova": SENHA_NOVA}
    assert client.post("/auth/redefinir-senha", json=corpo).status_code == 204
    assert entrar(client, conta["email"], SENHA_NOVA) == 200
    # Uso único
    assert client.post("/auth/redefinir-senha", json=corpo).status_code == 400
    # O banco guarda só o resumo do token
    guardado = sql("SELECT token_hash FROM tokens_usuario WHERE usuario_id = :u", u=conta["id"])
    assert token not in json.dumps([dict(g) for g in guardado], default=str)


def test_senha_inicial_continua_aceita_e_o_convite_sai_do_mesmo_jeito(
    client, sql, organizador, cadastrar
):
    conta = criada(cadastrar(organizador, papel="COMITE_CIENTIFICO", senha=SENHA_PADRAO))
    assert entrar(client, conta["email"], SENHA_PADRAO) == 200
    (email,) = emails_de(sql, conta["email"], "DEFINICAO_SENHA")
    assert "Comitê Científico" in email["corpo_texto"]
    assert SENHA_PADRAO not in email["corpo_texto"] + email["corpo_html"]


def test_convite_vencido_e_recuperado_por_esqueci_minha_senha(client, sql, organizador, cadastrar):
    conta = criada(cadastrar(organizador))
    vencido = token_do_convite(emails_de(sql, conta["email"])[0])
    sql(
        "UPDATE tokens_usuario SET criado_em = criado_em - interval '2 days',"
        " expira_em = expira_em - interval '2 days' WHERE usuario_id = :u",
        u=conta["id"],
    )
    corpo = {"token": vencido, "senha_nova": SENHA_NOVA}
    assert client.post("/auth/redefinir-senha", json=corpo).status_code == 400

    pedido = client.post("/auth/recuperar-senha", json={"email": conta["email"]})
    assert pedido.status_code == 202
    (novo,) = emails_de(sql, conta["email"], "RECUPERACAO_SENHA")
    corpo = {"token": token_do_convite(novo), "senha_nova": SENHA_NOVA}
    assert client.post("/auth/redefinir-senha", json=corpo).status_code == 204
    assert entrar(client, conta["email"], SENHA_NOVA) == 200


def test_desativar_a_conta_invalida_o_convite(client, sql, organizador, cadastrar):
    conta = criada(cadastrar(organizador))
    token = token_do_convite(emails_de(sql, conta["email"])[0])
    auth = com_token(organizador["id"])
    assert client.post(f"{USUARIOS}/{conta['id']}/desativar", headers=auth).status_code == 200
    corpo = {"token": token, "senha_nova": SENHA_NOVA}
    assert client.post("/auth/redefinir-senha", json=corpo).status_code == 400


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "ORGANIZADOR"])
def test_demais_perfis_exigem_senha_e_nao_recebem_convite(
    client, sql, organizador, cadastrar, papel
):
    assert cadastrar(organizador, papel=papel).status_code == 422
    conta = criada(cadastrar(organizador, papel=papel, senha=SENHA_PADRAO))
    assert emails_de(sql, conta["email"]) == []


def test_cadastro_recusado_nao_gera_convite(sql, organizador, cadastrar, usuario_no_banco):
    existente = usuario_no_banco(papel="COMITE_TECNICO")
    assert cadastrar(organizador, email=existente["email"]).status_code == 409
    assert emails_de(sql, existente["email"]) == []


# --- RF21: aviso da conferência do comprovante ---


def avisos(sql, usuario: dict) -> list[dict]:
    return sql(
        "SELECT * FROM notificacoes WHERE usuario_id = :u AND referencia_tipo = 'COMPROVANTE'",
        u=usuario["id"],
    )


@pytest.mark.parametrize(
    ("acao", "corpo", "evento", "texto"),
    [
        ("aprovar", {}, "COMPROVANTE_APROVADO", "foi aprovado"),
        ("recusar", {"motivo_recusa": "Foto ilegível"}, "COMPROVANTE_RECUSADO", "foi recusado"),
    ],
)
def test_conferencia_avisa_a_pessoa_na_central_e_por_email(
    client, sql, fila, acao, corpo, evento, texto
):
    usuario, comprovante = fila.enviar()
    assert fila.decidir(client, comprovante, acao, **corpo).status_code == 200
    # Decidir de novo é recusado e não repete o aviso
    assert fila.decidir(client, comprovante, acao, **corpo).status_code == 409

    (aviso,) = avisos(sql, usuario)
    assert aviso["tipo"] == "INSCRICAO"
    assert aviso["dados"] == {
        "comprovante_id": comprovante,
        "hackathon_id": str(fila.hackathon_id),
        "evento": evento,
    }
    (email,) = emails_de(sql, usuario["email"], "COMPROVANTE_CONFERIDO")
    assert texto in email["corpo_texto"] and texto in email["corpo_html"]
    # O motivo só aparece na plataforma, para o dono do comprovante
    for conteudo in (aviso["mensagem"], json.dumps(aviso["dados"]), email["corpo_texto"]):
        assert "ilegível" not in conteudo
    (meu,) = client.get("/comprovantes/meus", headers=com_token(usuario["id"])).json()
    assert meu["motivo_recusa"] == corpo.get("motivo_recusa")


def test_aviso_aparece_na_central_depois_que_a_conta_e_ativada(client, sql, fila):
    usuario, comprovante = fila.enviar()
    assert fila.decidir(client, comprovante, "aprovar").status_code == 200
    resposta = client.get("/me/notificacoes", headers=com_token(usuario["id"]))
    assert resposta.status_code == 200, resposta.text
    assert "Comprovante aprovado" in resposta.text


def test_conferencia_sem_permissao_ou_inexistente_nao_avisa(client, sql, fila, usuario_no_banco):
    usuario, comprovante = fila.enviar()
    participante = usuario_no_banco()
    assert fila.decidir(client, comprovante, "aprovar", quem=participante).status_code == 403
    assert fila.decidir(client, str(uuid4()), "aprovar").status_code == 404
    assert avisos(sql, usuario) == []
    assert emails_de(sql, usuario["email"]) == []
