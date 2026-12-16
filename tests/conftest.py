import asyncio
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.config import settings
from app.main import app
from app.security.senha import gerar_hash
from app.services import email_envio

SENHA_PADRAO = "segredo123"


@lru_cache(maxsize=32)
def _hash_senha_da_fixture(senha: str) -> str:
    """Reutiliza hashes das senhas fixas sem mudar o Argon2 usado pela API."""
    return gerar_hash(senha)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _executar_transacao(comandos: tuple[str, ...], params: dict):
    async def main():
        engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
        try:
            async with engine.begin() as conn:
                for comando in comandos:
                    resultado = await conn.execute(text(comando), params)
                return resultado.mappings().all() if resultado.returns_rows else None
        finally:
            await engine.dispose()

    return asyncio.run(main())


def executar_sql(comando: str, **params):
    """Roda um comando no banco e confirma a transação. Os testes de API gravam de verdade
    (a API confirma as próprias transações), então quem usa isto precisa limpar depois."""
    return _executar_transacao((comando,), params)


def limpar_versoes_finais(hackathon_id):
    """Limpeza transacional das versões imutáveis, restrita ao banco de testes."""
    assert executar_sql("SELECT current_database() AS nome")[0]["nome"].endswith("_test")
    _executar_transacao(
        (
            "ALTER TABLE submissoes_finais DISABLE TRIGGER tg_versao_avaliacao_fixa",
            "ALTER TABLE versoes_submissao_final DISABLE TRIGGER tg_versao_final_imutavel",
            "UPDATE submissoes_finais SET versao_avaliacao_id=NULL WHERE hackathon_id=:h",
            "DELETE FROM verificacoes_repositorio_final WHERE versao_id IN "
            "(SELECT v.id FROM versoes_submissao_final v JOIN submissoes_finais s "
            "ON s.entrega_id=v.entrega_id WHERE s.hackathon_id=:h)",
            "DELETE FROM versoes_submissao_final WHERE entrega_id IN "
            "(SELECT entrega_id FROM submissoes_finais WHERE hackathon_id=:h)",
            "ALTER TABLE versoes_submissao_final ENABLE TRIGGER tg_versao_final_imutavel",
            "ALTER TABLE submissoes_finais ENABLE TRIGGER tg_versao_avaliacao_fixa",
        ),
        {"h": hackathon_id},
    )


def limpar_exportacoes(hackathon_id):
    """O registro das exportações é imutável; a limpeza dos testes desliga o gatilho dentro da
    mesma transação, restrita ao banco de testes."""
    assert executar_sql("SELECT current_database() AS nome")[0]["nome"].endswith("_test")
    _executar_transacao(
        (
            "ALTER TABLE exportacoes_csv DISABLE TRIGGER tg_exportacoes_csv_imutavel",
            "DELETE FROM exportacoes_csv WHERE hackathon_id = :h",
            "ALTER TABLE exportacoes_csv ENABLE TRIGGER tg_exportacoes_csv_imutavel",
        ),
        {"h": hackathon_id},
    )


def limpar_mudancas_de_fase(hackathon_ids):
    """O histórico de fases é imutável; a limpeza dos testes desliga o gatilho dentro da mesma
    transação, restrita ao banco de testes."""
    assert executar_sql("SELECT current_database() AS nome")[0]["nome"].endswith("_test")
    _executar_transacao(
        (
            "ALTER TABLE mudancas_de_fase DISABLE TRIGGER tg_mudancas_de_fase_imutavel",
            "DELETE FROM mudancas_de_fase WHERE hackathon_id = ANY(:hs)",
            "ALTER TABLE mudancas_de_fase ENABLE TRIGGER tg_mudancas_de_fase_imutavel",
        ),
        {"hs": list(hackathon_ids)},
    )


@pytest.fixture
def sql():
    return executar_sql


