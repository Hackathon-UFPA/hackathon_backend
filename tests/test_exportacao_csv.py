"""BE-S7-08 (RF63, RNF15 a RNF18): exportação em CSV de inscritos, avaliações e resultados.

Conferem o conteúdo contra o banco, o formato do arquivo, a proteção contra injeção de fórmulas,
os filtros, o envio em fluxo contínuo, o registro de cada exportação e a autorização.

Montar o cenário completo custa dezenas de comandos SQL, então os testes agrupam as conferências
e os de autorização usam uma edição vazia."""

import asyncio
import csv
import io
import json
import re
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.const.enums import ConjuntoExportacao
from app.controllers.exportacao import FiltroInscritos
from app.models import Usuario
from app.services import exportacao as servico
from app.utils.csv_seguro import EscritorCsv
from tests.conftest import limpar_exportacoes
from tests.test_avaliacao_tecnica import tecnica
from tests.test_convites import com_token

__all__ = ["tecnica"]  # fixture reaproveitada: projeto final com avaliadores do Comitê Técnico

NOME_PERIGOSO = '=HYPERLINK("http://evil.example","clique")'
NOME_COM_ARESTAS = 'Silva, "Zé"\nJúnior'
TEXTO_DO_PARECER = "Arquitetura consistente, testes automatizados e deploy documentado."
PARECER_DO_RESULTADO = "Parecer sigiloso do Comitê Técnico"
COMENTARIO_RESERVADO = "Comentário reservado do avaliador"
ARQUIVOS = ["inscritos", "avaliacoes", "resultados-cientificos", "resultados-finais"]
FORMULA = re.compile(r"^[\s]*[=+\-@]")


# --- Cenários ---


@pytest.fixture
def basica(sql, usuario_no_banco):
    """Organização, edição vazia e Organizador: o bastante para autorização e validação."""
    organizacoes = [
        sql(
            "INSERT INTO organizacoes(nome, tipo) VALUES ('Org da exportação', 'EMPRESA')"
            " RETURNING id"
        )[0]["id"]
    ]
    org = organizacoes[0]
    h = sql(
        "INSERT INTO hackathon(nome, status, organizacao_id) VALUES"
        " ('Edição da exportação', 'ATIVO', :o) RETURNING id",
        o=org,
    )[0]["id"]
    organizador = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    sql("UPDATE usuarios SET organizacao_id = :o WHERE id = :u", o=org, u=organizador["id"])

    def outra_organizacao():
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

    limpar_exportacoes(h)
    sql("DELETE FROM hackathon WHERE id = :h", h=h)
    sql("UPDATE usuarios SET organizacao_id = NULL WHERE organizacao_id = ANY(:o)", o=organizacoes)
    sql("DELETE FROM organizacoes WHERE id = ANY(:o)", o=organizacoes)


