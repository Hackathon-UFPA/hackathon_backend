"""BE-S7-10 (RNF18, RNF11, RNF12; RF31, RF52, RF59): trilha imutável dos fluxos críticos.

Cada fluxo é exercitado pela API e o evento é conferido no banco. Os cenários são os dos testes de
cada módulo. A trilha não aceita exclusão, então os eventos ficam no banco de testes: por isso toda
conferência filtra pela edição ou pelo registro criado no próprio teste."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.const.auditoria import (
    CAMPOS_PERMITIDOS,
    FLUXO_DA_ACAO,
    AcaoAuditoria,
    ReferenciaAuditoria,
)
from app.const.config import settings
from app.const.enums import FluxoAuditoria, PapelUsuario, SituacaoEquipe
from app.services import auditoria
from tests.conftest import limpar_exportacoes
from tests.test_atribuicoes_mentor import atribuir, s, substituir
from tests.test_atribuicoes_mentor import url as url_mentoria
from tests.test_avaliacao_cientifica import cientifica
from tests.test_avaliacao_designacoes import avaliacao
from tests.test_avaliacao_tecnica import tecnica
from tests.test_convites import cenario, com_token
from tests.test_designacao_projetos_finais import tecnico
from tests.test_equipes_categoria import cat
from tests.test_hackathons_admin import hackathons
from tests.test_inscricao import inscricao
from tests.test_membros_equipe import membros
from tests.test_mentores import ativar, criar_mentor, gestor, termos_mentor
from tests.test_nota_final import tecnicas
from tests.test_painel_admin import basica
from tests.test_publicacao_resultados import pronta, publicacao
from tests.test_submissao_final import calendario
from tests.test_versionamento_proposta import versoes
from tests.test_versoes_submissao_final import enviar as enviar_final
from tests.test_versoes_submissao_final import final

# fixtures reaproveitadas dos testes de cada módulo
__all__ = [
    "avaliacao",
    "basica",
    "calendario",
    "cat",
    "cenario",
    "cientifica",
    "criar_mentor",
    "final",
    "gestor",
    "hackathons",
    "inscricao",
    "membros",
    "pronta",
    "publicacao",
    "s",
    "tecnica",
    "tecnicas",
    "tecnico",
    "termos_mentor",
    "versoes",
]

ROTA = "/admin/auditoria"
# Nada disto pode aparecer como campo da trilha, em nenhum nível
CAMPOS_SECRETOS = {
    "senha",
    "senha_hash",
    "token",
    "token_hash",
    "email",
    "nota",
    "nota_media",
    "nota_final",
    "notas",
    "parecer",
    "comentarios",
    "recomendacao",
    "classificacao",
    "motivo",
    "observacao",
    "titulo",
    "descricao",
    "bases_dados",
    "busca",
    "relatorio_pdf",
    "repositorio_url",
}


@pytest.fixture
def eventos(sql):
    """Eventos de uma edição ou de um registro, na ordem em que foram gravados."""

    def buscar(hackathon_id=None, *, referencia_id=None, acao=None):
        linhas = sql(
            "SELECT * FROM eventos_auditoria"
            " WHERE (CAST(:h AS uuid) IS NULL OR hackathon_id = :h)"
            " AND (CAST(:r AS uuid) IS NULL OR referencia_id = :r)"
            " AND (CAST(:a AS text) IS NULL OR acao = :a) ORDER BY sequencia",
            h=UUID(str(hackathon_id)) if hackathon_id else None,
            r=UUID(str(referencia_id)) if referencia_id else None,
            a=acao,
        )
        assert hackathon_id or referencia_id
        return linhas

    return buscar


def acoes(linhas) -> list[str]:
    return [e["acao"] for e in linhas]


def chaves(valor) -> set[str]:
    if isinstance(valor, dict):
        return set(valor) | {c for v in valor.values() for c in chaves(v)}
    if isinstance(valor, list):
        return {c for v in valor for c in chaves(v)}
    return set()


def conferir(evento, acao, ator, referencia, referencia_id):
    """O que todo evento tem: autor e perfil, ação, fluxo, registro e data em UTC."""
    assert evento["acao"] == acao
    assert evento["fluxo"] == FLUXO_DA_ACAO[AcaoAuditoria(acao)]
    assert evento["ator_id"] == (ator["id"] if ator else None)
    assert (evento["ator_papel"] is None) == (ator is None)
    assert (evento["referencia_tipo"], str(evento["referencia_id"])) == (
        referencia,
        str(referencia_id),
    )
    agora = datetime.now(UTC).replace(tzinfo=None)
    assert abs(agora - evento["ocorrido_em"]) < timedelta(minutes=5)
    assert not (chaves(evento["antes"]) | chaves(evento["depois"])) & CAMPOS_SECRETOS


def ok(resposta, *codigos):
    assert resposta.status_code in (codigos or (200, 201, 204)), resposta.text
    return resposta


# --- Regras da trilha (sem banco) ---


@pytest.mark.unit
def test_toda_acao_tem_fluxo_e_toda_referencia_tem_campos():
    assert set(FLUXO_DA_ACAO) == set(AcaoAuditoria)
    assert set(FLUXO_DA_ACAO.values()) == set(FluxoAuditoria)
    assert set(CAMPOS_PERMITIDOS) == set(ReferenciaAuditoria)


@pytest.mark.unit
def test_nenhum_campo_permitido_e_secreto():
    assert not set().union(*CAMPOS_PERMITIDOS.values()) & CAMPOS_SECRETOS


class SessaoFalsa:
    def __init__(self):
        self.eventos = []

    def add(self, evento):
        self.eventos.append(evento)


def _registrar(db, **valores):
    ator = SimpleNamespace(id=uuid4(), papel=PapelUsuario.PARTICIPANTE)
    return auditoria.registrar(
        db,
        acao=AcaoAuditoria.EQUIPE_ALTERADA,
        ator=ator,
        referencia=ReferenciaAuditoria.EQUIPE,
        referencia_id=uuid4(),
        **valores,
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "valores",
    [
        {"depois": {"senha_hash": "x"}},
        {"antes": {"nome": "A", "email": "a@b.c"}},
        {"depois": {"integrantes": [{"usuario_id": "1", "email": "a@b.c"}]}},
    ],
)
def test_campo_fora_da_lista_e_recusado_em_qualquer_nivel(valores):
    db = SessaoFalsa()
    with pytest.raises(auditoria.CampoNaoAuditavel):
        _registrar(db, **valores)
    assert db.eventos == []


@pytest.mark.unit
def test_alteracao_grava_so_o_que_mudou_e_nada_quando_nao_mudou():
    db = SessaoFalsa()
    comum = {
        "acao": AcaoAuditoria.EQUIPE_ALTERADA,
        "ator": None,
        "referencia": ReferenciaAuditoria.EQUIPE,
        "referencia_id": uuid4(),
    }
    antes = {"nome": "A", "situacao": SituacaoEquipe.HOMOLOGADA}
    assert auditoria.registrar_alteracao(db, antes=antes, depois=dict(antes), **comum) is False
    assert db.eventos == []
    assert auditoria.registrar_alteracao(db, antes=antes, depois={**antes, "nome": "B"}, **comum)
    (evento,) = db.eventos
    assert (evento.antes, evento.depois) == ({"nome": "A"}, {"nome": "B"})


# --- Equipes ---


def test_equipe_criada_renomeada_e_com_composicao_alterada(client, cat, eventos):
    ana, bia = cat.indicado("Ana"), cat.indicado("Bia")
    equipe = cat.criar_ok(client, categoria="ESTUDANTES", integrantes=[ana, bia])
    url = f"/equipes/{equipe['id']}"
    auth = com_token(cat.criador["id"])
    ok(client.patch(url, json={"nome": "Equipe renomeada"}, headers=auth))
    # O mesmo nome de novo não muda nada: não vira evento
    ok(client.patch(url, json={"nome": "Equipe renomeada"}, headers=auth))
    ok(
        cat.substituir(
            client, equipe["id"], categoria="ESTUDANTES", integrantes=[ana, cat.indicado("Caio")]
        )
    )

    criada, renomeada, composicao = eventos(referencia_id=equipe["id"])
    conferir(criada, "EQUIPE_CRIADA", cat.criador, "EQUIPE", equipe["id"])
    assert criada["antes"] is None
    assert criada["depois"]["nome"] == equipe["nome"]
    assert criada["depois"]["convites_enviados"] == 2
    conferir(renomeada, "EQUIPE_ALTERADA", cat.criador, "EQUIPE", equipe["id"])
    assert renomeada["antes"] == {"nome": equipe["nome"]}
    assert renomeada["depois"] == {"nome": "Equipe renomeada"}
    conferir(composicao, "COMPOSICAO_ALTERADA", cat.criador, "EQUIPE", equipe["id"])
    assert composicao["depois"]["convites_enviados"] == 1
    assert composicao["depois"]["convites_cancelados"] == 1
    # Convidado é identificado por nome e e-mail: nenhum dos dois vai para a trilha
    gravado = json.dumps([dict(e) for e in eventos(referencia_id=equipe["id"])], default=str)
    for pessoa in (ana, bia):
        assert pessoa["email"] not in gravado and pessoa["nome"] not in gravado


def test_entrada_mudanca_e_saida_de_integrante(client, membros, eventos):
    ok(membros.requisitar(client, "patch", dados={"funcao": "DESIGNER"}))
    ok(membros.requisitar(client, "patch", dados={"funcao": "DESIGNER"}))
    ok(membros.requisitar(client, "delete"))

    entrou, mudou, saiu = eventos(referencia_id=membros.equipe_id)
    integrante = str(membros.integrante["id"])
    conferir(entrou, "MEMBRO_ADICIONADO", membros.integrante, "EQUIPE", membros.equipe_id)
    assert entrou["depois"]["usuario_id"] == integrante
    conferir(mudou, "MEMBRO_ALTERADO", membros.lider, "EQUIPE", membros.equipe_id)
    assert mudou["antes"] == {"funcao": None}
    assert mudou["depois"] == {"usuario_id": integrante, "funcao": "DESIGNER"}
    conferir(saiu, "MEMBRO_REMOVIDO", membros.lider, "EQUIPE", membros.equipe_id)
    assert (saiu["antes"]["usuario_id"], saiu["depois"]) == (integrante, None)


def test_inscricao_concluida_e_homologacao_automatica_sem_autor(client, inscricao, eventos):
    inscricao.montar(client, vinculos=True)
    protocolo = ok(inscricao.concluir(client)).json()["protocolo"]["numero"]

    concluida, homologada = eventos(referencia_id=inscricao.equipe_id)[-2:]
    conferir(concluida, "INSCRICAO_CONCLUIDA", inscricao.lider, "EQUIPE", inscricao.equipe_id)
    assert concluida["antes"] == {"situacao": "EM_FORMACAO"}
    assert concluida["depois"]["protocolo"] == protocolo
    conferir(homologada, "EQUIPE_HOMOLOGADA", None, "EQUIPE", inscricao.equipe_id)
    assert homologada["antes"] == {"situacao": "AGUARDANDO_HOMOLOGACAO"}
    assert homologada["depois"] == {"situacao": "HOMOLOGADA"}


# --- Proposta e submissão final ---


def test_envio_e_reenvio_da_proposta(client, versoes, eventos):
    enviada = versoes.enviada(client)
    reenviada = ok(versoes.reenviar(client)).json()

    primeira, segunda = eventos(versoes.hackathon_id)
    proposta_id = primeira["referencia_id"]
    conferir(primeira, "PROPOSTA_ENVIADA", versoes.lider, "PROPOSTA", proposta_id)
    assert primeira["antes"] is None
    assert primeira["depois"] == {
        "equipe_id": str(versoes.equipe_id),
        "versao": 1,
        "protocolo": enviada["protocolo"]["numero"],
    }
    conferir(segunda, "PROPOSTA_REENVIADA", versoes.lider, "PROPOSTA", proposta_id)
    assert segunda["antes"] == {"versao": 1}
    assert segunda["depois"]["versao"] == 2
    assert segunda["depois"]["protocolo"] == reenviada["protocolo"]["numero"]
    # Diz quais campos mudaram, sem repetir o conteúdo
    assert {"titulo", "tema_id"} <= set(segunda["depois"]["campos_alterados"])
    assert reenviada["titulo"] not in json.dumps(segunda["depois"], ensure_ascii=False)


def test_rascunho_nao_gera_evento(client, versoes, eventos):
    versoes.preparar(client)
    assert eventos(versoes.hackathon_id) == []


def test_submissao_final_e_nova_versao(client, final, s, eventos):
    ok(enviar_final(client, final, chave="primeiro"))
    ok(enviar_final(client, final, reenvio=True, chave="segundo"))
    # Repetição idempotente devolve a mesma versão e não é outro envio
    ok(enviar_final(client, final, reenvio=True, chave="segundo"))

    primeira, segunda = eventos(s.h, acao="SUBMISSAO_FINAL_ENVIADA")
    conferir(
        primeira, "SUBMISSAO_FINAL_ENVIADA", final.lider, "PROPOSTA", primeira["referencia_id"]
    )
    assert (primeira["antes"], primeira["depois"]["versao"]) == (None, 1)
    assert (segunda["antes"], segunda["depois"]["versao"]) == ({"versao": 1}, 2)


# --- Avaliações ---


def test_quantidade_distribuicao_e_redistribuicao_cientifica(client, avaliacao, eventos):
    (proposta,) = avaliacao.pronto(1, 4, 2)
    url = f"/admin/hackathons/{avaliacao.hackathon_id}/avaliacao/configuracao"
    auth = com_token(avaliacao.organizador["id"])
    for _ in range(2):
        ok(client.patch(url, json={"avaliadores_por_proposta": 3}, headers=auth))
    ok(avaliacao.distribuir(client))
    ok(avaliacao.distribuir(client))  # já distribuída: nada de novo
    atuais = avaliacao.avaliadores_da(proposta)
    (fora,) = [a for a in avaliacao.avaliadores if a["id"] not in atuais]
    novos = [fora["id"], *sorted(atuais)[:2]]
    ok(avaliacao.redistribuir(client, proposta, novos))

    configurada, distribuida, redistribuida = eventos(avaliacao.hackathon_id)
    h, organizador = avaliacao.hackathon_id, avaliacao.organizador
    conferir(configurada, "EDICAO_ALTERADA", organizador, "EDICAO", h)
    assert configurada["antes"] == {"avaliadores_por_proposta": 2}
    assert configurada["depois"] == {"avaliadores_por_proposta": 3}
    conferir(distribuida, "AVALIADORES_DISTRIBUIDOS", organizador, "EDICAO", h)
    assert distribuida["depois"]["fase"] == "PROPOSTA"
    assert {d["avaliador_id"] for d in distribuida["depois"]["designacoes"]} == {
        str(a) for a in atuais
    }
    conferir(redistribuida, "AVALIADORES_REDISTRIBUIDOS", organizador, "PROPOSTA", proposta)
    assert set(redistribuida["antes"]["avaliador_ids"]) == {str(a) for a in atuais}
    assert set(redistribuida["depois"]["avaliador_ids"]) == {str(a) for a in novos}


def test_avaliacao_cientifica_so_registra_o_envio_e_sem_nota_nem_parecer(
    client, cientifica, eventos
):
    dados = cientifica.completo()
    ok(cientifica.salvar(client, dados))
    assert eventos(cientifica.hackathon_id) == []
    ok(cientifica.enviar(client, dados))
    assert cientifica.enviar(client, dados).status_code == 409

    (evento,) = eventos(cientifica.hackathon_id)
    (registro,) = cientifica.registros()
    conferir(evento, "AVALIACAO_ENVIADA", cientifica.autor, "AVALIACAO", registro["id"])
    assert evento["depois"] == {
        "fase": "PROPOSTA",
        "submissao_id": str(cientifica.proposta_id),
        "status": "ENVIADA",
    }


def test_avaliacao_tecnica_conflito_e_substituicao(client, tecnica, sql, eventos):
    autor, colega, substituto = tecnica.avaliadores
    ok(tecnica.enviar(client, tecnica.completo(), quem=colega))
    sql("UPDATE usuarios SET ativo = false WHERE id = :u", u=autor["id"])
    ok(tecnica.substituir(client, autor, substituto))
    outro = tecnica.avaliador()
    ok(tecnica.conflito(client, tecnica.projeto_id, outro, motivo="Parente do líder"))

    enviada, substituida, conflito = eventos(tecnica.hackathon_id)
    conferir(enviada, "AVALIACAO_ENVIADA", colega, "AVALIACAO", tecnica.registros()[0]["id"])
    assert enviada["depois"]["fase"] == "PROJETO_FINAL"
    organizador = tecnica.organizador
    conferir(substituida, "AVALIADOR_SUBSTITUIDO", organizador, "PROPOSTA", tecnica.projeto_id)
    assert substituida["antes"] == {"avaliador_ids": [str(autor["id"])]}
    assert substituida["depois"]["avaliador_ids"] == [str(substituto["id"])]
    equipe = tecnica.equipe_de[tecnica.projeto_id]
    conferir(conflito, "CONFLITO_REGISTRADO", organizador, "EQUIPE", equipe)
    # O motivo é texto livre e pode ser pessoal: fica só no registro do conflito
    assert conflito["depois"] == {"avaliador_id": str(outro["id"])}


def test_quantidade_distribuicao_e_redistribuicao_tecnica(client, tecnico, eventos):
    (projeto,) = tecnico.pronto(1, 4, 2)
    h, organizador = tecnico.hackathon_id, tecnico.organizador
    url = f"/admin/hackathons/{h}/avaliacao-tecnica/configuracao"
    corpo = {"avaliadores_por_projeto_final": 3}
    ok(client.patch(url, json=corpo, headers=com_token(organizador["id"])))
    ok(tecnico.distribuir(client))
    ok(tecnico.distribuir(client))
    atuais = tecnico.avaliadores_do(projeto)
    (fora,) = [a for a in tecnico.avaliadores if a["id"] not in atuais]
    ok(tecnico.redistribuir(client, projeto, [fora["id"], *sorted(atuais)[:2]]))

    configurada, distribuida, redistribuida = eventos(h)
    conferir(configurada, "EDICAO_ALTERADA", organizador, "EDICAO", h)
    assert configurada["depois"] == {"avaliadores_por_projeto_final": 3}
    conferir(distribuida, "AVALIADORES_DISTRIBUIDOS", organizador, "EDICAO", h)
    assert distribuida["depois"]["fase"] == "PROJETO_FINAL"
    assert len(distribuida["depois"]["designacoes"]) == 3
    conferir(redistribuida, "AVALIADORES_REDISTRIBUIDOS", organizador, "PROPOSTA", projeto)
    assert str(fora["id"]) in redistribuida["depois"]["avaliador_ids"]


# --- Resultados e premiação ---


def test_resultados_premiacao_e_publicacao(client, pronta, eventos):
    ok(pronta.publicar(client))

    linhas = eventos(pronta.hackathon_id)
    assert acoes(linhas) == [
        "PESOS_ALTERADOS",
        "RESULTADO_CIENTIFICO_HOMOLOGADO",
        "RESULTADO_FINAL_HOMOLOGADO",
        "FINALISTAS_SELECIONADOS",
        "PREMIO_CRIADO",
        "PREMIO_CRIADO",
        "PREMIO_ATRIBUIDO",
        "PREMIO_ATRIBUIDO",
        "PREMIACAO_APROVADA",
        "RESULTADOS_PUBLICADOS",
    ]
    for evento in linhas:
        conferir(
            evento,
            evento["acao"],
            pronta.organizador,
            evento["referencia_tipo"],
            evento["referencia_id"],
        )
    por_acao = {e["acao"]: e for e in linhas}
    pesos = por_acao["PESOS_ALTERADOS"]
    assert pesos["antes"] == {"peso_comite_cientifico": None, "peso_comite_tecnico": None}
    assert pesos["depois"] == {"peso_comite_cientifico": "40", "peso_comite_tecnico": "60"}
    cientifico = por_acao["RESULTADO_CIENTIFICO_HOMOLOGADO"]
    assert cientifico["referencia_id"] == (pronta.linhas("homologacoes_resultado")[0]["id"])
    assert cientifico["depois"]["total_aprovadas"] == 2
    assert set(cientifico["depois"]["aprovadas"]) == {str(p) for p in pronta.propostas[:2]}
    final_ = por_acao["RESULTADO_FINAL_HOMOLOGADO"]["depois"]
    assert (final_["total_classificados"], final_["peso_comite_tecnico"]) == (2, "60")
    assert len(por_acao["FINALISTAS_SELECIONADOS"]["depois"]["finalistas"]) == 2
    assert por_acao["RESULTADOS_PUBLICADOS"]["depois"]["total_vencedores"] == 2


def test_visibilidade_da_nota(client, publicacao, tecnicas, eventos):
    publicacao.preparar(client, tecnicas)
    for visivel in (True, True, False):
        corpo = {"visivel_para_equipes": visivel}
        ok(client.put(publicacao.visibilidade, json=corpo, headers=publicacao._h()))

    h = publicacao.hackathon_id
    liberada, ocultada = eventos(h, acao="VISIBILIDADE_DA_NOTA_ALTERADA")
    for evento, valor in ((liberada, True), (ocultada, False)):
        conferir(evento, evento["acao"], publicacao.organizador, "EDICAO", h)
        assert evento["antes"] == {"nota_final_visivel_equipes": not valor}
        assert evento["depois"] == {"nota_final_visivel_equipes": valor}


def test_mudancas_do_premio_com_antes_e_depois(client, publicacao, eventos):
    premio = ok(publicacao.criar_premio(client, nome="Ouro", descricao="Troféu")).json()[
        "premio_id"
    ]
    ok(publicacao.alterar_premio(client, premio, {"nome": "Primeiro lugar"}))
    ok(publicacao.excluir_premio(client, premio))

    criado, alterado, removido = eventos(referencia_id=premio)
    conferir(criado, "PREMIO_CRIADO", publicacao.organizador, "PREMIO", premio)
    conferir(alterado, "PREMIO_ATUALIZADO", publicacao.organizador, "PREMIO", premio)
    assert (alterado["antes"]["nome"], alterado["depois"]["nome"]) == ("Ouro", "Primeiro lugar")
    conferir(removido, "PREMIO_REMOVIDO", publicacao.organizador, "PREMIO", premio)
    assert (removido["antes"]["nome"], removido["depois"]) == ("Primeiro lugar", None)
    # O histórico próprio da premiação continua completo
    assert [e["tipo"] for e in publicacao.ver_historico(client).json()["eventos"]] != []


# --- Edição e fases ---


def test_edicao_criada_alterada_com_status_e_excluida(client, hackathons, eventos):
    edicao = hackathons.cadastrado(client)
    ok(hackathons.editar(client, edicao["id"], {"nome": "Novo nome"}))
    ok(hackathons.editar(client, edicao["id"], {"nome": "Novo nome"}))
    ok(hackathons.editar(client, edicao["id"], {"status": "ATIVO"}, quem=hackathons.dev))
    ok(hackathons.excluir(client, edicao["id"]))

    criada, alterada, status, excluida = eventos(edicao["id"])
    h, organizador = edicao["id"], hackathons.organizador
    conferir(criada, "EDICAO_CRIADA", organizador, "EDICAO", h)
    assert criada["depois"]["inscricoes_inicio"] == "2099-11-01T00:00:00+00:00"
    conferir(alterada, "EDICAO_ALTERADA", organizador, "EDICAO", h)
    assert alterada["antes"] == {"nome": edicao["nome"]}
    assert alterada["depois"] == {"nome": "Novo nome"}
    conferir(status, "STATUS_DA_EDICAO_ALTERADO", hackathons.dev, "EDICAO", h)
    assert (status["antes"], status["depois"]) == ({"status": "INSCRICOES"}, {"status": "ATIVO"})
    assert status["ator_papel"] == "DEV"
    # A edição não existe mais e a história dela continua inteira
    conferir(excluida, "EDICAO_EXCLUIDA", organizador, "EDICAO", h)
    assert hackathons.sql("SELECT 1 FROM hackathon WHERE id = :h", h=UUID(h)) == []


def test_fases_do_cronograma(client, basica, eventos):
    url = f"/admin/hackathons/{basica.h}/cronograma"
    auth = com_token(basica.organizador["id"])
    corpo = {"nome": "Banca", "inicio": "2099-01-01T00:00:00Z", "fim": "2099-01-02T00:00:00Z"}
    fase = ok(client.post(url, json=corpo, headers=auth)).json()["id"]
    for _ in range(2):
        ok(client.patch(f"{url}/{fase}", json={"fim": "2099-01-03T00:00:00Z"}, headers=auth))
    ok(client.delete(f"{url}/{fase}", headers=auth))

    criada, alterada, excluida = eventos(referencia_id=fase)
    conferir(criada, "FASE_CRIADA", basica.organizador, "FASE_CRONOGRAMA", fase)
    conferir(alterada, "FASE_ALTERADA", basica.organizador, "FASE_CRONOGRAMA", fase)
    assert alterada["antes"] == {"fim": "2099-01-02T00:00:00+00:00"}
    assert alterada["depois"] == {"fim": "2099-01-03T00:00:00+00:00"}
    conferir(excluida, "FASE_EXCLUIDA", basica.organizador, "FASE_CRONOGRAMA", fase)
    assert excluida["antes"]["nome"] == "Banca"
    assert {e["organizacao_id"] for e in (criada, alterada, excluida)} == {basica.org}


# --- Mentoria ---


def test_conta_do_mentor(client, sql, gestor, criar_mentor, termos_mentor, novo_email, eventos):
    mentor = criar_mentor()
    ok(ativar(client, sql, mentor, termos_mentor))
    url, auth = f"/admin/mentores/{mentor['id']}", com_token(gestor["id"])
    ok(client.patch(url, json={"max_equipes": 4, "nome": "Nome Pessoal"}, headers=auth))
    ok(client.patch(url, json={"max_equipes": 4}, headers=auth))
    for _ in range(2):
        ok(client.post(f"{url}/desativar", headers=auth))
    edicao = {"hackathon_id": termos_mentor["hackathon_id"]}
    ok(client.post(f"{url}/ativar", json=edicao, headers=auth))

    linhas = eventos(referencia_id=mentor["id"])
    assert acoes(linhas) == [
        "MENTOR_CADASTRADO",
        "MENTOR_ATIVADO",
        "MENTOR_ALTERADO",
        "MENTOR_DESATIVADO",
        "MENTOR_REATIVADO",
    ]
    proprio = {"id": UUID(mentor["id"])}
    for evento in linhas:
        ator = proprio if evento["acao"] == "MENTOR_ATIVADO" else gestor
        conferir(evento, evento["acao"], ator, "MENTOR", mentor["id"])
    alterado = linhas[2]
    assert alterado["antes"] == {"max_equipes": 2}
    assert alterado["depois"] == {"max_equipes": 4, "campos_alterados": ["max_equipes", "nome"]}
    gravado = json.dumps([dict(e) for e in linhas], default=str)
    assert "Nome Pessoal" not in gravado and mentor["email"] not in gravado


def test_atribuicao_substituicao_e_fim_da_mentoria(client, s, eventos):
    primeiro, segundo = s.mentor(), s.mentor()
    equipe = s.equipes[0]
    atual = ok(atribuir(client, s, primeiro)).json()
    nova = ok(substituir(client, s, segundo, atual)).json()
    ok(
        client.post(
            url_mentoria(equipe) + "/encerrar",
            headers=com_token(s.cientifico["id"]),
            json={"atribuicao_atual_id": nova["id"], "motivo": "Motivo reservado"},
        )
    )

    atribuido, substituido, encerrado = eventos(referencia_id=equipe)
    conferir(atribuido, "MENTOR_ATRIBUIDO", s.cientifico, "EQUIPE", equipe)
    assert atribuido["depois"] == {"mentor_id": str(primeiro["id"]), "atribuicao_id": atual["id"]}
    conferir(substituido, "MENTOR_SUBSTITUIDO", s.cientifico, "EQUIPE", equipe)
    assert substituido["antes"]["mentor_id"] == str(primeiro["id"])
    assert substituido["depois"]["mentor_id"] == str(segundo["id"])
    conferir(encerrado, "MENTORIA_ENCERRADA", s.cientifico, "EQUIPE", equipe)
    assert encerrado["antes"] == substituido["depois"]


def test_treinamento_concluido_uma_vez(client, s, sql, eventos):
    sql(
        "UPDATE hackathon SET treinamento_concluido_em = NULL, treinamento_concluido_por = NULL"
        " WHERE id = :h",
        h=s.h,
    )
    for _ in range(2):
        ok(
            client.post(
                f"/admin/hackathons/{s.h}/treinamento/concluir",
                headers=com_token(s.organizador["id"]),
            )
        )
    (evento,) = eventos(s.h)
    conferir(evento, "TREINAMENTO_CONCLUIDO", s.organizador, "EDICAO", s.h)
    assert evento["depois"]["treinamento_concluido_em"]


# --- Exportação e painel (RF59) ---


def test_exportacao_aponta_para_o_registro_dela(client, basica, sql, eventos):
    url = f"/admin/hackathons/{basica.h}/exportacoes/inscritos.csv"
    auth = com_token(basica.organizador["id"])
    try:
        ok(client.get(url, params={"categoria": "ESTUDANTES"}, headers=auth))
        (registro,) = sql("SELECT id FROM exportacoes_csv WHERE hackathon_id = :h", h=basica.h)
        (evento,) = eventos(basica.h)
        conferir(evento, "EXPORTACAO_INICIADA", basica.organizador, "EXPORTACAO", registro["id"])
        assert evento["depois"] == {
            "conjunto": "INSCRITOS",
            "filtros": {"categoria": "ESTUDANTES"},
        }
    finally:
        limpar_exportacoes(basica.h)


def test_consulta_do_painel_registra_lista_e_filtros_sem_o_texto_buscado(client, basica, eventos):
    auth = com_token(basica.organizador["id"])
    url = f"/admin/hackathons/{basica.h}/painel"
    ok(client.get(url, headers=auth))
    busca = {"busca": "Maria da Silva", "situacao": "HOMOLOGADA"}
    ok(client.get(f"{url}/equipes", params=busca, headers=auth))
    # Consulta recusada não é consulta
    assert client.get(url, headers=com_token(basica.outra_organizacao()["id"])).status_code == 403

    resumo, equipes = eventos(basica.h)
    for evento in (resumo, equipes):
        conferir(evento, "PAINEL_CONSULTADO", basica.organizador, "EDICAO", basica.h)
    assert (resumo["depois"]["com_busca"], resumo["depois"]["filtros"]) == (False, {})
    assert equipes["depois"]["com_busca"] is True
    assert equipes["depois"]["filtros"] == {"situacao": "HOMOLOGADA"}
    assert "Maria" not in json.dumps(equipes["depois"])


# --- Tudo ou nada ---


def test_falha_da_auditoria_desfaz_a_operacao(client, cat, sql, monkeypatch):
    equipe = cat.criar_ok(
        client, categoria="ESTUDANTES", integrantes=[cat.indicado(), cat.indicado()]
    )

    def falhar(*args, **kwargs):
        raise auditoria.CampoNaoAuditavel("falha simulada")

    monkeypatch.setattr(auditoria, "registrar", falhar)
    with pytest.raises(auditoria.CampoNaoAuditavel):
        client.patch(
            f"/equipes/{equipe['id']}",
            json={"nome": "Não deveria valer"},
            headers=com_token(cat.criador["id"]),
        )
    (linha,) = sql("SELECT nome FROM equipes WHERE id = :e", e=UUID(equipe["id"]))
    assert linha["nome"] == equipe["nome"]


def test_recusa_do_banco_ao_evento_desfaz_a_operacao(client, hackathons, sql, monkeypatch, eventos):
    """Aqui quem falha é o INSERT do evento, já dentro da transação da operação."""
    edicao = hackathons.cadastrado(client)
    original = auditoria.adicionar_evento

    def com_acao_invalida(db, evento):
        evento.acao = "minúscula"  # fere ck_eventos_auditoria_acao
        original(db, evento)

    monkeypatch.setattr(auditoria, "adicionar_evento", com_acao_invalida)
    resposta = hackathons.editar(client, edicao["id"], {"nome": "Não deveria valer"})
    assert resposta.status_code >= 400
    (linha,) = sql("SELECT nome FROM hackathon WHERE id = :h", h=UUID(edicao["id"]))
    assert linha["nome"] == edicao["nome"]
    assert acoes(eventos(edicao["id"])) == ["EDICAO_CRIADA"]


def test_operacao_que_falha_no_banco_nao_deixa_evento(client, hackathons, sql, eventos):
    """A exclusão registra o evento e depois é recusada pela chave estrangeira."""
    edicao = hackathons.cadastrado(client)
    sql("INSERT INTO equipes (hackathon_id, nome) VALUES (:h, 'Equipe')", h=UUID(edicao["id"]))
    assert hackathons.excluir(client, edicao["id"]).status_code == 409
    assert acoes(eventos(edicao["id"])) == ["EDICAO_CRIADA"]


# --- Imutabilidade ---


@pytest.mark.parametrize(
    "comando",
    [
        "UPDATE eventos_auditoria SET acao = 'OUTRA' WHERE hackathon_id = :h",
        "UPDATE eventos_auditoria SET ator_id = NULL, ator_papel = NULL WHERE hackathon_id = :h",
        "DELETE FROM eventos_auditoria WHERE hackathon_id = :h",
    ],
)
def test_evento_nao_muda_nem_sai_do_banco(client, hackathons, sql, eventos, comando):
    edicao = hackathons.cadastrado(client)
    antes = [dict(e) for e in eventos(edicao["id"])]
    with pytest.raises(DBAPIError, match="evento de auditoria e imutavel"):
        sql(comando, h=UUID(edicao["id"]))
    assert [dict(e) for e in eventos(edicao["id"])] == antes != []


def test_tabela_nao_pode_ser_esvaziada(sql):
    with pytest.raises(DBAPIError, match="evento de auditoria e imutavel"):
        sql("TRUNCATE eventos_auditoria")


@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_nao_ha_rota_de_escrita(client, basica, metodo):
    resposta = getattr(client, metodo)(ROTA, headers=com_token(basica.organizador["id"]))
    assert resposta.status_code == 405


# --- Consulta administrativa ---


@pytest.fixture
def trilha(client, basica, sql):
    """Três eventos na edição da organização e o Organizador que pode vê-los."""

    async def gravar():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            for n, acao in enumerate(("FASE_CRIADA", "FASE_ALTERADA", "EDICAO_ALTERADA")):
                async with engine.begin() as conn:
                    await conn.execute(
                        text(
                            "INSERT INTO eventos_auditoria (hackathon_id, fluxo, acao, ator_id,"
                            " ator_papel, referencia_tipo, referencia_id, ocorrido_em)"
                            " VALUES (:h, 'FASE', :a, :u, 'ORGANIZADOR', :t, :r, :em)"
                        ),
                        {
                            "h": basica.h,
                            "a": acao,
                            "u": basica.organizador["id"],
                            "t": "EDICAO" if n == 2 else "FASE_CRONOGRAMA",
                            "r": basica.h if n == 2 else basica.org,
                            "em": datetime(2030, 1, n + 1, 12),
                        },
                    )
        finally:
            await engine.dispose()

    asyncio.run(gravar())

    def consultar(quem=None, **filtros):
        quem = quem or basica.organizador
        return client.get(ROTA, params=filtros, headers=com_token(quem["id"]))

    return consultar


def test_consulta_ordenada_paginada_e_completa(trilha, basica):
    corpo = ok(trilha(limite=2)).json()
    assert (corpo["total"], corpo["limite"], corpo["deslocamento"]) == (3, 2, 0)
    assert acoes(corpo["itens"]) == ["EDICAO_ALTERADA", "FASE_ALTERADA"]
    assert acoes(ok(trilha(limite=2, deslocamento=2)).json()["itens"]) == ["FASE_CRIADA"]
    item = corpo["itens"][0]
    assert datetime.fromisoformat(item["ocorrido_em"]) == datetime(2030, 1, 3, 12, tzinfo=UTC)
    assert item["ator_id"] == str(basica.organizador["id"])
    assert item["ator_papel"] == "ORGANIZADOR"
    assert item["hackathon_id"] == item["referencia_id"] == str(basica.h)
    assert set(item) == {
        "id",
        "ocorrido_em",
        "fluxo",
        "acao",
        "hackathon_id",
        "ator_id",
        "ator_nome",
        "ator_papel",
        "referencia_tipo",
        "referencia_id",
        "antes",
        "depois",
    }


def test_filtros(trilha, basica):
    casos = [
        ({"acao": "FASE_CRIADA"}, 1),
        ({"fluxo": "FASE"}, 3),
        ({"fluxo": "EQUIPE"}, 0),
        ({"referencia_tipo": "FASE_CRONOGRAMA"}, 2),
        ({"referencia_id": str(basica.h)}, 1),
        ({"ator_id": str(basica.organizador["id"])}, 3),
        ({"ator_id": str(uuid4())}, 0),
        ({"hackathon_id": str(basica.h)}, 3),
        # Limites inclusivos; sem fuso vale UTC, e 09:00-03:00 é 12:00 UTC
        ({"de": "2030-01-02T12:00:00"}, 2),
        ({"de": "2030-01-02T09:00:00-03:00", "ate": "2030-01-02T12:00:00Z"}, 1),
        ({"ate": "2030-01-01T11:59:59Z"}, 0),
        ({"fluxo": "FASE", "acao": "FASE_ALTERADA", "hackathon_id": str(basica.h)}, 1),
    ]
    for filtros, total in casos:
        corpo = ok(trilha(**filtros)).json()
        assert (corpo["total"], len(corpo["itens"])) == (total, total), filtros


@pytest.mark.parametrize(
    "filtros",
    [
        {"limite": 0},
        {"limite": 101},
        {"deslocamento": -1},
        {"fluxo": "INEXISTENTE"},
        {"acao": "INEXISTENTE"},
        {"referencia_tipo": "X"},
        {"hackathon_id": "x"},
        {"de": "ontem"},
    ],
)
def test_filtro_invalido(trilha, filtros):
    assert trilha(**filtros).status_code == 422


def test_sem_token(client):
    assert client.get(ROTA).status_code == 401


@pytest.mark.parametrize("papel", ["PARTICIPANTE", "MENTOR", "COMITE_CIENTIFICO", "COMITE_TECNICO"])
def test_so_organizador_e_dev_consultam(trilha, usuario_no_banco, papel):
    assert trilha(quem=usuario_no_banco(papel=papel, senha=None)).status_code == 403


def test_organizador_pendente_nao_consulta(trilha, usuario_no_banco):
    pendente = usuario_no_banco(papel="ORGANIZADOR", senha=None, situacao_conta="PENDENTE")
    assert trilha(quem=pendente).status_code in (401, 403)


def test_uma_organizacao_nao_ve_a_trilha_da_outra(trilha, basica, usuario_no_banco):
    intruso = basica.outra_organizacao()
    assert trilha(quem=intruso, hackathon_id=str(basica.h)).status_code == 403
    sem_organizacao = usuario_no_banco(papel="ORGANIZADOR", senha=None)
    for quem in (intruso, sem_organizacao):
        # Sem informar a edição, ou mirando direto o registro, continua sem ver nada
        for filtros in (
            {"ator_id": str(basica.organizador["id"])},
            {"referencia_id": str(basica.h)},
        ):
            assert ok(trilha(quem=quem, **filtros)).json()["total"] == 0
    dev = usuario_no_banco(papel="DEV", senha=None)
    assert ok(trilha(quem=dev, hackathon_id=str(basica.h))).json()["total"] == 3


def test_edicao_excluida_continua_consultavel_pela_organizacao(client, basica, sql, trilha):
    auth = com_token(basica.organizador["id"])
    ok(client.delete(f"/admin/hackathons/{basica.h}", headers=auth))
    corpo = ok(trilha(referencia_id=str(basica.h))).json()
    assert acoes(corpo["itens"]) == ["EDICAO_EXCLUIDA", "EDICAO_ALTERADA"]
    assert corpo["itens"][0]["antes"]["nome"] == "Edição do painel"
    assert (
        ok(trilha(quem=basica.outra_organizacao(), referencia_id=str(basica.h))).json()["total"]
        == 0
    )


def test_swagger_documenta_a_trilha(client):
    rota = client.get("/openapi.json").json()["paths"][ROTA]
    assert set(rota) == {"get"}
    assert rota["get"]["tags"] == ["Auditoria"]
    assert {"200", "401", "403", "422"} <= set(rota["get"]["responses"])