@pytest.fixture
def limpar_avaliacoes_tecnicas():
    banco = executar_sql("SELECT current_database() AS nome")[0]["nome"]
    if not banco.endswith("_test"):
        pytest.fail("A limpeza de avaliações técnicas exige um banco exclusivo de testes.")

    def limpar(hackathon_id):
        # O DDL e a limpeza ficam na mesma transação, sob a trava da tabela.
        # As notas saem em cascata e o gatilho volta antes que a trava seja liberada.
        _executar_transacao(
            (
                "ALTER TABLE avaliacoes_tecnicas DISABLE TRIGGER tg_avaliacoes_tecnicas_imutavel",
                "DELETE FROM avaliacoes_tecnicas WHERE hackathon_id = :h",
                "ALTER TABLE avaliacoes_tecnicas ENABLE TRIGGER tg_avaliacoes_tecnicas_imutavel",
            ),
            {"h": hackathon_id},
        )

    return limpar


@pytest.fixture(
    params=[
        pytest.param(("INSCRICOES", -2, -1, False), id="prazo-encerrado"),
        pytest.param(("INSCRICOES", 1, 2, False), id="inicio-futuro"),
        pytest.param(("INSCRICOES", -1, 1, True), id="periodo-valido"),
        pytest.param(("INSCRICOES_ENCERRADAS", -1, 1, False), id="status-encerrado"),
        pytest.param(("INSCRICOES", None, None, True), id="sem-datas"),
        pytest.param(("INSCRICOES", -1, None, True), id="sem-fim"),
        pytest.param(("INSCRICOES", None, 1, True), id="sem-inicio"),
    ]
)
def periodo_inscricoes(request, sql):
    """Aplica os cenários da RN06 a uma edição e informa se a operação é permitida."""
    status, inicio, fim, permitido = request.param
    agora = datetime.now(UTC).replace(tzinfo=None)

    def configurar(hackathon_id):
        sql(
            "UPDATE hackathon SET status = CAST(:s AS status_hackathon),"
            " inscricoes_inicio = :inicio, inscricoes_fim = :fim WHERE id = :h",
            s=status,
            inicio=agora + timedelta(days=inicio) if inicio is not None else None,
            fim=agora + timedelta(days=fim) if fim is not None else None,
            h=hackathon_id,
        )
        return permitido

    return configurar


@pytest.fixture
def sem_edicoes_abertas(sql):
    """Isola cenários legados no banco exclusivo de testes, restaurando dados preexistentes."""
    anteriores = sql(
        "UPDATE hackathon SET status = 'INSCRICOES_ENCERRADAS'"
        " WHERE status = 'INSCRICOES' RETURNING id"
    )
    try:
        yield
    finally:
        for edicao in anteriores:
            sql("UPDATE hackathon SET status = 'INSCRICOES' WHERE id = :h", h=edicao["id"])


@pytest.fixture
def hackathon_aberto(sem_edicoes_abertas):
    """Única edição aberta do cenário legado, sem depender de ordenação por data."""
    id_ = executar_sql(
        "INSERT INTO hackathon (nome, status, data_inicio)"
        " VALUES ('Teste de autenticação', 'INSCRICOES', '2099-01-01') RETURNING id"
    )[0]["id"]
    yield id_
    executar_sql("DELETE FROM comprovantes_vinculo WHERE hackathon_id = :id", id=id_)
    executar_sql("DELETE FROM autodeclaracoes_vinculo WHERE hackathon_id = :id", id=id_)
    executar_sql("DELETE FROM convites_mentor WHERE hackathon_id = :id", id=id_)
    executar_sql("DELETE FROM hackathon WHERE id = :id", id=id_)