@pytest.fixture
def edicao(tecnica, sql, usuario_no_banco):
    """Edição de uma organização com 4 equipes, 5 integrantes e as duas fases de avaliação.

    Montada sobre o cenário técnico (projeto final com submissão final e dois avaliadores
    técnicos). Os nomes carregam texto que uma planilha trataria como fórmula, vírgulas, aspas e
    quebras de linha, para o teste ver o arquivo gerado.

    - Alfa (+55 Alfa): HOMOLOGADA, ESTUDANTES, proposta aprovada. Integrantes: o líder (nome
      de fórmula, instituição `@UFPA`, sem comprovante) e um segundo, de nome com vírgula e
      aspas, com comprovante aprovado. c1 e c2 enviaram (9 e 8).
    - Beta: HOMOLOGADA, PROFISSIONAIS, proposta reprovada. c1 enviou (6) e c2 deixou rascunho (3).
    - Zeta: HOMOLOGADA, MISTA, proposta aprovada, sem avaliadores científicos.
    - Gama: AGUARDANDO_HOMOLOGACAO, MISTA, um integrante de conta pendente e comprovante pendente.
    """
    h = tecnica.hackathon_id
    org = sql(
        "INSERT INTO organizacoes(nome, tipo) VALUES ('Org da exportação', 'EMPRESA') RETURNING id"
    )[0]["id"]
    sql("UPDATE hackathon SET organizacao_id = :o WHERE id = :h", o=org, h=h)
    organizador = tecnica.organizador
    cientificos = [usuario_no_banco(papel="COMITE_CIENTIFICO", senha=None) for _ in range(2)]
    # A equipe interna é da organização dona da edição; sem isso o isolamento nega o acesso
    sql(
        "UPDATE usuarios SET organizacao_id = :o WHERE id = ANY(:ids)",
        o=org,
        ids=[u["id"] for u in (organizador, *cientificos, *tecnica.avaliadores)],
    )

    def ajustar(equipe_id, nome, situacao, categoria):
        sql(
            "UPDATE equipes SET nome = :n, situacao = CAST(:s AS situacao_equipe),"
            " categoria = CAST(:c AS categoria_equipe) WHERE id = :e",
            n=nome,
            s=situacao,
            c=categoria,
            e=equipe_id,
        )

    alfa_proposta = tecnica.projeto_id
    alfa = tecnica.equipe_de[alfa_proposta]
    ajustar(alfa, "+55 Alfa", "HOMOLOGADA", "ESTUDANTES")
    sql("UPDATE submissoes SET titulo = '-2+3 proposta' WHERE id = :s", s=alfa_proposta)
    beta_proposta = tecnica.projeto(aprovada=False)
    beta = tecnica.equipe_de[beta_proposta]
    ajustar(beta, "Beta", "HOMOLOGADA", "PROFISSIONAIS")
    zeta_proposta = tecnica.projeto(aprovada=True)
    zeta = tecnica.equipe_de[zeta_proposta]
    ajustar(zeta, "Zeta", "HOMOLOGADA", "MISTA")
    gama = sql(
        "INSERT INTO equipes(hackathon_id, nome, situacao, categoria) VALUES"
        " (:h, 'Gama', 'AGUARDANDO_HOMOLOGACAO', 'MISTA') RETURNING id",
        h=h,
    )[0]["id"]

    # Integrantes e comprovantes
    lider_alfa = tecnica.lider_de[alfa_proposta]
    sql(
        "UPDATE usuarios SET nome = :n, instituicao = '@UFPA', curso = 'Sistemas', periodo = 5"
        " WHERE id = :u",
        n=NOME_PERIGOSO,
        u=lider_alfa["id"],
    )

    def membro(equipe_id, nome, **conta):
        usuario = usuario_no_banco(senha=None, **conta)
        sql("UPDATE usuarios SET nome = :n WHERE id = :u", n=nome, u=usuario["id"])
        sql(
            "INSERT INTO membros_equipe(equipe_id, usuario_id, hackathon_id, funcao)"
            " VALUES (:e, :u, :h, 'DESENVOLVEDOR')",
            e=equipe_id,
            u=usuario["id"],
            h=h,
        )
        return usuario

    def comprovante(usuario, status):
        sql(
            "INSERT INTO comprovantes_vinculo(usuario_id, hackathon_id, arquivo_url, status,"
            " validado_por, validado_em) VALUES (:u, :h,"
            " 'https://exemplo.com/comprovante-secreto.pdf', CAST(:s AS status_comprovante),"
            " CASE WHEN :s <> 'PENDENTE' THEN CAST(:v AS uuid) END,"
            " CASE WHEN :s <> 'PENDENTE' THEN now() END)",
            u=usuario["id"],
            h=h,
            s=status,
            v=organizador["id"],
        )

    segundo_alfa = membro(alfa, NOME_COM_ARESTAS)
    pendente_gama = membro(gama, "Gama Pendente", situacao_conta="PENDENTE")
    comprovante(segundo_alfa, "APROVADO")
    comprovante(pendente_gama, "PENDENTE")

    # Avaliação científica
    c1, c2 = cientificos
    for proposta_id in (alfa_proposta, beta_proposta):
        for avaliador in (c1, c2):
            sql(
                "INSERT INTO designacoes_avaliacao(submissao_id, hackathon_id, avaliador_id)"
                " VALUES (:s, :h, :a)",
                s=proposta_id,
                h=h,
                a=avaliador["id"],
            )

    def avaliar(proposta_id, avaliador, status, nota, recomendacao):
        sql(
            "INSERT INTO avaliacoes(submissao_id, avaliador_id, status, nota, recomendacao,"
            " comentarios, avaliado_em) VALUES (:s, :a, CAST(:st AS status_avaliacao), :n,"
            " CAST(:r AS recomendacao_avaliacao), :c, now())",
            s=proposta_id,
            a=avaliador["id"],
            st=status,
            n=nota,
            r=recomendacao,
            c=COMENTARIO_RESERVADO,
        )

    avaliar(alfa_proposta, c1, "ENVIADA", 9, "APROVACAO")
    avaliar(alfa_proposta, c2, "ENVIADA", 8, "APROVACAO")
    avaliar(beta_proposta, c1, "ENVIADA", 6, "REPROVACAO")
    avaliar(beta_proposta, c2, "RASCUNHO", 3, "REPROVACAO")

    yield SimpleNamespace(
        h=h,
        org=org,
        tecnica=tecnica,
        organizador=organizador,
        cientificos=cientificos,
        alfa=SimpleNamespace(equipe=alfa, proposta=alfa_proposta),
        beta=SimpleNamespace(equipe=beta, proposta=beta_proposta),
        zeta=SimpleNamespace(equipe=zeta, proposta=zeta_proposta),
        gama=gama,
        lider_alfa=lider_alfa,
        sql=sql,
    )

    limpar_exportacoes(h)
    for comando in (
        "DELETE FROM comprovantes_vinculo WHERE hackathon_id = :h",
        "DELETE FROM resultados_projeto_final WHERE hackathon_id = :h",
        "DELETE FROM homologacoes_resultado_final WHERE hackathon_id = :h",
        "DELETE FROM avaliacoes WHERE submissao_id IN"
        " (SELECT id FROM submissoes WHERE hackathon_id = :h)",
        "DELETE FROM designacoes_avaliacao WHERE hackathon_id = :h",
        "DELETE FROM membros_equipe WHERE usuario_id IN"
        " (SELECT id FROM usuarios WHERE email LIKE 'carga\\_%@testes.com')",
        "DELETE FROM usuarios WHERE email LIKE 'carga\\_%@testes.com'",
        "UPDATE hackathon SET organizacao_id = NULL WHERE id = :h",
        "UPDATE usuarios SET organizacao_id = NULL WHERE organizacao_id = :o",
        "DELETE FROM organizacoes WHERE id = :o",
    ):
        sql(comando, h=h, o=org)


