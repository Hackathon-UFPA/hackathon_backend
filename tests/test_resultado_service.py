import asyncio
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal, localcontext
from unittest.mock import AsyncMock, MagicMock, call
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.enums import PapelUsuario, RecomendacaoAvaliacao, StatusAvaliacao, StatusProposta
from app.controllers.nota_final import NotasTecnicas, ProjetoAprovado, TrilhaTecnica
from app.controllers.resultado import DesignacaoComAvaliacao
from app.models import Hackathon, HomologacaoResultado, Rubrica, Submissao, Usuario
from app.services import resultado, resultado_final
from app.services.nota_final import ProjetoPontuado
from app.services.resultado import _classificar, _Consolidado, media_das_notas

pytestmark = pytest.mark.unit


@pytest.fixture
def db():
    return MagicMock(spec=AsyncSession)


def proposta(id_, *, enviado_em=None, notas=("8",)):
    return _Consolidado(
        submissao_id=UUID(int=id_),
        equipe_id=UUID(int=100 + id_),
        equipe_nome=None,
        tema_titulo=None,
        titulo=None,
        enviado_em=enviado_em,
        notas=[Decimal(nota) for nota in notas],
        aprovacao=2,
    )


def test_empate_em_media_e_recomendacoes_prioriza_envio_mais_antigo():
    antiga = proposta(2, enviado_em=datetime(2026, 11, 1))
    recente = proposta(1, enviado_em=datetime(2026, 11, 2))

    _classificar([recente, antiga])

    assert (antiga.classificacao, recente.classificacao) == (1, 2)


@pytest.mark.parametrize("ordem", [(3, 1, 2), (2, 3, 1), (1, 2, 3)])
def test_empate_completo_desempata_por_identificador(ordem):
    propostas = [proposta(id_, enviado_em=datetime(2026, 11, 1)) for id_ in ordem]

    _classificar(propostas)

    assert {item.submissao_id.int: item.classificacao for item in propostas} == {1: 1, 2: 2, 3: 3}


def test_empate_sem_data_fica_depois_de_proposta_com_data():
    sem_data = proposta(1)
    com_data = proposta(2, enviado_em=datetime(2026, 11, 1))

    _classificar([sem_data, com_data])

    assert (com_data.classificacao, sem_data.classificacao) == (1, 2)


def test_nota_zero_entra_na_classificacao_e_proposta_sem_nota_fica_sem_posicao():
    zero = proposta(2, notas=("0",))
    sem_nota = proposta(1, notas=())

    _classificar([sem_nota, zero])

    assert zero.classificacao == 1
    assert sem_nota.classificacao is None


def test_media_preserva_arredondamento_e_precisao_do_chamador():
    with localcontext() as contexto:
        contexto.prec = 2
        contexto.rounding = ROUND_DOWN

        assert media_das_notas([Decimal("8"), Decimal("7.35")]) == Decimal("7.68")
        assert contexto.prec == 2
        assert contexto.rounding == ROUND_DOWN


def test_resultado_conta_as_duas_recomendacoes_e_ignora_proposta_nao_enviada(db, monkeypatch):
    fim = datetime(2020, 11, 2, tzinfo=UTC)
    edicao = Hackathon(propostas_fim=fim, avaliadores_por_proposta=2)
    enviada = Submissao(hackathon_id=edicao.id, equipe_id=uuid4(), status=StatusProposta.ENVIADA)
    rubrica = Rubrica(hackathon_id=edicao.id, publicada_em=fim)
    avaliacoes = [
        DesignacaoComAvaliacao(
            submissao_id=submissao_id,
            avaliador_id=uuid4(),
            status=StatusAvaliacao.ENVIADA,
            nota=Decimal(nota),
            recomendacao=recomendacao,
            parecer="Avaliação concluída",
            rubrica_id=rubrica.id,
            notas_por_criterio=1,
        )
        for submissao_id, nota, recomendacao in [
            (uuid4(), "10", RecomendacaoAvaliacao.APROVACAO),
            (enviada.id, "9", RecomendacaoAvaliacao.APROVACAO),
            (enviada.id, "7", RecomendacaoAvaliacao.REPROVACAO),
        ]
    ]
    db.get.return_value = edicao
    monkeypatch.setattr(resultado, "get_homologacao", AsyncMock(return_value=None))
    monkeypatch.setattr(resultado, "get_rubrica_do_hackathon", AsyncMock(return_value=rubrica))
    monkeypatch.setattr(resultado, "listar_criterios", AsyncMock(return_value=[uuid4()]))
    monkeypatch.setattr(
        resultado,
        "listar_propostas_com_equipe_e_tema",
        AsyncMock(return_value=[(enviada, "Equipe", None)]),
    )
    monkeypatch.setattr(
        resultado, "listar_designacoes_com_avaliacao", AsyncMock(return_value=avaliacoes)
    )

    consolidado = asyncio.run(resultado.consultar_resultado(db, edicao.id))

    assert consolidado.pode_homologar is True
    assert consolidado.total_propostas == 1
    (item,) = consolidado.propostas
    assert item.submissao_id == enviada.id
    assert item.avaliadores_designados == item.avaliacoes_enviadas == 2
    assert item.nota_media == Decimal("8.00")
    assert item.recomendacoes_aprovacao == item.recomendacoes_reprovacao == 1


