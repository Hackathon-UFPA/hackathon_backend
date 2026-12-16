"""BE-S7-04 (RF58, RF59, RNF08, RNF15, RNF25): painel administrativo da edição, números
reconciliados com o banco, filtros, paginação, autorização, ausência de dados privados e
quantidade de consultas independente do volume.

Montar o cenário completo custa dezenas de comandos SQL, então os testes de filtros ficam
agrupados em poucos testes com laços, e os de autorização usam uma edição vazia."""

import json
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.db.db import async_engine
from tests.test_avaliacao_tecnica import tecnica
from tests.test_convites import com_token

__all__ = ["tecnica"]  # fixture reaproveitada: projeto final com avaliadores do Comitê Técnico

TEXTO_DO_PARECER = "Arquitetura consistente, testes automatizados e deploy documentado."
CAMPOS_PRIVADOS = {
    "email",
    "senha",
    "nota",
    "nota_media",
    "nota_final",
    "nota_cientifica",
    "nota_tecnica",
    "parecer",
    "pareceres",
    "comentarios",
    "recomendacao",
    "classificacao",
    "arquivo_url",
    "repositorio_url",
    "relatorio_pdf",
    "motivo_recusa",
}
ROTAS = ["", "/equipes", "/propostas", "/avaliacoes"]


# --- Cenários ---


@pytest.fixture
def basica(sql, usuario_no_banco):
    """Organização, edição vazia e Organizador: o bastante para autorização e validação."""
    organizacoes = [
        sql(
            "INSERT INTO organizacoes(nome, tipo) VALUES ('Org do painel', 'EMPRESA') RETURNING id"
        )[0]["id"]
    ]
    org = organizacoes[0]
    h = sql(
        "INSERT INTO hackathon(nome, status, organizacao_id) VALUES"
        " ('Edição do painel', 'ATIVO', :o) RETURNING id",
        o=org,
    )[0]["id"]
    organizador = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org, u=organizador["id"])

    def outra_organizacao():
        """Organizador de uma segunda organização."""
        organizacoes.append(
            sql(
                "INSERT INTO organizacoes(nome, tipo) VALUES ('Outra org', 'EMPRESA') RETURNING id"
            )[0]["id"]
        )
        intruso = usuario_no_banco(papel="ORGANIZADOR", senha=None)
        sql(
            "UPDATE usuarios SET organizacao_id = :o WHERE id = :u",
            o=organizacoes[-1],
            u=intruso["id"],
        )
        return intruso

    yield SimpleNamespace(
        h=h, org=org, organizador=organizador, sql=sql, outra_organizacao=outra_organizacao
    )

    sql("DELETE FROM hackathon WHERE id = :h", h=h)
    sql("UPDATE usuarios SET organizacao_id = NULL WHERE organizacao_id = ANY(:o)", o=organizacoes)
    sql("DELETE FROM organizacoes WHERE id = ANY(:o)", o=organizacoes)