@pytest.fixture
def edicoes_fora_do_periodo(sql, hackathon_aberto):
    """Edições mais recentes que a aberta, mas indisponíveis por datas ou status."""
    ids = []
    try:
        for status, inicio, fim, data_inicio in [
            ("INSCRICOES", -2, -1, datetime(2100, 1, 1)),
            ("INSCRICOES", 1, 2, datetime(2101, 1, 1)),
            ("INSCRICOES_ENCERRADAS", -1, 1, datetime(2102, 1, 1)),
        ]:
            agora = datetime.now(UTC).replace(tzinfo=None)
            ids.append(
                sql(
                    "INSERT INTO hackathon (nome, status, data_inicio, inscricoes_inicio,"
                    " inscricoes_fim) VALUES ('Edição indisponível',"
                    " CAST(:s AS status_hackathon), CAST(:d AS timestamp), :inicio, :fim)"
                    " RETURNING id",
                    s=status,
                    d=data_inicio,
                    inicio=agora + timedelta(days=inicio),
                    fim=agora + timedelta(days=fim),
                )[0]["id"]
            )
        yield ids
    finally:
        for id_ in ids:
            sql("DELETE FROM comprovantes_vinculo WHERE hackathon_id = :h", h=id_)
            sql("DELETE FROM autodeclaracoes_vinculo WHERE hackathon_id = :h", h=id_)
            sql("DELETE FROM hackathon WHERE id = :h", h=id_)


@pytest.fixture
def emails_criados():
    """E-mails usados no teste. Ao final, apaga os usuários (e comprovantes) deles."""
    emails: list[str] = []
    yield emails
    if emails:
        minusculos = [email.lower() for email in emails]
        executar_sql(
            "DELETE FROM emails_outbox WHERE lower(destinatario_email) = ANY(:emails)",
            emails=minusculos,
        )
        executar_sql(
            "DELETE FROM comprovantes_vinculo WHERE usuario_id IN"
            " (SELECT id FROM usuarios WHERE lower(email) = ANY(:emails))",
            emails=minusculos,
        )
        executar_sql(
            "DELETE FROM autodeclaracoes_vinculo WHERE usuario_id IN"
            " (SELECT id FROM usuarios WHERE lower(email) = ANY(:emails))",
            emails=minusculos,
        )
        executar_sql("DELETE FROM usuarios WHERE lower(email) = ANY(:emails)", emails=minusculos)


@pytest.fixture
def novo_email(emails_criados):
    def gerar() -> str:
        email = f"auth_{uuid4().hex[:12]}@testes.com"
        emails_criados.append(email)
        return email

    return gerar


@pytest.fixture
def usuario_no_banco(novo_email):
    """Cria um usuário direto no banco, sem passar pelo cadastro da API."""

    def criar(
        *,
        papel: str = "PARTICIPANTE",
        senha: str | None = SENHA_PADRAO,
        ativo: bool = True,
        situacao_conta: str = "ATIVA",
    ) -> dict:
        email = novo_email()
        id_ = executar_sql(
            "INSERT INTO usuarios (email, papel, senha_hash, ativo, situacao_conta)"
            " VALUES (:email, CAST(:papel AS papel_usuario), :senha_hash, :ativo,"
            " CAST(:situacao_conta AS situacao_conta)) RETURNING id",
            email=email,
            papel=papel,
            senha_hash=_hash_senha_da_fixture(senha) if senha else None,
            ativo=ativo,
            situacao_conta=situacao_conta,
        )[0]["id"]
        return {"id": id_, "email": email, "senha": senha}

    return criar


@pytest.fixture
def fila_vazia(sql):
    """O banco de testes é só dos testes: começa e termina sem nada na fila de e-mails, para o
    worker processar apenas o que o teste criou."""
    sql("DELETE FROM emails_outbox")
    yield
    sql("DELETE FROM emails_outbox")


@pytest.fixture
def processar(monkeypatch, fila_vazia):
    """Roda lotes do worker de e-mail com o provedor dado, em uma conexão própria (sem pool preso
    a um laço de eventos que já terminou). `lote` troca o tamanho do lote e `simultaneos` roda
    vários workers ao mesmo tempo."""

    def executar(provedor, *, lote: int | None = None, simultaneos: int = 1):
        if lote is not None:
            monkeypatch.setattr(settings, "EMAIL_LOTE", lote)

        async def main():
            engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
            maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            monkeypatch.setattr(email_envio, "async_session", maker)
            try:
                resumos = await asyncio.gather(
                    *(email_envio.processar_lote(provedor) for _ in range(simultaneos))
                )
            finally:
                await engine.dispose()
            return resumos if simultaneos > 1 else resumos[0]

        return asyncio.run(main())

    return executar