def homologar_resultado_final(edicao):
    """Resultado final do cenário: Alfa classificada em 1º, Zeta não aprovada. O parecer fica
    no retrato, para o teste ver que ele não sai no arquivo."""
    sql = edicao.sql
    cientifica = sql("SELECT id FROM homologacoes_resultado WHERE hackathon_id = :h", h=edicao.h)[
        0
    ]["id"]
    homologacao = sql(
        "INSERT INTO homologacoes_resultado_final(hackathon_id, homologacao_cientifica_id,"
        " homologado_por, peso_comite_cientifico, peso_comite_tecnico, divulgar_posicoes,"
        " total_projetos, total_classificados, total_nao_aprovados, total_notificacoes)"
        " VALUES (:h, :c, :o, 40, 60, false, 2, 1, 1, 0) RETURNING id",
        h=edicao.h,
        c=cientifica,
        o=edicao.organizador["id"],
    )[0]["id"]
    parecer = json.dumps([{"parecer": PARECER_DO_RESULTADO, "classificacao": "NAO_APROVADO"}])
    for projeto, equipe_nome, situacao, trilha, posicao in (
        (edicao.alfa, '=SOMA(A1:A9) "Alfa"', "CLASSIFICADO", "IDEIAS_INOVADORAS", 1),
        (edicao.zeta, "Zeta", "NAO_APROVADO", None, None),
    ):
        sql(
            "INSERT INTO resultados_projeto_final(homologacao_id, hackathon_id, submissao_id,"
            " equipe_id, equipe_nome, titulo, tema_titulo, situacao, trilha_codigo, trilha_titulo,"
            " posicao, nota_cientifica, nota_tecnica, nota_final, avaliacoes_tecnicas, pareceres)"
            " VALUES (:hom, :h, :s, :e, :n, 'Projeto', 'Tema',"
            " CAST(:si AS situacao_resultado_final), CAST(:t AS text),"
            " CASE WHEN :t IS NULL THEN NULL ELSE 'Ideias inovadoras' END,"
            " :p, 8.5, 7.25, 7.75, 2, CAST(:pa AS jsonb))",
            hom=homologacao,
            h=edicao.h,
            s=projeto.proposta,
            e=projeto.equipe,
            n=equipe_nome,
            si=situacao,
            t=trilha,
            p=posicao,
            pa=parecer,
        )


# --- Chamadas ---


def url(edicao, arquivo="", **_):
    return f"/admin/hackathons/{edicao.h}/exportacoes" + (f"/{arquivo}" if arquivo else "")


def baixar(client, edicao, arquivo, *, quem=None, hackathon_id=None, **params):
    quem = quem or edicao.organizador
    return client.get(
        f"/admin/hackathons/{hackathon_id or edicao.h}/exportacoes/{arquivo}.csv",
        headers=com_token(quem["id"]),
        params=params,
    )


def ler_csv(resposta) -> tuple[list[str], list[dict]]:
    assert resposta.status_code == 200, resposta.text
    texto = resposta.content.decode("utf-8")
    assert texto.startswith("﻿")
    cabecalho, *dados = csv.reader(io.StringIO(texto[1:], newline=""))
    return cabecalho, [dict(zip(cabecalho, linha, strict=True)) for linha in dados]


def linhas_de(client, edicao, arquivo, **params):
    return ler_csv(baixar(client, edicao, arquivo, **params))[1]


def historico(client, edicao, **params):
    resposta = client.get(
        url(edicao, "historico"), headers=com_token(edicao.organizador["id"]), params=params
    )
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


# --- Formato do arquivo ---


def test_cabecalhos_da_resposta_e_formato_do_arquivo(client, edicao):
    resposta = baixar(client, edicao, "inscritos")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "text/csv; charset=utf-8"
    assert re.fullmatch(
        rf'attachment; filename="inscritos-{edicao.h}-\d{{8}}T\d{{6}}Z\.csv"',
        resposta.headers["content-disposition"],
    )
    assert resposta.headers["cache-control"] == "private, no-store"
    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["x-exportacao-id"]
    corpo = resposta.content
    assert corpo.startswith(b"\xef\xbb\xbf")  # BOM do UTF-8, para o Excel reconhecer os acentos
    assert corpo.endswith(b"\r\n")
    # Cada registro termina em CRLF; a quebra de linha dentro do nome fica entre aspas
    assert corpo.count(b"\r\n") == 1 + 5


def test_catalogo_bate_com_o_cabecalho_de_cada_arquivo(client, edicao):
    resposta = client.get(url(edicao), headers=com_token(edicao.organizador["id"]))

    assert resposta.status_code == 200
    itens = {item["conjunto"]: item for item in resposta.json()["itens"]}
    assert set(itens) == {
        "INSCRITOS",
        "AVALIACOES",
        "RESULTADOS_CIENTIFICOS",
        "RESULTADOS_FINAIS",
    }
    for arquivo in ARQUIVOS:
        item = itens[arquivo.upper().replace("-", "_")]
        assert item["caminho"] == f"exportacoes/{arquivo}.csv"
        cabecalho, _ = ler_csv(baixar(client, edicao, arquivo))
        assert cabecalho == item["colunas"], arquivo
        assert len(set(cabecalho)) == len(cabecalho)
        assert item["descricao"]
    assert itens["INSCRITOS"]["filtros"] == ["situacao_equipe", "categoria", "tipo_integrante"]
    assert itens["AVALIACOES"]["filtros"] == ["fase", "andamento"]


# --- Inscritos ---


