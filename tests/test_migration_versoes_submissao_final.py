"""Backfill real da BE-S6-08, em schema isolado e transação revertida."""

from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
from sqlalchemy import text

from tests.test_migrations import rodar


def test_backfill_preserva_artefatos_datas_e_vincula_avaliacoes():
    async def verificar(conn):
        driver = (await conn.get_raw_connection()).driver_connection
        schema = "migracao_final_" + uuid4().hex
        await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        await driver.execute("""
            CREATE TABLE usuarios(id uuid PRIMARY KEY);
            INSERT INTO usuarios VALUES ('00000000-0000-0000-0000-000000000001');
            CREATE TABLE entregas_mentoria(
                id uuid PRIMARY KEY, enviado_por uuid, enviado_em timestamptz,
                data_limite_no_envio timestamptz
            );
            INSERT INTO entregas_mentoria VALUES (
                '00000000-0000-0000-0000-000000000002',
                '00000000-0000-0000-0000-000000000001',
                '2026-11-01 10:00Z', '2026-11-10 23:59Z'
            );
            CREATE TABLE submissoes_finais(
                entrega_id uuid PRIMARY KEY, submissao_id uuid UNIQUE,
                repositorio_url varchar(2048), repositorio_validado_em timestamptz,
                relatorio_pdf bytea,
                relatorio_tamanho_bytes integer GENERATED ALWAYS AS
                    (octet_length(relatorio_pdf)) STORED
            );
            INSERT INTO submissoes_finais(
                entrega_id, submissao_id, repositorio_url, repositorio_validado_em, relatorio_pdf
            ) VALUES (
                '00000000-0000-0000-0000-000000000002',
                '00000000-0000-0000-0000-000000000003',
                'https://github.com/equipe/legado', '2026-11-01 09:59Z', decode('25504446','hex')
            );
            CREATE TABLE avaliacoes_tecnicas(id uuid PRIMARY KEY, submissao_id uuid);
            INSERT INTO avaliacoes_tecnicas VALUES (
                '00000000-0000-0000-0000-000000000004',
                '00000000-0000-0000-0000-000000000003'
            );
            CREATE FUNCTION imutavel() RETURNS trigger AS $$
            BEGIN RAISE EXCEPTION 'não alterar avaliação legada'; END;
            $$ LANGUAGE plpgsql;
            CREATE TRIGGER tg_avaliacoes_tecnicas_imutavel BEFORE UPDATE ON avaliacoes_tecnicas
                FOR EACH ROW EXECUTE FUNCTION imutavel();
        """)
        migration = Path("migrations/V202612021200__versoes_submissao_final.sql")
        await driver.execute(migration.read_text(encoding="utf-8"))
        complementar = Path("migrations/V202612031200__bloquear_versao_final_apos_fixacao.sql")
        await driver.execute(complementar.read_text(encoding="utf-8"))
        linha = await driver.fetchrow("""
            SELECT v.*, a.versao_id = v.id AS avaliacao_correta,
                   s.versao_avaliacao_id = v.id AS fixada,
                   v.enviado_em=e.enviado_em AND
                   v.data_limite_no_envio=e.data_limite_no_envio AND
                   v.enviado_por=e.enviado_por AS dados_preservados
            FROM versoes_submissao_final v
            JOIN submissoes_finais s USING(entrega_id, submissao_id)
            JOIN entregas_mentoria e ON e.id=v.entrega_id
            JOIN avaliacoes_tecnicas a ON a.submissao_id=v.submissao_id
        """)
        assert linha["numero"] == 1
        assert linha["relatorio_pdf"] == b"%PDF"
        assert linha["relatorio_tamanho_bytes"] == 4
        assert linha["repositorio_url"] == "https://github.com/equipe/legado"
        assert linha["repositorio_validado_em"].isoformat() == "2026-11-01T09:59:00+00:00"
        assert linha["avaliacao_correta"] and linha["fixada"] and linha["dados_preservados"]
        assert linha["protocolo"] is not None
        assert linha["conteudo_hash"] == "legado"
        with pytest.raises(asyncpg.CheckViolationError, match="versao_final_avaliacao_iniciada"):
            async with conn.begin_nested():
                await driver.execute("""
                    INSERT INTO versoes_submissao_final(
                        entrega_id, submissao_id, numero, repositorio_url, repositorio_validado_em,
                        relatorio_pdf, enviado_por, enviado_em, data_limite_no_envio, conteudo_hash
                    ) SELECT entrega_id, submissao_id, 2, repositorio_url, repositorio_validado_em,
                             relatorio_pdf, enviado_por, enviado_em, data_limite_no_envio,
                             conteudo_hash
                      FROM versoes_submissao_final
                """)
        assert await driver.fetchval("SELECT count(*) FROM versoes_submissao_final") == 1
        assert (
            await driver.fetchval("""
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema=current_schema() AND table_name='submissoes_finais'
              AND column_name IN ('relatorio_pdf', 'relatorio_tamanho_bytes')
        """)
            == 0
        )
        assert (
            await driver.fetchval("""
            SELECT tgenabled FROM pg_trigger
            WHERE tgrelid='avaliacoes_tecnicas'::regclass
              AND tgname='tg_avaliacoes_tecnicas_imutavel'
        """)
            == b"O"
        )

    rodar(verificar)