@pytest.fixture
def edicao(tecnica, sql, usuario_no_banco):
    """Edição de uma organização com 6 equipes, 5 propostas e as duas fases de avaliação.

    Montada sobre o cenário técnico (projeto final com submissão final e dois avaliadores
    técnicos). Equipe: situação, categoria, proposta e avaliação científica (c1 e c2):

    - Alfa: HOMOLOGADA, ESTUDANTES, enviada e aprovada; c1 enviou, c2 deixou rascunho.
    - Beta: HOMOLOGADA, PROFISSIONAIS, enviada e reprovada; c1 e c2 enviaram.
    - Zeta: HOMOLOGADA, MISTA, enviada e aprovada; só c1 designado, sem avaliação.
    - Gama: AGUARDANDO_HOMOLOGACAO, MISTA, rascunho sem tema, sem avaliadores.
    - Delta 100%: EM_FORMACAO, ESTUDANTES, sem proposta.
    - Epsilon: NAO_HOMOLOGADA, ESTUDANTES, enviada no tema 2, sem resultado nem avaliadores.
    """
    h = tecnica.hackathon_id
    org = sql(
        "INSERT INTO organizacoes(nome, tipo) VALUES ('Org do painel', 'EMPRESA') RETURNING id"
    )[0]["id"]
    sql("UPDATE hackathon SET organizacao_id = :o WHERE id = :h", o=org, h=h)

    def na_organizacao(*usuarios):
        sql(
            "UPDATE usuarios SET organizacao_id = :o WHERE id = ANY(:ids)",
            o=org,
            ids=[u["id"] for u in usuarios],
        )

    # Equipe interna da organização
    organizador = tecnica.organizador
    cientificos = [usuario_no_banco(papel="COMITE_CIENTIFICO", senha=None) for _ in range(2)]
    mentor = usuario_no_banco(papel="MENTOR", ativo=False, senha=None)
    na_organizacao(organizador, mentor, *cientificos, *tecnica.avaliadores)
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=tecnica.avaliadores[2]["id"])

    # Temas
    tema1 = tecnica.tema_id
    tema2 = sql(
        "INSERT INTO temas(hackathon_id, titulo, ativo) VALUES (:h, 'Tema Educação', true)"
        " RETURNING id",
        h=h,
    )[0]["id"]
    tema3 = sql(
        "INSERT INTO temas(hackathon_id, titulo, ativo) VALUES (:h, 'Tema Vazio', false)"
        " RETURNING id",
        h=h,
    )[0]["id"]

    def ajustar(equipe_id, submissao_id, nome, situacao, categoria, titulo):
        sql(
            "UPDATE equipes SET nome = :n, situacao = CAST(:s AS situacao_equipe),"
            " categoria = CAST(:c AS categoria_equipe) WHERE id = :e",
            n=nome,
            s=situacao,
            c=categoria,
            e=equipe_id,
        )
        sql("UPDATE submissoes SET titulo = :t WHERE id = :s", t=titulo, s=submissao_id)
        return SimpleNamespace(equipe=equipe_id, proposta=submissao_id, nome=nome)

    def nova_equipe(nome, situacao, categoria, *, proposta=None, tema=None, titulo=None):
        equipe_id = sql(
            "INSERT INTO equipes(hackathon_id, nome, situacao, categoria) VALUES"
            " (:h, :n, CAST(:s AS situacao_equipe), CAST(:c AS categoria_equipe)) RETURNING id",
            h=h,
            n=nome,
            s=situacao,
            c=categoria,
        )[0]["id"]
        submissao_id = None
        if proposta:
            submissao_id = sql(
                "INSERT INTO submissoes(equipe_id, hackathon_id, tema_id, status, titulo,"
                " descricao, ods, bases_dados, enviado_em) VALUES (:e, :h, :t,"
                " CAST(:st AS status_proposta), :ti, 'Descrição', '{1}', 'IBGE',"
                " CASE WHEN :st = 'ENVIADA' THEN now() END) RETURNING id",
                e=equipe_id,
                h=h,
                t=tema,
                st=proposta,
                ti=titulo,
            )[0]["id"]
        return SimpleNamespace(equipe=equipe_id, proposta=submissao_id, nome=nome)

    def membro(equipe_id, **conta):
        usuario = usuario_no_banco(senha=None, **conta)
        sql(
            "INSERT INTO membros_equipe(equipe_id, usuario_id, hackathon_id, funcao)"
            " VALUES (:e, :u, :h, 'DESENVOLVEDOR')",
            e=equipe_id,
            u=usuario["id"],
            h=h,
        )
        return usuario

    alfa_proposta = tecnica.projeto_id
    alfa = ajustar(
        tecnica.equipe_de[alfa_proposta],
        alfa_proposta,
        "Alfa",
        "HOMOLOGADA",
        "ESTUDANTES",
        "Projeto Alfa",
    )
    beta_proposta = tecnica.projeto(aprovada=False)
    beta = ajustar(
        tecnica.equipe_de[beta_proposta],
        beta_proposta,
        "Beta",
        "HOMOLOGADA",
        "PROFISSIONAIS",
        "Projeto Beta",
    )
    zeta_proposta = tecnica.projeto(aprovada=True)
    zeta = ajustar(
        tecnica.equipe_de[zeta_proposta],
        zeta_proposta,
        "Zeta",
        "HOMOLOGADA",
        "MISTA",
        "Projeto Zeta",
    )
    gama = nova_equipe(
        "Gama", "AGUARDANDO_HOMOLOGACAO", "MISTA", proposta="RASCUNHO", titulo="Rascunho da Gama"
    )
    delta = nova_equipe("Delta 100%", "EM_FORMACAO", "ESTUDANTES")
    epsilon = nova_equipe(
        "Epsilon",
        "NAO_HOMOLOGADA",
        "ESTUDANTES",
        proposta="ENVIADA",
        tema=tema2,
        titulo="Proposta da Epsilon",
    )

    # Integrantes: Alfa 3, Beta 1, Zeta 1, Gama 1, Delta 1. Duas contas aguardam comprovante.
    pendente_alfa = membro(alfa.equipe, situacao_conta="PENDENTE")
    membro(alfa.equipe)
    membro(gama.equipe)
    pendente_delta = membro(delta.equipe, situacao_conta="PENDENTE")

    def comprovante(usuario, status):
        sql(
            "INSERT INTO comprovantes_vinculo(usuario_id, hackathon_id, arquivo_url, status,"
            " motivo_recusa, validado_por, validado_em) VALUES (:u, :h,"
            " 'https://exemplo.com/comprovante.pdf', CAST(:s AS status_comprovante),"
            " CASE WHEN :s = 'RECUSADO' THEN 'Ilegível' END,"
            " CASE WHEN :s <> 'PENDENTE' THEN CAST(:v AS uuid) END,"
            " CASE WHEN :s <> 'PENDENTE' THEN now() END)",
            u=usuario["id"],
            h=h,
            s=status,
            v=organizador["id"],
        )

    comprovante(pendente_alfa, "PENDENTE")
    comprovante(pendente_delta, "RECUSADO")

    # Avaliação científica: 5 designações (3 enviadas, 1 rascunho, 1 sem avaliação)
    def designar(proposta_id, avaliador):
        sql(
            "INSERT INTO designacoes_avaliacao(submissao_id, hackathon_id, avaliador_id)"
            " VALUES (:s, :h, :a)",
            s=proposta_id,
            h=h,
            a=avaliador["id"],
        )

    def avaliar(proposta_id, avaliador, status):
        sql(
            "INSERT INTO avaliacoes(submissao_id, avaliador_id, status, nota, recomendacao,"
            " comentarios, avaliado_em) VALUES (:s, :a, CAST(:st AS status_avaliacao), 8.5,"
            " 'APROVACAO', 'Comentário reservado', now())",
            s=proposta_id,
            a=avaliador["id"],
            st=status,
        )

    c1, c2 = cientificos
    for proposta_id, avaliadores in (
        (alfa.proposta, (c1, c2)),
        (beta.proposta, (c1, c2)),
        (zeta.proposta, (c1,)),
    ):
        for avaliador in avaliadores:
            designar(proposta_id, avaliador)
    avaliar(alfa.proposta, c1, "ENVIADA")
    avaliar(alfa.proposta, c2, "RASCUNHO")
    avaliar(beta.proposta, c1, "ENVIADA")
    avaliar(beta.proposta, c2, "ENVIADA")

    # Avaliação técnica: Alfa tem dois avaliadores vigentes e uma designação substituída
    tecnica.designar(alfa_proposta, tecnica.avaliadores[2])
    sql(
        "UPDATE designacoes_projeto_final SET removida_em = now(), removida_por = :o"
        " WHERE submissao_id = :s AND avaliador_id = :a",
        o=organizador["id"],
        s=alfa_proposta,
        a=tecnica.avaliadores[2]["id"],
    )

    # Pedidos de dados pessoais (LGPD): dois abertos e um respondido
    lideres = [tecnica.lider_de[p] for p in (alfa_proposta, beta_proposta, zeta_proposta)]

    def solicitacao(usuario, tipo, situacao):
        sql(
            "INSERT INTO solicitacoes_dados_pessoais(protocolo, usuario_id, hackathon_id, tipo,"
            " situacao, respondida_em, respondida_por, resposta) VALUES (:p, :u, :h,"
            " CAST(:t AS tipo_solicitacao_dados), CAST(:s AS situacao_solicitacao_dados),"
            " CASE WHEN :s = 'RESPONDIDA' THEN now() END,"
            " CASE WHEN :s = 'RESPONDIDA' THEN CAST(:o AS uuid) END,"
            " CASE WHEN :s = 'RESPONDIDA' THEN 'Atendido' END)",
            p=f"LGPD-{uuid4().hex[:12]}",
            u=usuario["id"],
            h=h,
            t=tipo,
            s=situacao,
            o=organizador["id"],
        )

    solicitacao(lideres[0], "ACESSO", "ABERTA")
    solicitacao(lideres[1], "EXCLUSAO", "ABERTA")
    solicitacao(lideres[2], "ACESSO", "RESPONDIDA")

    yield SimpleNamespace(
        h=h,
        org=org,
        tecnica=tecnica,
        organizador=organizador,
        cientificos=cientificos,
        temas=SimpleNamespace(um=tema1, dois=tema2, tres=tema3),
        alfa=alfa,
        beta=beta,
        zeta=zeta,
        gama=gama,
        delta=delta,
        epsilon=epsilon,
        pendentes=[pendente_alfa, pendente_delta],
        sql=sql,
    )

    for comando in (
        "DELETE FROM solicitacoes_dados_pessoais WHERE hackathon_id = :h",
        "DELETE FROM comprovantes_vinculo WHERE hackathon_id = :h",
        "DELETE FROM resultados_projeto_final WHERE hackathon_id = :h",
        "DELETE FROM homologacoes_resultado_final WHERE hackathon_id = :h",
        "DELETE FROM avaliacoes WHERE submissao_id IN"
        " (SELECT id FROM submissoes WHERE hackathon_id = :h)",
        "DELETE FROM designacoes_avaliacao WHERE hackathon_id = :h",
        "UPDATE hackathon SET organizacao_id = NULL WHERE id = :h",
        "UPDATE usuarios SET organizacao_id = NULL WHERE organizacao_id = :o",
        "DELETE FROM organizacoes WHERE id = :o",
    ):
        sql(comando, h=h, o=org)