def test_inscritos_reconciliam_com_o_banco(client, edicao, sql):
    cabecalho, linhas = ler_csv(baixar(client, edicao, "inscritos"))

    assert cabecalho == [
        "equipe_id",
        "equipe_nome",
        "equipe_categoria",
        "equipe_situacao",
        "integrante_nome",
        "integrante_email",
        "instituicao",
        "curso",
        "periodo",
        "funcao",
        "tipo_integrante",
        "situacao_conta",
        "comprovante_situacao",
        "entrou_em",
    ]
    do_banco = sql("SELECT count(*) AS n FROM membros_equipe WHERE hackathon_id = :h", h=edicao.h)[
        0
    ]["n"]
    assert len(linhas) == do_banco == 5
    por_nome = {linha["integrante_nome"]: linha for linha in linhas}
    # Texto de fórmula sai com apóstrofo; o resto, como está no banco
    lider = por_nome["'" + NOME_PERIGOSO]
    assert lider["equipe_id"] == str(edicao.alfa.equipe)
    assert lider["equipe_nome"] == "'+55 Alfa"
    assert lider["integrante_email"] == edicao.lider_alfa["email"]
    assert lider["instituicao"] == "'@UFPA"
    assert (lider["curso"], lider["periodo"]) == ("Sistemas", "5")
    assert lider["equipe_categoria"] == "ESTUDANTES"
    assert lider["equipe_situacao"] == "HOMOLOGADA"
    assert lider["funcao"] == "LIDER"
    assert lider["comprovante_situacao"] == "SEM_COMPROVANTE"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", lider["entrou_em"])
    # Vírgula, aspas e quebra de linha no nome voltam iguais
    segundo = por_nome[NOME_COM_ARESTAS]
    assert segundo["comprovante_situacao"] == "APROVADO"
    pendente = por_nome["Gama Pendente"]
    assert pendente["situacao_conta"] == "PENDENTE"
    assert pendente["comprovante_situacao"] == "PENDENTE"
    assert pendente["equipe_situacao"] == "AGUARDANDO_HOMOLOGACAO"
    # Ordem: nome da equipe e, dentro dela, id e nome do integrante
    assert [linha["equipe_nome"] for linha in linhas] == [
        "'+55 Alfa",
        "'+55 Alfa",
        "Beta",
        "Gama",
        "Zeta",
    ]


def test_filtros_dos_inscritos(client, edicao):
    todas = {"'+55 Alfa", "Beta", "Gama", "Zeta"}
    casos = [
        ({}, 5),
        ({"situacao_equipe": "HOMOLOGADA"}, 4),
        ({"situacao_equipe": "AGUARDANDO_HOMOLOGACAO"}, 1),
        ({"situacao_equipe": "EM_FORMACAO"}, 0),
        ({"categoria": "MISTA"}, 2),
        ({"categoria": "ESTUDANTES"}, 2),
        ({"tipo_integrante": "ESTUDANTE"}, 5),
        ({"tipo_integrante": "PROFISSIONAL"}, 0),
        ({"situacao_equipe": "HOMOLOGADA", "categoria": "MISTA"}, 1),
    ]
    for filtros, total in casos:
        linhas = linhas_de(client, edicao, "inscritos", **filtros)
        assert len(linhas) == total, filtros
        assert {linha["equipe_nome"] for linha in linhas} <= todas, filtros
        if "categoria" in filtros:
            assert {linha["equipe_categoria"] for linha in linhas} <= {filtros["categoria"]}


def test_inscritos_nao_levam_dados_de_acesso_nem_documentos(client, edicao):
    resposta = baixar(client, edicao, "inscritos")
    texto = resposta.content.decode("utf-8")

    assert "comprovante-secreto" not in texto
    assert "senha" not in texto.lower()
    cabecalho, _ = ler_csv(resposta)
    assert not {"senha_hash", "arquivo_url", "motivo_recusa", "versao_sessao"} & set(cabecalho)


# --- Injeção de fórmulas e escape ---


def test_nenhuma_celula_comeca_como_formula(client, edicao):
    homologar_resultado_final(edicao)
    for arquivo in ARQUIVOS:
        _, linhas = ler_csv(baixar(client, edicao, arquivo))
        assert linhas, arquivo
        for linha in linhas:
            for coluna, valor in linha.items():
                assert not FORMULA.match(valor), (arquivo, coluna, valor)


def test_texto_perigoso_de_cada_conjunto_sai_com_apostrofo(client, edicao):
    homologar_resultado_final(edicao)

    avaliacoes = linhas_de(client, edicao, "avaliacoes", fase="PROPOSTA")
    finais = linhas_de(client, edicao, "resultados-finais")

    assert {linha["titulo"] for linha in avaliacoes} == {"'-2+3 proposta", "Projeto"}
    assert {linha["equipe_nome"] for linha in avaliacoes} == {"'+55 Alfa", "Beta"}
    assert finais[0]["equipe_nome"] == '\'=SOMA(A1:A9) "Alfa"'


# --- Avaliações ---


