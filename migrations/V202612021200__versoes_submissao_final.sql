-- BE-S6-08: artefatos residem somente nas versões; a entrega permanece estável.
ALTER TABLE submissoes_finais ADD CONSTRAINT uq_submissao_final_identidade
    UNIQUE(entrega_id, submissao_id);
CREATE TABLE versoes_submissao_final (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entrega_id uuid NOT NULL REFERENCES submissoes_finais(entrega_id),
    submissao_id uuid NOT NULL REFERENCES submissoes_finais(submissao_id),
    numero integer NOT NULL CHECK (numero > 0),
    repositorio_url varchar(2048) NOT NULL,
    repositorio_validado_em timestamptz NOT NULL,
    relatorio_pdf bytea NOT NULL,
    relatorio_tamanho_bytes integer GENERATED ALWAYS AS (octet_length(relatorio_pdf)) STORED
        NOT NULL CHECK (relatorio_tamanho_bytes BETWEEN 1 AND 10485760),
    enviado_por uuid NOT NULL REFERENCES usuarios(id),
    enviado_em timestamptz NOT NULL,
    data_limite_no_envio timestamptz NOT NULL,
    protocolo uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    chave_idempotencia varchar(128),
    conteudo_hash varchar(64) NOT NULL,
    UNIQUE(entrega_id, numero), UNIQUE(enviado_por, chave_idempotencia),
    UNIQUE(id, submissao_id),
    CONSTRAINT fk_versao_final_identidade FOREIGN KEY(entrega_id, submissao_id)
        REFERENCES submissoes_finais(entrega_id, submissao_id),
    CHECK (enviado_em <= data_limite_no_envio)
);
INSERT INTO versoes_submissao_final (
    entrega_id, submissao_id, numero, repositorio_url, repositorio_validado_em,
    relatorio_pdf, enviado_por, enviado_em, data_limite_no_envio, conteudo_hash
)
SELECT s.entrega_id, s.submissao_id, 1, s.repositorio_url, s.repositorio_validado_em,
       s.relatorio_pdf, e.enviado_por, e.enviado_em, e.data_limite_no_envio, 'legado'
FROM submissoes_finais s JOIN entregas_mentoria e ON e.id = s.entrega_id;

ALTER TABLE submissoes_finais
    DROP COLUMN repositorio_url, DROP COLUMN repositorio_validado_em,
    DROP COLUMN relatorio_tamanho_bytes, DROP COLUMN relatorio_pdf,
    ADD COLUMN versao_avaliacao_id uuid,
    ADD CONSTRAINT uq_submissao_final_versao_fixada UNIQUE(submissao_id, versao_avaliacao_id),
    ADD CONSTRAINT fk_submissao_final_versao_fixada
        FOREIGN KEY(versao_avaliacao_id, submissao_id)
        REFERENCES versoes_submissao_final(id, submissao_id);

ALTER TABLE avaliacoes_tecnicas DISABLE TRIGGER tg_avaliacoes_tecnicas_imutavel;
ALTER TABLE avaliacoes_tecnicas ADD COLUMN versao_id uuid;
UPDATE submissoes_finais s SET versao_avaliacao_id = v.id
FROM versoes_submissao_final v
WHERE v.submissao_id = s.submissao_id
  AND EXISTS (SELECT 1 FROM avaliacoes_tecnicas a WHERE a.submissao_id = s.submissao_id);
UPDATE avaliacoes_tecnicas a SET versao_id = s.versao_avaliacao_id
FROM submissoes_finais s WHERE s.submissao_id = a.submissao_id;
ALTER TABLE avaliacoes_tecnicas
    ALTER COLUMN versao_id SET NOT NULL,
    ADD CONSTRAINT fk_avaliacao_tecnica_versao_fixada
        FOREIGN KEY(submissao_id, versao_id)
        REFERENCES submissoes_finais(submissao_id, versao_avaliacao_id);
ALTER TABLE avaliacoes_tecnicas ENABLE TRIGGER tg_avaliacoes_tecnicas_imutavel;

CREATE TABLE verificacoes_repositorio_final (
    versao_id uuid PRIMARY KEY REFERENCES versoes_submissao_final(id),
    verificado_em timestamptz NOT NULL,
    estado varchar(32) NOT NULL CHECK (
        estado IN ('ACESSIVEL', 'INDISPONIVEL_RESTRITO', 'FALHA_TEMPORARIA')
    )
);

CREATE FUNCTION fn_versao_final_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'versao_submissao_final_imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER tg_versao_final_imutavel BEFORE UPDATE OR DELETE ON versoes_submissao_final
    FOR EACH ROW EXECUTE FUNCTION fn_versao_final_imutavel();
CREATE TRIGGER tg_versao_final_truncate BEFORE TRUNCATE ON versoes_submissao_final
    FOR EACH STATEMENT EXECUTE FUNCTION fn_versao_final_imutavel();

CREATE FUNCTION fn_versao_avaliacao_fixa() RETURNS trigger AS $$
BEGIN
    IF OLD.versao_avaliacao_id IS NOT NULL AND
       NEW.versao_avaliacao_id IS DISTINCT FROM OLD.versao_avaliacao_id THEN
        RAISE EXCEPTION 'versao_avaliacao_fixa' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER tg_versao_avaliacao_fixa BEFORE UPDATE ON submissoes_finais
    FOR EACH ROW EXECUTE FUNCTION fn_versao_avaliacao_fixa();