# --- Chamadas ---


def consultar(client, edicao, caminho="", *, quem=None, hackathon_id=None, **params):
    quem = quem or edicao.organizador
    return client.get(
        f"/admin/hackathons/{hackathon_id or edicao.h}/painel{caminho}",
        headers=com_token(quem["id"]),
        params=params,
    )


def ler(client, edicao, caminho="", **params):
    resposta = consultar(client, edicao, caminho, **params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def nomes(corpo):
    return [item["nome"] for item in corpo["itens"]]


def equipes_das_propostas(corpo):
    return [item["equipe_nome"] for item in corpo["itens"]]


def escalar(sql, comando, **params):
    return sql(comando, **params)[0]["n"]


def chaves(valor) -> set[str]:
    """Todas as chaves de um JSON, em qualquer profundidade."""
    if isinstance(valor, dict):
        return set(valor) | {c for v in valor.values() for c in chaves(v)}
    if isinstance(valor, list):
        return {c for v in valor for c in chaves(v)}
    return set()


# --- Indicadores ---


def test_indicadores_da_edicao(client, edicao, sql):
    corpo = ler(client, edicao)

    assert corpo["edicao"] == {
        "id": str(edicao.h),
        "nome": "Teste de projetos finais",
        "status": "ATIVO",
    }
    assert corpo["gerado_em"].endswith(("Z", "+00:00"))
    assert corpo["usuarios"] == {
        "participantes": 7,
        "participantes_com_conta_pendente": 2,
        "equipe_interna": {
            "ORGANIZADOR": {"ativas": 1, "desativadas": 0},
            "COMITE_CIENTIFICO": {"ativas": 2, "desativadas": 0},
            "COMITE_TECNICO": {"ativas": 2, "desativadas": 1},
            "MENTOR": {"ativas": 0, "desativadas": 1},
        },
    }
    assert corpo["equipes"] == {
        "total": 6,
        "por_situacao": {
            "EM_FORMACAO": 1,
            "AGUARDANDO_HOMOLOGACAO": 1,
            "HOMOLOGADA": 3,
            "NAO_HOMOLOGADA": 1,
        },
        "por_categoria": {"ESTUDANTES": 3, "PROFISSIONAIS": 1, "MISTA": 2},
    }
    assert corpo["propostas"] == {
        "rascunhos": 1,
        "enviadas": 4,
        "total": 5,
        "por_tema": [
            {
                "tema_id": str(edicao.temas.um),
                "titulo": "Tema",
                "ativo": True,
                "rascunhos": 0,
                "enviadas": 3,
                "total": 3,
            },
            {
                "tema_id": str(edicao.temas.dois),
                "titulo": "Tema Educação",
                "ativo": True,
                "rascunhos": 0,
                "enviadas": 1,
                "total": 1,
            },
            {
                "tema_id": str(edicao.temas.tres),
                "titulo": "Tema Vazio",
                "ativo": False,
                "rascunhos": 0,
                "enviadas": 0,
                "total": 0,
            },
        ],
        "sem_tema": {"rascunhos": 1, "enviadas": 0, "total": 1},
    }
    assert corpo["avaliacoes"] == {
        "cientifica": {"designacoes": 5, "pendentes": 1, "rascunhos": 1, "enviadas": 3},
        "tecnica": {"designacoes": 2, "pendentes": 2, "rascunhos": 0, "enviadas": 0},
    }
    assert corpo["submissoes_finais"]["enviadas"] == 1
    # O resultado homologado é imutável: os totais são os que o cenário gravou
    homologado = sql(
        "SELECT total_propostas, total_aprovadas FROM homologacoes_resultado"
        " WHERE hackathon_id = :h",
        h=edicao.h,
    )[0]
    assert corpo["resultados"]["cientifico"]["total_propostas"] == homologado["total_propostas"]
    assert corpo["resultados"]["cientifico"]["total_aprovadas"] == homologado["total_aprovadas"]
    assert corpo["resultados"]["cientifico"]["homologado_em"]
    assert corpo["resultados"]["final"] is None
    assert corpo["resultados"]["finalistas"] == 0
    assert corpo["pendencias"] == {
        "comprovantes_pendentes": 1,
        "equipes_aguardando_homologacao": 1,
        "propostas_sem_avaliadores": 1,
        "avaliacoes_cientificas_nao_enviadas": 2,
        "avaliacoes_tecnicas_nao_enviadas": 2,
        "projetos_finais_sem_submissao": 1,
        "solicitacoes_dados_abertas": 2,
    }


def test_numeros_reconciliam_com_o_banco(client, edicao, sql):
    """Cada número sai de uma consulta do painel; aqui é conferido com SQL escrito à parte."""
    corpo = ler(client, edicao)
    h = edicao.h

    por_situacao = {
        linha["situacao"]: linha["n"]
        for linha in sql(
            "SELECT situacao::text AS situacao, count(*) AS n FROM equipes"
            " WHERE hackathon_id = :h GROUP BY 1",
            h=h,
        )
    }
    for situacao, total in corpo["equipes"]["por_situacao"].items():
        assert total == por_situacao.get(situacao, 0)
    assert corpo["equipes"]["total"] == sum(por_situacao.values())

    assert corpo["propostas"]["total"] == escalar(
        sql, "SELECT count(*) AS n FROM submissoes WHERE hackathon_id = :h", h=h
    )
    assert corpo["propostas"]["enviadas"] == escalar(
        sql,
        "SELECT count(*) AS n FROM submissoes WHERE hackathon_id = :h AND status = 'ENVIADA'",
        h=h,
    )
    assert corpo["usuarios"]["participantes"] == escalar(
        sql,
        "SELECT count(DISTINCT m.usuario_id) AS n FROM membros_equipe m"
        " JOIN equipes e ON e.id = m.equipe_id WHERE e.hackathon_id = :h",
        h=h,
    )
    cientifica = corpo["avaliacoes"]["cientifica"]
    assert cientifica["designacoes"] == escalar(
        sql, "SELECT count(*) AS n FROM designacoes_avaliacao WHERE hackathon_id = :h", h=h
    )
    assert cientifica["enviadas"] == escalar(
        sql,
        "SELECT count(*) AS n FROM avaliacoes a JOIN submissoes s ON s.id = a.submissao_id"
        " WHERE s.hackathon_id = :h AND a.status = 'ENVIADA'",
        h=h,
    )
    assert corpo["avaliacoes"]["tecnica"]["designacoes"] == escalar(
        sql,
        "SELECT count(*) AS n FROM designacoes_projeto_final"
        " WHERE hackathon_id = :h AND removida_em IS NULL",
        h=h,
    )
    assert corpo["pendencias"]["comprovantes_pendentes"] == escalar(
        sql,
        "SELECT count(*) AS n FROM comprovantes_vinculo"
        " WHERE hackathon_id = :h AND status = 'PENDENTE'",
        h=h,
    )
    assert corpo["pendencias"]["solicitacoes_dados_abertas"] == escalar(
        sql,
        "SELECT count(*) AS n FROM solicitacoes_dados_pessoais"
        " WHERE hackathon_id = :h AND situacao = 'ABERTA'",
        h=h,
    )
    totais_das_listas = {
        "/equipes": corpo["equipes"]["total"],
        "/propostas": corpo["propostas"]["total"],
        "/avaliacoes": cientifica["designacoes"] + corpo["avaliacoes"]["tecnica"]["designacoes"],
    }
    for lista, total in totais_das_listas.items():
        assert ler(client, edicao, lista)["total"] == total, lista


def test_avaliacao_tecnica_acompanha_rascunho_e_envio(client, edicao, sql):
    t = edicao.tecnica
    assert t.salvar(client).status_code == 200
    assert t.enviar(client, t.completo(), quem=t.avaliadores[1]).status_code == 200

    corpo = ler(client, edicao)

    assert corpo["avaliacoes"]["tecnica"] == {
        "designacoes": 2,
        "pendentes": 0,
        "rascunhos": 1,
        "enviadas": 1,
    }
    assert corpo["pendencias"]["avaliacoes_tecnicas_nao_enviadas"] == 1
    assert corpo["submissoes_finais"]["fixadas_para_avaliacao"] == escalar(
        sql,
        "SELECT count(*) AS n FROM submissoes_finais"
        " WHERE hackathon_id = :h AND versao_avaliacao_id IS NOT NULL",
        h=edicao.h,
    )
    situacoes = {
        item["avaliador_id"]: item["situacao"]
        for item in ler(client, edicao, "/avaliacoes", fase="PROJETO_FINAL")["itens"]
    }
    assert situacoes == {
        str(t.avaliadores[0]["id"]): "RASCUNHO",
        str(t.avaliadores[1]["id"]): "ENVIADA",
    }


def test_resultado_final_homologado_aparece_no_resumo(client, edicao, sql):
    cientifica = sql("SELECT id FROM homologacoes_resultado WHERE hackathon_id = :h", h=edicao.h)[
        0
    ]["id"]
    sql(
        "INSERT INTO homologacoes_resultado_final(hackathon_id, homologacao_cientifica_id,"
        " homologado_por, peso_comite_cientifico, peso_comite_tecnico, divulgar_posicoes,"
        " total_projetos, total_classificados, total_nao_aprovados, total_notificacoes)"
        " VALUES (:h, :c, :o, 40, 60, false, 2, 1, 1, 0)",
        h=edicao.h,
        c=cientifica,
        o=edicao.organizador["id"],
    )

    final = ler(client, edicao)["resultados"]["final"]

    assert final["total_projetos"] == 2
    assert final["total_classificados"] == 1
    assert final["total_nao_aprovados"] == 1
    assert final["homologado_em"]


def test_edicao_sem_dados_devolve_zeros_e_listas_vazias(client, basica):
    corpo = ler(client, basica)

    assert corpo["usuarios"]["participantes"] == 0
    assert corpo["usuarios"]["equipe_interna"]["ORGANIZADOR"] == {"ativas": 1, "desativadas": 0}
    assert set(corpo["equipes"]["por_situacao"]) == {
        "EM_FORMACAO",
        "AGUARDANDO_HOMOLOGACAO",
        "HOMOLOGADA",
        "NAO_HOMOLOGADA",
    }
    assert set(corpo["equipes"]["por_situacao"].values()) == {0}
    assert corpo["propostas"] == {
        "rascunhos": 0,
        "enviadas": 0,
        "total": 0,
        "por_tema": [],
        "sem_tema": {"rascunhos": 0, "enviadas": 0, "total": 0},
    }
    assert corpo["resultados"] == {"cientifico": None, "final": None, "finalistas": 0}
    assert set(corpo["pendencias"].values()) == {0}
    for lista in ROTAS[1:]:
        pagina = ler(client, basica, lista)
        assert pagina["total"] == 0, lista
        assert pagina["itens"] == [], lista


# --- Equipes ---


def test_lista_de_equipes_em_ordem_alfabetica_com_o_resumo_de_cada_uma(client, edicao):
    corpo = ler(client, edicao, "/equipes")

    assert corpo["total"] == 6
    assert corpo["limite"] == 50
    assert corpo["deslocamento"] == 0
    assert nomes(corpo) == ["Alfa", "Beta", "Delta 100%", "Epsilon", "Gama", "Zeta"]
    alfa, _, delta, epsilon, gama, _ = corpo["itens"]
    assert alfa == {
        "equipe_id": str(edicao.alfa.equipe),
        "nome": "Alfa",
        "categoria": "ESTUDANTES",
        "situacao": "HOMOLOGADA",
        "integrantes": 3,
        "proposta": "ENVIADA",
        "tema_id": str(edicao.temas.um),
        "tema_titulo": "Tema",
        "inscricao_concluida_em": None,
        "homologada_em": None,
        "criado_em": alfa["criado_em"],
    }
    assert (delta["integrantes"], delta["proposta"], delta["tema_titulo"]) == (
        1,
        "SEM_PROPOSTA",
        None,
    )
    assert (epsilon["proposta"], epsilon["tema_titulo"]) == ("ENVIADA", "Tema Educação")
    assert (gama["proposta"], gama["tema_id"], gama["tema_titulo"]) == ("RASCUNHO", None, None)


def test_filtros_e_paginacao_de_equipes(client, edicao):
    todas = ["Alfa", "Beta", "Delta 100%", "Epsilon", "Gama", "Zeta"]
    casos = [
        ({"situacao": "HOMOLOGADA"}, ["Alfa", "Beta", "Zeta"]),
        ({"situacao": "EM_FORMACAO"}, ["Delta 100%"]),
        ({"categoria": "MISTA"}, ["Gama", "Zeta"]),
        ({"proposta": "SEM_PROPOSTA"}, ["Delta 100%"]),
        ({"proposta": "RASCUNHO"}, ["Gama"]),
        ({"proposta": "ENVIADA"}, ["Alfa", "Beta", "Epsilon", "Zeta"]),
        ({"tema_id": str(edicao.temas.um)}, ["Alfa", "Beta", "Zeta"]),
        ({"tema_id": str(edicao.temas.dois)}, ["Epsilon"]),
        ({"tema_id": str(edicao.temas.tres)}, []),
        ({"situacao": "HOMOLOGADA", "categoria": "MISTA"}, ["Zeta"]),
        ({"busca": "gam"}, ["Gama"]),
        ({"busca": "ALFA"}, ["Alfa"]),
        # % e _ valem como texto, não como curinga
        ({"busca": "%"}, ["Delta 100%"]),
        ({"busca": "_"}, []),
        ({"busca": "   "}, todas),
        ({"situacao": "HOMOLOGADA", "busca": "gama"}, []),
    ]
    for filtros, esperado in casos:
        corpo = ler(client, edicao, "/equipes", **filtros)
        assert nomes(corpo) == esperado, filtros
        assert corpo["total"] == len(esperado), filtros

    paginas = [ler(client, edicao, "/equipes", limite=2, deslocamento=d) for d in (0, 2, 4, 10)]
    assert [nomes(pagina) for pagina in paginas] == [
        ["Alfa", "Beta"],
        ["Delta 100%", "Epsilon"],
        ["Gama", "Zeta"],
        [],
    ]
    assert {pagina["total"] for pagina in paginas} == {6}
    assert (paginas[1]["limite"], paginas[1]["deslocamento"]) == (2, 2)

    filtrada = ler(client, edicao, "/equipes", situacao="HOMOLOGADA", limite=1, deslocamento=1)
    assert (nomes(filtrada), filtrada["total"]) == (["Beta"], 3)


# --- Propostas ---


def test_lista_de_propostas_com_andamento_e_resultado(client, edicao):
    corpo = ler(client, edicao, "/propostas")

    assert corpo["total"] == 5
    assert equipes_das_propostas(corpo) == ["Alfa", "Beta", "Epsilon", "Gama", "Zeta"]
    por_equipe = {item["equipe_nome"]: item for item in corpo["itens"]}
    beta = por_equipe["Beta"]
    assert beta == {
        "submissao_id": str(edicao.beta.proposta),
        "equipe_id": str(edicao.beta.equipe),
        "equipe_nome": "Beta",
        "titulo": "Projeto Beta",
        "status": "ENVIADA",
        "tema_id": str(edicao.temas.um),
        "tema_titulo": "Tema",
        "enviado_em": beta["enviado_em"],
        "atualizado_em": beta["atualizado_em"],
        "avaliadores_designados": 2,
        "avaliacoes_enviadas": 2,
        "avaliacao": "CONCLUIDA",
        "resultado": "REPROVADA",
    }
    assert beta["enviado_em"] is not None
    assert [(nome, i["avaliacao"], i["resultado"]) for nome, i in por_equipe.items()] == [
        ("Alfa", "EM_ANDAMENTO", "APROVADA"),
        ("Beta", "CONCLUIDA", "REPROVADA"),
        ("Epsilon", "SEM_AVALIADORES", "SEM_RESULTADO"),
        ("Gama", None, "SEM_RESULTADO"),
        ("Zeta", "EM_ANDAMENTO", "APROVADA"),
    ]
    zeta = por_equipe["Zeta"]
    assert (zeta["avaliadores_designados"], zeta["avaliacoes_enviadas"]) == (1, 0)


def test_filtros_e_paginacao_de_propostas(client, edicao):
    casos = [
        ({"status": "RASCUNHO"}, ["Gama"]),
        ({"status": "ENVIADA"}, ["Alfa", "Beta", "Epsilon", "Zeta"]),
        ({"tema_id": str(edicao.temas.um)}, ["Alfa", "Beta", "Zeta"]),
        ({"tema_id": str(edicao.temas.dois)}, ["Epsilon"]),
        ({"tema_id": str(edicao.temas.tres)}, []),
        ({"resultado": "APROVADA"}, ["Alfa", "Zeta"]),
        ({"resultado": "REPROVADA"}, ["Beta"]),
        ({"resultado": "SEM_RESULTADO"}, ["Epsilon", "Gama"]),
        ({"avaliacao": "SEM_AVALIADORES"}, ["Epsilon"]),
        ({"avaliacao": "EM_ANDAMENTO"}, ["Alfa", "Zeta"]),
        ({"avaliacao": "CONCLUIDA"}, ["Beta"]),
        ({"busca": "proposta da"}, ["Epsilon"]),
        ({"busca": "alf"}, ["Alfa"]),
        ({"busca": "rascunho da"}, ["Gama"]),
        (
            {"status": "ENVIADA", "resultado": "APROVADA", "avaliacao": "EM_ANDAMENTO"},
            ["Alfa", "Zeta"],
        ),
        ({"status": "RASCUNHO", "avaliacao": "SEM_AVALIADORES"}, []),
    ]
    for filtros, esperado in casos:
        corpo = ler(client, edicao, "/propostas", **filtros)
        assert equipes_das_propostas(corpo) == esperado, filtros
        assert corpo["total"] == len(esperado), filtros

    pagina = ler(client, edicao, "/propostas", limite=2, deslocamento=3)
    assert equipes_das_propostas(pagina) == ["Gama", "Zeta"]
    assert pagina["total"] == 5


def test_pendencias_correspondem_as_listas_citadas(client, edicao):
    """Cada pendência do resumo tem uma lista com o mesmo total."""
    pendencias = ler(client, edicao)["pendencias"]

    assert (
        ler(client, edicao, "/equipes", situacao="AGUARDANDO_HOMOLOGACAO")["total"]
        == pendencias["equipes_aguardando_homologacao"]
    )
    assert (
        ler(client, edicao, "/propostas", avaliacao="SEM_AVALIADORES")["total"]
        == pendencias["propostas_sem_avaliadores"]
    )
    for fase, campo in (
        ("PROPOSTA", "avaliacoes_cientificas_nao_enviadas"),
        ("PROJETO_FINAL", "avaliacoes_tecnicas_nao_enviadas"),
    ):
        nao_enviadas = sum(
            ler(client, edicao, "/avaliacoes", fase=fase, situacao=situacao)["total"]
            for situacao in ("PENDENTE", "RASCUNHO")
        )
        assert nao_enviadas == pendencias[campo], campo


# --- Avaliações ---


def test_lista_de_avaliacoes_junta_as_duas_fases(client, edicao):
    corpo = ler(client, edicao, "/avaliacoes")

    assert corpo["total"] == 7
    assert [item["fase"] for item in corpo["itens"]] == ["PROPOSTA"] * 5 + ["PROJETO_FINAL"] * 2
    cientificas = [(i["equipe_nome"], i["situacao"]) for i in corpo["itens"][:5]]
    assert sorted(cientificas) == sorted(
        [
            ("Alfa", "ENVIADA"),
            ("Alfa", "RASCUNHO"),
            ("Beta", "ENVIADA"),
            ("Beta", "ENVIADA"),
            ("Zeta", "PENDENTE"),
        ]
    )
    assert {i["equipe_nome"] for i in corpo["itens"][5:]} == {"Alfa"}
    assert {i["situacao"] for i in corpo["itens"][5:]} == {"PENDENTE"}
    pendente = next(i for i in corpo["itens"] if i["equipe_nome"] == "Zeta")
    assert pendente["atualizado_em"] is None
    assert pendente["atribuido_em"] is not None
    assert pendente["titulo"] == "Projeto Zeta"
    assert pendente["avaliador_id"] == str(edicao.cientificos[0]["id"])


def test_filtros_e_paginacao_de_avaliacoes(client, edicao):
    c1, c2 = edicao.cientificos
    tecnicos = edicao.tecnica.avaliadores
    casos = [
        ({"fase": "PROPOSTA"}, 5),
        ({"fase": "PROJETO_FINAL"}, 2),
        ({"situacao": "PENDENTE"}, 3),
        ({"situacao": "RASCUNHO"}, 1),
        ({"situacao": "ENVIADA"}, 3),
        ({"fase": "PROPOSTA", "situacao": "PENDENTE"}, 1),
        ({"fase": "PROJETO_FINAL", "situacao": "ENVIADA"}, 0),
        ({"avaliador_id": str(c1["id"])}, 3),
        ({"avaliador_id": str(c2["id"])}, 2),
        ({"avaliador_id": str(tecnicos[0]["id"])}, 1),
        # Designação substituída guarda o histórico e não conta
        ({"avaliador_id": str(tecnicos[2]["id"])}, 0),
        ({"avaliador_id": str(uuid4())}, 0),
        ({"avaliador_id": str(c1["id"]), "situacao": "ENVIADA"}, 2),
    ]
    for filtros, total in casos:
        corpo = ler(client, edicao, "/avaliacoes", **filtros)
        assert corpo["total"] == total, filtros
        assert len(corpo["itens"]) == total, filtros
        for campo in ("fase", "situacao", "avaliador_id"):
            if campo in filtros:
                assert {item[campo] for item in corpo["itens"]} <= {filtros[campo]}, filtros

    paginas = [ler(client, edicao, "/avaliacoes", limite=3, deslocamento=d) for d in (0, 3, 6)]
    assert [len(pagina["itens"]) for pagina in paginas] == [3, 3, 1]
    assert {pagina["total"] for pagina in paginas} == {7}
    ids = [item["designacao_id"] for pagina in paginas for item in pagina["itens"]]
    assert len(set(ids)) == 7


# --- Privacidade ---


def test_respostas_nao_expoem_dados_privados(client, edicao):
    t = edicao.tecnica
    assert t.salvar(client).status_code == 200
    assert t.enviar(client, t.completo(), quem=t.avaliadores[1]).status_code == 200
    respostas = [
        ler(client, edicao),
        ler(client, edicao, "/equipes"),
        ler(client, edicao, "/propostas"),
        ler(client, edicao, "/avaliacoes"),
    ]
    texto = json.dumps(respostas, ensure_ascii=False)

    assert not chaves(respostas) & CAMPOS_PRIVADOS
    for conta in (
        edicao.organizador,
        *edicao.cientificos,
        *t.avaliadores,
        *edicao.pendentes,
        *t.lider_de.values(),
    ):
        assert conta["email"] not in texto
    for segredo in (TEXTO_DO_PARECER, "Comentário reservado", "comprovante.pdf", "Ilegível"):
        assert segredo not in texto


# --- Autorização e validação ---


def test_sem_token_responde_401(client, basica):
    for caminho in ROTAS:
        resposta = client.get(f"/admin/hackathons/{basica.h}/painel{caminho}")
        assert resposta.status_code == 401, caminho


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "COMITE_CIENTIFICO", "COMITE_TECNICO", "MENTOR"])
def test_perfis_sem_permissao_respondem_403(client, basica, usuario_no_banco, papel):
    quem = usuario_no_banco(papel=papel, senha=None)
    basica.sql(
        "UPDATE usuarios SET organizacao_id = :o, mentor_perfil_concluido_em = now(),"
        " mentor_ativado_em = now() WHERE id = :u",
        o=basica.org,
        u=quem["id"],
    )

    for caminho in ROTAS:
        resposta = consultar(client, basica, caminho, quem=quem)
        assert resposta.status_code == 403, (caminho, resposta.text)