def test_avaliacoes_sao_somadas_por_proposta_sem_identificar_o_avaliador(client, edicao):
    cabecalho, linhas = ler_csv(baixar(client, edicao, "avaliacoes"))

    assert cabecalho == [
        "fase",
        "submissao_id",
        "equipe_id",
        "equipe_nome",
        "titulo",
        "avaliadores_designados",
        "avaliacoes_enviadas",
        "avaliacoes_em_rascunho",
        "nota_media",
        "recomendacoes_aprovacao",
        "recomendacoes_reprovacao",
        "classificacoes_ideias_inovadoras",
        "classificacoes_produtos_startups",
        "classificacoes_nao_aprovado",
    ]
    assert [(linha["fase"], linha["equipe_nome"]) for linha in linhas] == [
        ("PROPOSTA", "'+55 Alfa"),
        ("PROPOSTA", "Beta"),
        ("PROJETO_FINAL", "'+55 Alfa"),
    ]
    alfa, beta, tecnica_alfa = linhas
    assert alfa["submissao_id"] == str(edicao.alfa.proposta)
    assert (alfa["avaliadores_designados"], alfa["avaliacoes_enviadas"]) == ("2", "2")
    assert (alfa["avaliacoes_em_rascunho"], alfa["nota_media"]) == ("0", "8.50")
    assert (alfa["recomendacoes_aprovacao"], alfa["recomendacoes_reprovacao"]) == ("2", "0")
    # A nota do rascunho (3) não entra na média, e a do avaliador não aparece
    assert (beta["avaliadores_designados"], beta["avaliacoes_enviadas"]) == ("2", "1")
    assert (beta["avaliacoes_em_rascunho"], beta["nota_media"]) == ("1", "6.00")
    assert (beta["recomendacoes_aprovacao"], beta["recomendacoes_reprovacao"]) == ("0", "1")
    # Fase técnica: ninguém avaliou ainda, e as colunas da outra fase ficam vazias
    assert (tecnica_alfa["avaliadores_designados"], tecnica_alfa["avaliacoes_enviadas"]) == (
        "2",
        "0",
    )
    assert tecnica_alfa["nota_media"] == ""
    assert (tecnica_alfa["recomendacoes_aprovacao"], tecnica_alfa["recomendacoes_reprovacao"]) == (
        "",
        "",
    )
    assert alfa["classificacoes_nao_aprovado"] == ""


def test_avaliacao_tecnica_enviada_entra_na_soma(client, edicao, sql):
    t = edicao.tecnica
    assert t.salvar(client).status_code == 200
    assert (
        t.enviar(client, t.completo("IDEIAS_INOVADORAS"), quem=t.avaliadores[1]).status_code == 200
    )
    enviada = sql(
        "SELECT nota_final FROM avaliacoes_tecnicas WHERE hackathon_id = :h AND status = 'ENVIADA'",
        h=edicao.h,
    )[0]

    (linha,) = linhas_de(client, edicao, "avaliacoes", fase="PROJETO_FINAL")

    assert (linha["avaliadores_designados"], linha["avaliacoes_enviadas"]) == ("2", "1")
    assert linha["avaliacoes_em_rascunho"] == "1"
    assert linha["nota_media"] == format(enviada["nota_final"], "f")
    assert linha["classificacoes_ideias_inovadoras"] == "1"
    assert linha["classificacoes_produtos_startups"] == "0"
    assert linha["classificacoes_nao_aprovado"] == "0"
    assert linha["recomendacoes_aprovacao"] == ""


def test_filtros_das_avaliacoes(client, edicao):
    casos = [
        ({}, [("PROPOSTA", "'+55 Alfa"), ("PROPOSTA", "Beta"), ("PROJETO_FINAL", "'+55 Alfa")]),
        ({"fase": "PROPOSTA"}, [("PROPOSTA", "'+55 Alfa"), ("PROPOSTA", "Beta")]),
        ({"fase": "PROJETO_FINAL"}, [("PROJETO_FINAL", "'+55 Alfa")]),
        (
            {"andamento": "CONCLUIDA"},
            [("PROPOSTA", "'+55 Alfa")],
        ),
        (
            {"andamento": "EM_ANDAMENTO"},
            [("PROPOSTA", "Beta"), ("PROJETO_FINAL", "'+55 Alfa")],
        ),
        ({"fase": "PROPOSTA", "andamento": "EM_ANDAMENTO"}, [("PROPOSTA", "Beta")]),
        ({"fase": "PROJETO_FINAL", "andamento": "CONCLUIDA"}, []),
    ]
    for filtros, esperado in casos:
        linhas = linhas_de(client, edicao, "avaliacoes", **filtros)
        assert [(linha["fase"], linha["equipe_nome"]) for linha in linhas] == esperado, filtros


def test_avaliacoes_nao_levam_nota_individual_parecer_nem_avaliador(client, edicao):
    t = edicao.tecnica
    assert t.salvar(client).status_code == 200
    assert t.enviar(client, t.completo(), quem=t.avaliadores[1]).status_code == 200

    resposta = baixar(client, edicao, "avaliacoes")
    texto = resposta.content.decode("utf-8")
    cabecalho, _ = ler_csv(resposta)

    assert COMENTARIO_RESERVADO not in texto
    assert TEXTO_DO_PARECER not in texto
    for avaliador in (*edicao.cientificos, *t.avaliadores):
        assert avaliador["email"] not in texto
        assert str(avaliador["id"]) not in texto
    assert not {"avaliador_id", "avaliador_nome", "nota", "parecer", "comentarios"} & set(cabecalho)


# --- Resultados ---


