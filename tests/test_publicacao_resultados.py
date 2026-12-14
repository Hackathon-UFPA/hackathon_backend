"""BE-S7-03 (RF56, RF10, RF14, RN21, RN22): publicação pública dos vencedores e do resultado
final, com prévia do Organizador, retrato imutável e bloqueio antes da publicação.

Usa o cenário da premiação: a primeira proposta fica na trilha Ideias Inovadoras e a segunda
na trilha Produtos e Startups, ambas finalistas em 1º lugar, com apresentação presencial.
"""

from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from tests.test_convites import com_token
from tests.test_nota_final import IDEIAS, PRODUTOS, tecnicas
from tests.test_painel_mentor import organizacao
from tests.test_premiacao import CenarioPremiacao, _simultaneas

__all__ = ["organizacao", "tecnicas"]  # fixtures reaproveitadas

# Nada disso pode aparecer na resposta pública nem no retrato gravado.
CHAVES_PROIBIDAS = {
    "nota",
    "nota_final",
    "notas",
    "composicao",
    "pareceres",
    "parecer",
    "email",
    "cpf",
    "integrantes",
    "membros",
    "equipe_id",
    "finalista_id",
    "atribuido_por",
    "decidido_por",
    "local_ou_link",
}


class CenarioPublicacao(CenarioPremiacao):
    def __init__(self, sql, usuario_no_banco):
        super().__init__(sql, usuario_no_banco)
        self.divulgar_posicoes = False

    def homologar_final(self, client, corpo=None, quem=None):
        corpo = corpo if corpo is not None else {"divulgar_posicoes": self.divulgar_posicoes}
        return super().homologar_final(client, corpo, quem)

    @property
    def rota_publicacao(self):
        return f"{self.raiz}/publicacao-resultados"

    def ver_publicacao(self, client, quem=None):
        return client.get(self.rota_publicacao, headers=self._h(quem))

    def publicar(self, client, quem=None):
        return client.post(f"{self.rota_publicacao}/publicar", headers=self._h(quem))

    def publico(self, client, hackathon_id=None):
        return client.get(f"/publico/hackathons/{hackathon_id or self.hackathon_id}/resultados")

    def premiar_e_aprovar(self, client, *, extra_sem_vencedor=False):
        """Um prêmio por trilha, cada um para o 1º lugar, e a premiação aprovada."""
        primeira, segunda, _ = self.propostas
        ouro = self.criar_premio(
            client, IDEIAS.codigo, "Primeiro lugar", descricao="Troféu", valor="1500.00"
        ).json()["premio_id"]
        startup = self.criar_premio(client, PRODUTOS.codigo, "Melhor startup").json()["premio_id"]
        if extra_sem_vencedor:
            assert self.criar_premio(client, IDEIAS.codigo, "Menção honrosa").status_code == 201
        assert self.atribuir_premio(client, ouro, self.finalista_de(primeira)).status_code == 201
        assert self.atribuir_premio(client, startup, self.finalista_de(segunda)).status_code == 201
        assert self.aprovar_premiacao(client).status_code == 200

    def publicacoes(self):
        return self.linhas("publicacoes_resultado")

    def limpar(self):
        self.sql("DELETE FROM publicacoes_resultado WHERE hackathon_id = :h", h=self.hackathon_id)
        super().limpar()


@pytest.fixture
def publicacao(sql, usuario_no_banco):
    cenario = CenarioPublicacao(sql, usuario_no_banco)
    try:
        yield cenario
    finally:
        cenario.limpar()


@pytest.fixture
def pronta(client, publicacao, tecnicas):
    """Resultado final homologado, finalistas selecionados e premiação aprovada."""
    publicacao.preparar_finalistas(client, tecnicas)
    publicacao.premiar_e_aprovar(client)
    return publicacao


def _codigos(resposta):
    return [p["codigo"] for p in resposta.json()["pendencias"]]


def _chaves(valor):
    if isinstance(valor, dict):
        return set(valor) | {c for v in valor.values() for c in _chaves(v)}
    if isinstance(valor, list):
        return {c for v in valor for c in _chaves(v)}
    return set()


def _trilha(corpo, codigo):
    return next(t for t in corpo["trilhas"] if t["codigo"] == codigo)


# --- antes da publicação -----------------------------------------------------------------------