def test_organizador_de_outra_organizacao_responde_403(client, basica):
    intruso = basica.outra_organizacao()

    for caminho in ROTAS:
        resposta = consultar(client, basica, caminho, quem=intruso)
        assert resposta.status_code == 403, caminho
        assert resposta.json()["detail"] == "Este hackathon pertence a outra organização."


def test_dev_passa_em_qualquer_organizacao(client, basica, usuario_no_banco):
    dev = usuario_no_banco(papel="DEV", senha=None)

    for caminho in ROTAS:
        assert consultar(client, basica, caminho, quem=dev).status_code == 200, caminho


def test_edicao_inexistente_responde_404(client, basica):
    for caminho in ROTAS:
        resposta = consultar(client, basica, caminho, hackathon_id=uuid4())
        assert resposta.status_code == 404, caminho
        assert resposta.json()["detail"] == "Hackathon não encontrado."


@pytest.mark.parametrize(
    ("caminho", "params"),
    [
        ("/equipes", {"limite": 0}),
        ("/equipes", {"limite": 101}),
        ("/equipes", {"deslocamento": -1}),
        ("/equipes", {"situacao": "INEXISTENTE"}),
        ("/equipes", {"categoria": "INEXISTENTE"}),
        ("/equipes", {"proposta": "INEXISTENTE"}),
        ("/equipes", {"tema_id": "nao-e-uuid"}),
        ("/equipes", {"busca": "x" * 101}),
        ("/propostas", {"status": "INEXISTENTE"}),
        ("/propostas", {"resultado": "INEXISTENTE"}),
        ("/propostas", {"avaliacao": "INEXISTENTE"}),
        ("/propostas", {"limite": 0}),
        ("/avaliacoes", {"fase": "INEXISTENTE"}),
        ("/avaliacoes", {"situacao": "INEXISTENTE"}),
        ("/avaliacoes", {"avaliador_id": "nao-e-uuid"}),
        ("/avaliacoes", {"deslocamento": -1}),
    ],
)
def test_filtros_e_paginacao_invalidos_respondem_422(client, basica, caminho, params):
    assert consultar(client, basica, caminho, **params).status_code == 422