def test_resultados_cientificos_reconciliam_com_o_banco(client, edicao, sql):
    cabecalho, linhas = ler_csv(baixar(client, edicao, "resultados-cientificos"))

    assert cabecalho == [
        "classificacao",
        "equipe_id",
        "equipe_nome",
        "submissao_id",
        "titulo",
        "tema_titulo",
        "nota_media",
        "avaliacoes",
        "recomendacoes_aprovacao",
        "recomendacoes_reprovacao",
        "aprovada",
    ]
    do_banco = sql(
        "SELECT classificacao, submissao_id, nota_media, aprovada FROM resultados_proposta"
        " WHERE hackathon_id = :h ORDER BY classificacao",
        h=edicao.h,
    )
    assert [linha["classificacao"] for linha in linhas] == ["1", "2", "3"]
    assert [linha["submissao_id"] for linha in linhas] == [str(r["submissao_id"]) for r in do_banco]
    assert [linha["nota_media"] for linha in linhas] == [
        format(r["nota_media"], "f") for r in do_banco
    ]
    assert [linha["aprovada"] for linha in linhas] == ["SIM", "NAO", "SIM"]
    aprovadas = linhas_de(client, edicao, "resultados-cientificos", aprovada="true")
    reprovadas = linhas_de(client, edicao, "resultados-cientificos", aprovada="false")
    assert [linha["classificacao"] for linha in aprovadas] == ["1", "3"]
    assert [linha["classificacao"] for linha in reprovadas] == ["2"]


def test_resultados_finais_com_posicao_sem_parecer(client, edicao):
    homologar_resultado_final(edicao)

    resposta = baixar(client, edicao, "resultados-finais")
    cabecalho, linhas = ler_csv(resposta)

    assert cabecalho == [
        "situacao",
        "trilha_codigo",
        "trilha_titulo",
        "posicao",
        "equipe_id",
        "equipe_nome",
        "submissao_id",
        "titulo",
        "tema_titulo",
        "nota_cientifica",
        "nota_tecnica",
        "nota_final",
        "avaliacoes_tecnicas",
    ]
    classificado, nao_aprovado = linhas
    assert classificado["situacao"] == "CLASSIFICADO"
    assert (classificado["trilha_codigo"], classificado["posicao"]) == ("IDEIAS_INOVADORAS", "1")
    assert classificado["trilha_titulo"] == "Ideias inovadoras"
    assert (classificado["nota_cientifica"], classificado["nota_tecnica"]) == ("8.50", "7.25")
    assert (classificado["nota_final"], classificado["avaliacoes_tecnicas"]) == ("7.75", "2")
    assert nao_aprovado["situacao"] == "NAO_APROVADO"
    assert (nao_aprovado["trilha_codigo"], nao_aprovado["posicao"]) == ("", "")
    assert PARECER_DO_RESULTADO not in resposta.content.decode("utf-8")
    assert [
        linha["situacao"]
        for linha in linhas_de(client, edicao, "resultados-finais", situacao="NAO_APROVADO")
    ] == ["NAO_APROVADO"]
    assert (
        len(linhas_de(client, edicao, "resultados-finais", trilha_codigo="IDEIAS_INOVADORAS")) == 1
    )
    assert linhas_de(client, edicao, "resultados-finais", trilha_codigo="OUTRA") == []


def test_antes_da_homologacao_o_arquivo_sai_so_com_o_cabecalho(client, basica):
    for arquivo in ARQUIVOS:
        resposta = baixar(client, basica, arquivo)
        cabecalho, linhas = ler_csv(resposta)
        assert cabecalho and linhas == [], arquivo
        assert resposta.content.count(b"\r\n") == 1, arquivo

    registros = historico(client, basica)["itens"]
    assert len(registros) == 4
    assert {r["total_linhas"] for r in registros} == {0}
    assert all(r["concluida"] for r in registros)


# --- Registro das exportações ---


def test_cada_exportacao_fica_registrada_com_filtros_e_total(client, edicao):
    primeira = baixar(client, edicao, "inscritos", situacao_equipe="HOMOLOGADA", categoria="MISTA")
    segunda = baixar(client, edicao, "avaliacoes")

    corpo = historico(client, edicao)

    assert corpo["total"] == 2
    recente, antiga = corpo["itens"]
    assert recente["id"] == segunda.headers["x-exportacao-id"]
    assert antiga["id"] == primeira.headers["x-exportacao-id"]
    assert antiga == {
        "id": primeira.headers["x-exportacao-id"],
        "conjunto": "INSCRITOS",
        "filtros": {"situacao_equipe": "HOMOLOGADA", "categoria": "MISTA"},
        "usuario_id": str(edicao.organizador["id"]),
        "usuario_nome": edicao.organizador.get("nome"),
        "iniciada_em": antiga["iniciada_em"],
        "concluida_em": antiga["concluida_em"],
        "total_linhas": 1,
        "concluida": True,
    }
    assert antiga["iniciada_em"] <= antiga["concluida_em"]
    assert recente["filtros"] == {}
    assert recente["total_linhas"] == 3
    # Filtros, paginação e o registro não guardam dados exportados
    assert [r["conjunto"] for r in historico(client, edicao, conjunto="AVALIACOES")["itens"]] == [
        "AVALIACOES"
    ]
    pagina = historico(client, edicao, limite=1, deslocamento=1)
    assert (pagina["total"], [r["id"] for r in pagina["itens"]]) == (2, [antiga["id"]])
    texto = json.dumps(corpo, ensure_ascii=False)
    assert "evil.example" not in texto and edicao.lider_alfa["email"] not in texto