def test_sem_decisoes_lista_todas_as_pendencias_e_nada_e_publico(client, publicacao):
    resposta = publicacao.ver_publicacao(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["publicado"] is False
    assert corpo["pode_publicar"] is False
    assert corpo["conteudo"] is None
    assert _codigos(resposta) == [
        "RESULTADO_FINAL_NAO_HOMOLOGADO",
        "FINALISTAS_NAO_SELECIONADOS",
        "PREMIACAO_NAO_APROVADA",
    ]

    publico = publicacao.publico(client)
    assert publico.status_code == 200, publico.text
    assert publico.json()["publicado"] is False
    assert publico.json()["trilhas"] == []
    assert isinstance(publico.json()["cronograma"], list)


def test_publicar_com_pendencias_responde_409_sem_gravar(client, publicacao):
    resposta = publicacao.publicar(client)
    assert resposta.status_code == 409
    assert "Homologue o resultado final" in resposta.json()["detail"]
    assert publicacao.publicacoes() == []


def test_premiacao_em_elaboracao_bloqueia_a_publicacao(client, publicacao, tecnicas):
    publicacao.preparar_finalistas(client, tecnicas)
    assert _codigos(publicacao.ver_publicacao(client)) == ["PREMIACAO_NAO_APROVADA"]
    assert publicacao.publicar(client).status_code == 409
    assert publicacao.publicacoes() == []


def test_premiacao_aprovada_nao_e_publicada_sem_o_ato_do_organizador(client, pronta):
    """Pré-publicação bloqueada: aprovar a premiação não expõe nada ao público."""
    corpo = pronta.publico(client).json()
    assert corpo["publicado"] is False
    assert corpo["trilhas"] == []

    admin = pronta.ver_publicacao(client).json()
    assert admin["publicado"] is False
    assert admin["pode_publicar"] is True
    assert admin["pendencias"] == []
    assert (admin["total_vencedores"], admin["total_finalistas"]) == (2, 2)
    assert admin["conteudo"] is not None  # prévia só para o Organizador


# --- publicação --------------------------------------------------------------------------------


def test_publica_vencedores_finalistas_e_agenda(client, pronta):
    primeira, segunda, _ = pronta.propostas
    previa = pronta.ver_publicacao(client).json()["conteudo"]

    resposta = pronta.publicar(client)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["publicado"] is True
    assert corpo["publicado_por"] == str(pronta.organizador["id"])
    assert corpo["publicado_em"] is not None
    assert corpo["conteudo"] == previa  # o publicado é exatamente a prévia

    publico = pronta.publico(client).json()
    assert publico["publicado"] is True
    assert publico["publicado_em"] == corpo["publicado_em"]
    assert publico["posicoes_divulgadas"] is False
    assert publico["trilhas"] == corpo["conteudo"]["trilhas"]
    assert [t["codigo"] for t in publico["trilhas"]] == [IDEIAS.codigo, PRODUTOS.codigo]

    ideias = _trilha(publico, IDEIAS.codigo)
    assert ideias["titulo"] == IDEIAS.titulo
    (vencedor,) = ideias["vencedores"]
    assert vencedor["submissao_id"] == str(primeira)
    assert vencedor["premio"] == {
        "nome": "Primeiro lugar",
        "descricao": "Troféu",
        "valor": "1500.00",
    }
    assert vencedor["posicao"] is None
    assert vencedor["equipe"] and vencedor["titulo"]
    (finalista,) = ideias["finalistas"]
    assert finalista["submissao_id"] == str(primeira)
    assert finalista["formato"] == "PRESENCIAL"
    assert finalista["local"] == "Auditório A"
    assert finalista["apresentacao_em"].endswith("Z") or finalista["apresentacao_em"].endswith(
        "+00:00"
    )

    produtos = _trilha(publico, PRODUTOS.codigo)
    assert [v["submissao_id"] for v in produtos["vencedores"]] == [str(segunda)]
    assert produtos["vencedores"][0]["premio"]["valor"] is None


def test_publico_e_retrato_nao_trazem_dados_privados(client, pronta):
    assert pronta.publicar(client).status_code == 200
    publico = pronta.publico(client).json()
    assert not _chaves(publico["trilhas"]) & CHAVES_PROIBIDAS
    (linha,) = pronta.publicacoes()
    assert not _chaves(linha["conteudo"]) & CHAVES_PROIBIDAS

    texto = str(publico)
    for usuario in (pronta.organizador, *[{"id": pronta.lider_da(p)} for p in pronta.propostas]):
        assert str(usuario["id"]) not in texto


def test_premio_sem_vencedor_nao_e_publicado(client, publicacao, tecnicas):
    publicacao.preparar_finalistas(client, tecnicas)
    publicacao.premiar_e_aprovar(client, extra_sem_vencedor=True)
    assert publicacao.publicar(client).status_code == 200
    nomes = [
        v["premio"]["nome"]
        for t in publicacao.publico(client).json()["trilhas"]
        for v in t["vencedores"]
    ]
    assert nomes == ["Primeiro lugar", "Melhor startup"]


def test_posicao_so_aparece_com_autorizacao_da_homologacao(client, publicacao, tecnicas):
    publicacao.divulgar_posicoes = True
    publicacao.preparar_finalistas(client, tecnicas)
    publicacao.premiar_e_aprovar(client)
    assert publicacao.publicar(client).status_code == 200
    corpo = publicacao.publico(client).json()
    assert corpo["posicoes_divulgadas"] is True
    for trilha in corpo["trilhas"]:
        assert [f["posicao"] for f in trilha["finalistas"]] == [1]
        assert [v["posicao"] for v in trilha["vencedores"]] == [1]


def test_sem_autorizacao_finalistas_ficam_em_ordem_alfabetica(client, publicacao, tecnicas, sql):
    """Os dois projetos na mesma trilha: a ordem não pode revelar quem ficou à frente."""
    publicacao.preparar_finalistas(client, tecnicas, mesma_trilha=True)
    primeira, segunda, _ = publicacao.propostas
    premio = publicacao.criar_premio(client).json()["premio_id"]
    publicacao.atribuir_premio(client, premio, publicacao.finalista_de(primeira))
    assert publicacao.aprovar_premiacao(client).status_code == 200
    assert publicacao.publicar(client).status_code == 200

    (trilha,) = publicacao.publico(client).json()["trilhas"]
    equipes = [f["equipe"] for f in trilha["finalistas"]]
    assert len(equipes) == 2
    assert equipes == sorted(equipes, key=str.casefold)
    assert all(f["posicao"] is None for f in trilha["finalistas"])


def test_link_de_apresentacao_online_nao_e_divulgado(client, publicacao, tecnicas, sql):
    publicacao.preparar_finalistas(client, tecnicas)
    sql(
        "UPDATE finalistas SET formato = 'ONLINE', local_ou_link = 'https://sala.exemplo.com/x'"
        " WHERE selecao_id IN (SELECT id FROM selecoes_finalistas WHERE hackathon_id = :h)",
        h=publicacao.hackathon_id,
    )
    publicacao.premiar_e_aprovar(client)
    assert publicacao.publicar(client).status_code == 200
    corpo = publicacao.publico(client).json()
    finalistas = [f for t in corpo["trilhas"] for f in t["finalistas"]]
    assert {f["formato"] for f in finalistas} == {"ONLINE"}
    assert all(f["local"] is None for f in finalistas)
    assert "sala.exemplo.com" not in str(corpo)


# --- retrato imutável e idempotência -----------------------------------------------------------


def test_repetir_a_publicacao_devolve_a_existente(client, pronta):
    primeira = pronta.publicar(client).json()
    segunda = pronta.publicar(client)
    assert segunda.status_code == 200
    assert segunda.json() == primeira
    assert len(pronta.publicacoes()) == 1


def test_retrato_e_imutavel_no_banco(client, pronta, sql):
    assert pronta.publicar(client).status_code == 200
    with pytest.raises(DBAPIError):
        sql(
            "UPDATE publicacoes_resultado SET conteudo = '{\"trilhas\": []}'"
            " WHERE hackathon_id = :h",
            h=pronta.hackathon_id,
        )
    assert len(pronta.publico(client).json()["trilhas"]) == 2


def test_publico_le_o_retrato_e_nao_os_dados_atuais(client, pronta, sql):
    primeira = pronta.propostas[0]
    assert pronta.publicar(client).status_code == 200
    antes = pronta.publico(client).json()["trilhas"]
    sql("UPDATE equipes SET nome = 'Nome novo' WHERE id = :e", e=pronta.equipe_da(primeira))
    sql(
        "UPDATE finalistas SET local_ou_link = 'Outro auditório'"
        " WHERE selecao_id IN (SELECT id FROM selecoes_finalistas WHERE hackathon_id = :h)",
        h=pronta.hackathon_id,
    )
    assert pronta.publico(client).json()["trilhas"] == antes


def test_publicacao_exige_conteudo_valido_no_banco(client, pronta, sql):
    assert pronta.publicar(client).status_code == 200
    (linha,) = pronta.publicacoes()
    sql("DELETE FROM publicacoes_resultado WHERE hackathon_id = :h", h=pronta.hackathon_id)
    with pytest.raises(DBAPIError):
        sql(
            "INSERT INTO publicacoes_resultado (hackathon_id, homologacao_id, selecao_id,"
            " decisao_premiacao_id, publicado_por, posicoes_divulgadas, total_vencedores,"
            " total_finalistas, conteudo) VALUES (:h, :ho, :s, :d, :u, false, 1, 1, '{}')",
            h=pronta.hackathon_id,
            ho=linha["homologacao_id"],
            s=linha["selecao_id"],
            d=linha["decisao_premiacao_id"],
            u=pronta.organizador["id"],
        )


def test_publicacao_aponta_para_decisoes_da_mesma_edicao(client, pronta, sql):
    assert pronta.publicar(client).status_code == 200
    (linha,) = pronta.publicacoes()
    outra = sql(
        "INSERT INTO hackathon (nome, status, data_inicio) VALUES ('Outra', 'ATIVO', '2097-01-01')"
        " RETURNING id"
    )[0]["id"]
    try:
        with pytest.raises(DBAPIError):
            sql(
                "INSERT INTO publicacoes_resultado (hackathon_id, homologacao_id, selecao_id,"
                " decisao_premiacao_id, publicado_por, posicoes_divulgadas, total_vencedores,"
                " total_finalistas, conteudo)"
                " VALUES (:h, :ho, :s, :d, :u, false, 1, 1, '{\"trilhas\": []}')",
                h=outra,
                ho=linha["homologacao_id"],
                s=linha["selecao_id"],
                d=linha["decisao_premiacao_id"],
                u=pronta.organizador["id"],
            )
    finally:
        sql("DELETE FROM hackathon WHERE id = :h", h=outra)


def test_publicacoes_simultaneas_geram_um_retrato(client, pronta):
    codigos = _simultaneas([lambda: pronta.publicar(client) for _ in range(2)])
    assert codigos == [200, 200]  # a segunda devolve a publicação existente
    assert len(pronta.publicacoes()) == 1


# --- estado da edição --------------------------------------------------------------------------


def test_edicao_em_rascunho_nao_publica_nem_aparece(client, pronta):
    pronta.definir_status("RASCUNHO")
    assert pronta.publico(client).status_code == 404
    assert _codigos(pronta.ver_publicacao(client)) == ["EDICAO_EM_RASCUNHO"]
    assert pronta.publicar(client).status_code == 409
    assert pronta.publicacoes() == []


def test_edicao_cancelada_nao_publica(client, pronta):
    pronta.definir_status("CANCELADO")
    assert _codigos(pronta.ver_publicacao(client)) == ["HACKATHON_CANCELADO"]
    assert pronta.publicar(client).status_code == 409
    assert pronta.publicacoes() == []


def test_cancelar_depois_de_publicar_mantem_o_retrato(client, pronta):
    publicada = pronta.publicar(client).json()
    pronta.definir_status("CANCELADO")
    assert pronta.publicar(client).json() == publicada
    assert pronta.publico(client).json()["publicado"] is True


def test_edicao_inexistente_responde_404(client, publicacao):
    outra = uuid4()
    assert publicacao.publico(client, outra).status_code == 404
    rota = f"/admin/hackathons/{outra}/publicacao-resultados"
    assert client.get(rota, headers=publicacao._h()).status_code == 404
    assert client.post(f"{rota}/publicar", headers=publicacao._h()).status_code == 404


# --- permissões ----------------------------------------------------------------------------------


@pytest.mark.parametrize("papel", ["COMITE_CIENTIFICO", "COMITE_TECNICO", "PARTICIPANTE", "MENTOR"])
def test_so_o_organizador_publica(client, pronta, usuario_no_banco, papel):
    intruso = usuario_no_banco(papel=papel, senha=None)
    assert pronta.ver_publicacao(client, intruso).status_code == 403
    assert pronta.publicar(client, intruso).status_code == 403
    assert pronta.publicacoes() == []


def test_rotas_do_organizador_exigem_token(client, publicacao):
    assert client.get(publicacao.rota_publicacao).status_code == 401
    assert client.post(f"{publicacao.rota_publicacao}/publicar").status_code == 401


def test_organizador_de_outra_organizacao_nao_publica(
    client, pronta, organizacao, sql, usuario_no_banco
):
    org_a, org_b = organizacao(), organizacao()
    intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE hackathon SET organizacao_id = :o WHERE id = :h", o=org_a, h=pronta.hackathon_id)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org_b, u=intruso["id"])
    assert pronta.ver_publicacao(client, intruso).status_code == 403
    assert pronta.publicar(client, intruso).status_code == 403
    assert pronta.publicacoes() == []


def test_rota_publica_nao_exige_login_e_ignora_token(client, pronta):
    assert pronta.publicar(client).status_code == 200
    lider = pronta.lider_da(pronta.propostas[0])
    sem_token = pronta.publico(client)
    com = client.get(
        f"/publico/hackathons/{pronta.hackathon_id}/resultados", headers=com_token(lider)
    )
    assert sem_token.status_code == com.status_code == 200
    assert sem_token.json() == com.json()