def test_painel_e_somente_leitura(client, basica):
    for caminho in ROTAS:
        resposta = client.post(
            f"/admin/hackathons/{basica.h}/painel{caminho}",
            headers=com_token(basica.organizador["id"]),
            json={},
        )
        assert resposta.status_code == 405, caminho


# --- Volume e desempenho (RNF08, RNF25) ---


def consultas_de(client, edicao, caminho="", **params):
    executadas = []

    def registrar(conn, cursor, statement, parameters, context, executemany):
        executadas.append(statement)

    event.listen(async_engine.sync_engine, "before_cursor_execute", registrar)
    try:
        resposta = consultar(client, edicao, caminho, **params)
    finally:
        event.remove(async_engine.sync_engine, "before_cursor_execute", registrar)
    assert resposta.status_code == 200, resposta.text
    return executadas


def popular(sql, edicao, quantidade):
    """`quantidade` equipes homologadas, cada uma com proposta enviada e dois avaliadores
    científicos designados (um já avaliou), todas na edição do cenário."""
    c1, c2 = edicao.cientificos
    sql(
        "INSERT INTO equipes(hackathon_id, nome, situacao, categoria)"
        " SELECT :h, 'Carga ' || g, 'HOMOLOGADA', 'ESTUDANTES' FROM generate_series(1, :n) g",
        h=edicao.h,
        n=quantidade,
    )
    sql(
        "INSERT INTO submissoes(equipe_id, hackathon_id, tema_id, status, titulo, descricao,"
        " ods, bases_dados, enviado_em)"
        " SELECT e.id, :h, :t, 'ENVIADA', 'Proposta de carga', 'Descrição', '{1}', 'IBGE', now()"
        " FROM equipes e WHERE e.hackathon_id = :h AND e.nome LIKE 'Carga %'",
        h=edicao.h,
        t=edicao.temas.um,
    )
    for avaliador in (c1, c2):
        sql(
            "INSERT INTO designacoes_avaliacao(submissao_id, hackathon_id, avaliador_id)"
            " SELECT s.id, :h, :a FROM submissoes s JOIN equipes e ON e.id = s.equipe_id"
            " WHERE e.hackathon_id = :h AND e.nome LIKE 'Carga %'",
            h=edicao.h,
            a=avaliador["id"],
        )
    sql(
        "INSERT INTO avaliacoes(submissao_id, avaliador_id, status, nota, recomendacao,"
        " avaliado_em) SELECT s.id, :a, 'ENVIADA', 7, 'APROVACAO', now() FROM submissoes s"
        " JOIN equipes e ON e.id = s.equipe_id WHERE e.hackathon_id = :h AND e.nome LIKE 'Carga %'",
        h=edicao.h,
        a=c1["id"],
    )