def test_exportacao_que_falha_antes_do_arquivo_fica_incompleta(client, edicao, monkeypatch):
    class Quebrado(EscritorCsv):
        def linhas(self, linhas):
            raise RuntimeError("falha ao montar o CSV")

    monkeypatch.setattr(servico, "EscritorCsv", Quebrado)

    with pytest.raises(RuntimeError):
        baixar(client, edicao, "inscritos")

    (registro,) = historico(client, edicao)["itens"]
    assert registro["concluida"] is False
    assert (registro["concluida_em"], registro["total_linhas"]) == (None, None)


def test_exportacao_interrompida_no_meio_fica_incompleta(client, edicao, monkeypatch):
    monkeypatch.setattr(servico, "TAMANHO_DO_LOTE", 1)

    class QuebraNoSegundoLote(EscritorCsv):
        chamadas = 0

        def linhas(self, linhas):
            QuebraNoSegundoLote.chamadas += 1
            if QuebraNoSegundoLote.chamadas == 3:  # 1: cabeçalho, 2: primeiro lote
                raise RuntimeError("conexão perdida")
            return super().linhas(linhas)

    monkeypatch.setattr(servico, "EscritorCsv", QuebraNoSegundoLote)

    with pytest.raises(RuntimeError):
        baixar(client, edicao, "inscritos")

    (registro,) = historico(client, edicao)["itens"]
    assert registro["concluida"] is False
    assert registro["total_linhas"] is None


def test_registro_so_aceita_o_fechamento_e_nunca_a_remocao(client, edicao, sql):
    def registrar(conjunto, *, fechada):
        return sql(
            "INSERT INTO exportacoes_csv(hackathon_id, usuario_id, conjunto, concluida_em,"
            " total_linhas) VALUES (:h, :u, CAST(:c AS conjunto_exportacao),"
            " CASE WHEN :f THEN now() END, CASE WHEN :f THEN 3 END) RETURNING id",
            h=edicao.h,
            u=edicao.organizador["id"],
            c=conjunto,
            f=fechada,
        )[0]["id"]

    concluida = registrar("INSCRITOS", fechada=True)
    aberta = registrar("AVALIACOES", fechada=False)

    proibidos = [
        # Nada se apaga
        ("DELETE FROM exportacoes_csv WHERE id = :i", concluida),
        ("DELETE FROM exportacoes_csv WHERE id = :i", aberta),
        # Depois de fechada, nada muda
        ("UPDATE exportacoes_csv SET total_linhas = 99 WHERE id = :i", concluida),
        ("UPDATE exportacoes_csv SET concluida_em = now() WHERE id = :i", concluida),
        # Aberta ou fechada, só o fechamento é aceito: os demais campos não mudam
        ("UPDATE exportacoes_csv SET filtros = '{\"a\": 1}' WHERE id = :i", aberta),
        ("UPDATE exportacoes_csv SET conjunto = 'INSCRITOS' WHERE id = :i", aberta),
        ("UPDATE exportacoes_csv SET iniciada_em = now() WHERE id = :i", aberta),
        # Fechamento incompleto ou com total inválido
        ("UPDATE exportacoes_csv SET concluida_em = now() WHERE id = :i", aberta),
        ("UPDATE exportacoes_csv SET total_linhas = 1 WHERE id = :i", aberta),
        (
            "UPDATE exportacoes_csv SET concluida_em = now(), total_linhas = -1 WHERE id = :i",
            aberta,
        ),
    ]
    for comando, id_ in proibidos:
        with pytest.raises(DBAPIError):
            sql(comando, i=id_)

    # O único caminho aberto: fechar uma vez, com o total
    sql("UPDATE exportacoes_csv SET concluida_em = now(), total_linhas = 7 WHERE id = :i", i=aberta)
    with pytest.raises(DBAPIError):
        sql("UPDATE exportacoes_csv SET total_linhas = 8 WHERE id = :i", i=aberta)


# --- Fluxo contínuo ---


def trechos_do_fluxo(monkeypatch, edicao, conjunto, filtro) -> list[bytes]:
    """Os trechos que o serviço entrega, um a um. O TestClient junta o corpo inteiro antes de
    devolvê-lo, então o fluxo é lido direto do serviço, com um banco próprio deste laço de
    eventos (o pool da API pertence ao laço do cliente de teste)."""

    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        sessoes = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        monkeypatch.setattr(servico, "async_session", sessoes)
        try:
            async with sessoes() as db:
                usuario = await db.get(Usuario, edicao.organizador["id"])
                pronta = await servico.exportar(db, usuario, edicao.h, conjunto, filtro)
                return [trecho async for trecho in pronta.conteudo]
        finally:
            await engine.dispose()

    return asyncio.run(main())


def test_arquivo_sai_em_varios_trechos_e_igual_ao_de_uma_so_vez(client, edicao, monkeypatch):
    inteiro = baixar(client, edicao, "inscritos").content
    monkeypatch.setattr(servico, "TAMANHO_DO_LOTE", 2)

    trechos = trechos_do_fluxo(monkeypatch, edicao, ConjuntoExportacao.INSCRITOS, FiltroInscritos())

    # 5 linhas em lotes de 2, com o cabeçalho no primeiro trecho e nenhum trecho vazio
    assert len(trechos) == 3
    assert all(trechos)
    assert trechos[0].startswith(b"\xef\xbb\xbf")
    assert b"".join(trechos) == inteiro
    # As duas exportações ficaram registradas e fechadas
    assert [r["concluida"] for r in historico(client, edicao)["itens"]] == [True, True]