def test_falha_de_integridade_ao_homologar_resultado_cientifico_dispara_rollback(db, monkeypatch):
    edicao = Hackathon()
    organizador = Usuario(papel=PapelUsuario.ORGANIZADOR)
    aprovada = proposta(1)
    avisos = AsyncMock()
    emails = AsyncMock()
    monkeypatch.setattr(resultado, "get_hackathon_para_atualizar", AsyncMock(return_value=edicao))
    monkeypatch.setattr(resultado, "get_homologacao", AsyncMock(return_value=None))
    monkeypatch.setattr(resultado, "_consolidar", AsyncMock(return_value=([aprovada], [])))
    monkeypatch.setattr(resultado, "criar_notificacoes_do_resultado", avisos)
    monkeypatch.setattr(resultado, "avisar_resultado", emails)
    db.flush.side_effect = IntegrityError(None, None, RuntimeError("unique constraint"))

    with pytest.raises(HTTPException) as erro:
        asyncio.run(resultado.homologar(db, organizador, edicao.id, [aprovada.submissao_id]))

    assert (erro.value.status_code, erro.value.detail) == (400, "Violacao de unique constraint!")
    registros = db.add_all.call_args.args[0]
    avisos.assert_awaited_once_with(db, registros)
    emails.assert_awaited_once_with(db, registros)
    assert db.mock_calls[-2:] == [call.flush(), call.rollback()]
    db.commit.assert_not_awaited()


def test_homologacao_final_para_edicao_inexistente_retorna_404(db, monkeypatch):
    buscar = AsyncMock(return_value=None)
    monkeypatch.setattr(resultado_final, "get_hackathon_para_atualizar", buscar)
    hackathon_id = uuid4()

    with pytest.raises(HTTPException) as erro:
        asyncio.run(resultado_final.homologar_resultado_final(db, Usuario(), hackathon_id, False))

    assert erro.value.status_code == 404
    buscar.assert_awaited_once_with(db, hackathon_id)
    assert db.mock_calls == [call.rollback()]


def test_falha_ao_gravar_retrato_final_dispara_rollback_da_transacao_com_aviso(db, monkeypatch):
    edicao = Hackathon(peso_comite_cientifico=Decimal("40"), peso_comite_tecnico=Decimal("60"))
    organizador = Usuario(papel=PapelUsuario.ORGANIZADOR)
    homologacao = HomologacaoResultado(
        hackathon_id=edicao.id, homologado_por=organizador.id, total_propostas=1, total_aprovadas=1
    )
    projeto = ProjetoPontuado(
        projeto=ProjetoAprovado(
            submissao_id=uuid4(),
            equipe_id=uuid4(),
            equipe_nome="Equipe",
            titulo="Projeto",
            tema_id=None,
            tema_titulo=None,
            nota_cientifica=Decimal("8"),
            enviado_em=None,
        ),
        notas_tecnicas=NotasTecnicas(
            designados=2,
            notas=[Decimal("7"), Decimal("9")],
            classificacao=TrilhaTecnica("IDEIAS_INOVADORAS", "Ideias Inovadoras"),
        ),
        nota_tecnica=Decimal("8"),
        nota_final=Decimal("8"),
        posicao=1,
    )
    avisos = AsyncMock(return_value=1)
    monkeypatch.setattr(
        resultado_final, "get_hackathon_para_atualizar", AsyncMock(return_value=edicao)
    )
    monkeypatch.setattr(resultado_final, "get_homologacao_final", AsyncMock(return_value=None))
    monkeypatch.setattr(resultado_final, "get_homologacao", AsyncMock(return_value=homologacao))
    monkeypatch.setattr(resultado_final, "_consolidar", AsyncMock(return_value=([projeto], [])))
    monkeypatch.setattr(resultado_final, "criar_notificacoes_do_resultado_final", avisos)
    db.flush.side_effect = [None, IntegrityError(None, None, RuntimeError("unique constraint"))]

    with pytest.raises(HTTPException) as erro:
        asyncio.run(resultado_final.homologar_resultado_final(db, organizador, edicao.id, False))

    assert (erro.value.status_code, erro.value.detail) == (400, "Violacao de unique constraint!")
    registros = db.add_all.call_args.args[0]
    avisos.assert_awaited_once_with(db, registros, divulgar_posicoes=False)
    assert db.add.call_args.args[0].total_notificacoes == 1
    assert db.mock_calls[-2:] == [call.flush(), call.rollback()]
    db.commit.assert_not_awaited()