def test_quantidade_de_consultas_nao_cresce_com_o_volume(client, edicao, sql):
    caminhos = [("", {}), ("/equipes", {}), ("/propostas", {}), ("/avaliacoes", {})]
    antes = {c: len(consultas_de(client, edicao, c, **p)) for c, p in caminhos}

    popular(sql, edicao, 300)
    depois = {c: len(consultas_de(client, edicao, c, **p)) for c, p in caminhos}

    assert depois == antes
    # Resumo: autorização, edição e uma consulta agrupada por indicador
    assert antes[""] <= 30
    assert all(total <= 10 for caminho, total in antes.items() if caminho)
    # E os números acompanham o volume
    corpo = ler(client, edicao)
    assert corpo["equipes"]["total"] == 306
    assert corpo["propostas"]["enviadas"] == 304
    assert corpo["avaliacoes"]["cientifica"]["designacoes"] == 605
    assert corpo["avaliacoes"]["cientifica"]["enviadas"] == 303


def test_painel_responde_rapido_com_volume(client, edicao, sql):
    popular(sql, edicao, 1500)
    # Abre a conexão antes de medir: o tempo medido é o da consulta
    consultar(client, edicao, "/equipes", limite=1)
    tempos = {}

    for caminho, params in (
        ("", {}),
        ("/equipes", {"situacao": "HOMOLOGADA", "limite": 100}),
        ("/propostas", {"avaliacao": "EM_ANDAMENTO", "limite": 100}),
        ("/avaliacoes", {"situacao": "PENDENTE", "limite": 100}),
        ("/avaliacoes", {"fase": "PROPOSTA", "limite": 100, "deslocamento": 2000}),
    ):
        # O menor de três tempos: um pico passageiro da máquina não pode reprovar o teste, mas uma
        # consulta sem índice ou com N+1 é lenta em todas as tentativas
        medidas = []
        for _ in range(3):
            inicio = time.perf_counter()
            resposta = consultar(client, edicao, caminho, **params)
            medidas.append(time.perf_counter() - inicio)
            assert resposta.status_code == 200, resposta.text
        tempos[f"{caminho or '/'} {params}"] = round(min(medidas), 3)

    print("\nTempos (s):", json.dumps(tempos, indent=1, ensure_ascii=False))
    # Limite folgado só para pegar regressões grosseiras (consulta sem índice, N+1)
    assert max(tempos.values()) < 2, tempos