def test_volume_grande_sai_em_lotes_sem_perder_linhas(client, edicao, sql, monkeypatch):
    sql(
        "INSERT INTO usuarios(email, papel, nome) SELECT 'carga_' || g || '@testes.com',"
        " 'PARTICIPANTE', 'Pessoa ' || g FROM generate_series(1, 1300) g"
    )
    sql(
        "INSERT INTO membros_equipe(equipe_id, usuario_id, hackathon_id, funcao)"
        " SELECT :e, id, :h, 'DESENVOLVEDOR' FROM usuarios WHERE email LIKE 'carga\\_%@testes.com'",
        e=edicao.gama,
        h=edicao.h,
    )

    trechos = trechos_do_fluxo(monkeypatch, edicao, ConjuntoExportacao.INSCRITOS, FiltroInscritos())

    assert len(trechos) == 3  # lotes de 500: 1.305 linhas
    texto = b"".join(trechos).decode("utf-8")
    assert len(list(csv.reader(io.StringIO(texto[1:], newline="")))) == 1 + 1305
    (registro,) = historico(client, edicao)["itens"]
    assert (registro["total_linhas"], registro["concluida"]) == (1305, True)


# --- Autorização e validação ---


def test_sem_token_responde_401(client, basica):
    for caminho in ["", "/historico", *(f"/{a}.csv" for a in ARQUIVOS)]:
        resposta = client.get(f"/admin/hackathons/{basica.h}/exportacoes{caminho}")
        assert resposta.status_code == 401, caminho


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "COMITE_CIENTIFICO", "COMITE_TECNICO", "MENTOR"])
def test_perfis_sem_permissao_respondem_403_e_nao_registram(
    client, basica, usuario_no_banco, papel
):
    quem = usuario_no_banco(papel=papel, senha=None)
    basica.sql(
        "UPDATE usuarios SET organizacao_id = :o, mentor_perfil_concluido_em = now(),"
        " mentor_ativado_em = now() WHERE id = :u",
        o=basica.org,
        u=quem["id"],
    )

    for arquivo in ARQUIVOS:
        assert baixar(client, basica, arquivo, quem=quem).status_code == 403, arquivo
    for caminho in ("", "/historico"):
        resposta = client.get(
            f"/admin/hackathons/{basica.h}/exportacoes{caminho}", headers=com_token(quem["id"])
        )
        assert resposta.status_code == 403, caminho
    assert historico(client, basica)["total"] == 0


def test_organizador_de_outra_organizacao_responde_403(client, basica):
    intruso = basica.outra_organizacao()

    for arquivo in ARQUIVOS:
        resposta = baixar(client, basica, arquivo, quem=intruso)
        assert resposta.status_code == 403, arquivo
        assert resposta.json()["detail"] == "Este hackathon pertence a outra organização."
    assert historico(client, basica)["total"] == 0


def test_dev_exporta_e_fica_registrado(client, basica, usuario_no_banco):
    dev = usuario_no_banco(papel="DEV", senha=None)

    assert baixar(client, basica, "inscritos", quem=dev).status_code == 200

    (registro,) = historico(client, basica)["itens"]
    assert registro["usuario_id"] == str(dev["id"])


def test_edicao_inexistente_responde_404_e_nao_registra(client, basica, sql):
    inexistente = uuid4()

    for arquivo in ARQUIVOS:
        resposta = baixar(client, basica, arquivo, hackathon_id=inexistente)
        assert resposta.status_code == 404, arquivo
        assert resposta.json()["detail"] == "Hackathon não encontrado."
    for caminho in ("", "/historico"):
        resposta = client.get(
            f"/admin/hackathons/{inexistente}/exportacoes{caminho}",
            headers=com_token(basica.organizador["id"]),
        )
        assert resposta.status_code == 404, caminho
    assert (
        sql("SELECT count(*) AS n FROM exportacoes_csv WHERE hackathon_id = :h", h=inexistente)[0][
            "n"
        ]
        == 0
    )


@pytest.mark.parametrize(
    ("arquivo", "params"),
    [
        ("inscritos", {"situacao_equipe": "INEXISTENTE"}),
        ("inscritos", {"categoria": "INEXISTENTE"}),
        ("inscritos", {"tipo_integrante": "INEXISTENTE"}),
        ("avaliacoes", {"fase": "INEXISTENTE"}),
        ("avaliacoes", {"andamento": "SEM_AVALIADORES"}),
        ("resultados-cientificos", {"aprovada": "talvez"}),
        ("resultados-finais", {"situacao": "INEXISTENTE"}),
        ("resultados-finais", {"trilha_codigo": "x" * 101}),
    ],
)
def test_filtro_invalido_responde_422_e_nao_registra(client, basica, arquivo, params):
    assert baixar(client, basica, arquivo, **params).status_code == 422
    assert historico(client, basica)["total"] == 0


@pytest.mark.parametrize(
    "params",
    [{"limite": 0}, {"limite": 101}, {"deslocamento": -1}, {"conjunto": "INEXISTENTE"}],
)
def test_historico_com_filtro_invalido_responde_422(client, basica, params):
    resposta = client.get(
        url(basica, "historico"), headers=com_token(basica.organizador["id"]), params=params
    )

    assert resposta.status_code == 422


def test_exportar_e_somente_leitura(client, basica):
    for caminho in ["", "/historico", *(f"/{a}.csv" for a in ARQUIVOS)]:
        resposta = client.post(
            f"/admin/hackathons/{basica.h}/exportacoes{caminho}",
            headers=com_token(basica.organizador["id"]),
            json={},
        )
        assert resposta.status_code == 405, caminho
