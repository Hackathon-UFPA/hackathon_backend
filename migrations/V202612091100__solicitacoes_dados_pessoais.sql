-- BE-S7-09: atendimento rastreável de pedidos do titular, sem exclusão automática.
CREATE TYPE tipo_solicitacao_dados AS ENUM ('ACESSO', 'EXCLUSAO');
CREATE TYPE situacao_solicitacao_dados AS ENUM ('ABERTA', 'RESPONDIDA');
CREATE TYPE evento_solicitacao_dados AS ENUM ('CRIADA', 'RESPONDIDA');

CREATE TABLE solicitacoes_dados_pessoais (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    protocolo text NOT NULL UNIQUE,
    usuario_id uuid NOT NULL REFERENCES usuarios (id) ON DELETE RESTRICT,
    hackathon_id uuid NOT NULL REFERENCES hackathon (id) ON DELETE RESTRICT,
    tipo tipo_solicitacao_dados NOT NULL,
    situacao situacao_solicitacao_dados NOT NULL DEFAULT 'ABERTA',
    criada_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    respondida_em timestamp,
    respondida_por uuid REFERENCES usuarios (id) ON DELETE RESTRICT,
    resposta text,
    CONSTRAINT ck_solicitacao_resposta_coerente CHECK (
        (situacao = 'ABERTA' AND respondida_em IS NULL
            AND respondida_por IS NULL AND resposta IS NULL)
        OR (situacao = 'RESPONDIDA' AND respondida_em IS NOT NULL
            AND respondida_por IS NOT NULL AND resposta IS NOT NULL
            AND length(btrim(resposta)) > 0)
    )
);

CREATE UNIQUE INDEX uq_solicitacao_dados_aberta
    ON solicitacoes_dados_pessoais (usuario_id, hackathon_id, tipo)
    WHERE situacao = 'ABERTA';
CREATE INDEX idx_solicitacoes_dados_edicao
    ON solicitacoes_dados_pessoais (hackathon_id, criada_em, id);
CREATE INDEX idx_solicitacoes_dados_titular
    ON solicitacoes_dados_pessoais (usuario_id, criada_em, id);

CREATE TABLE eventos_solicitacao_dados (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    solicitacao_id uuid NOT NULL REFERENCES solicitacoes_dados_pessoais (id) ON DELETE RESTRICT,
    tipo evento_solicitacao_dados NOT NULL,
    ator_id uuid NOT NULL REFERENCES usuarios (id) ON DELETE RESTRICT,
    ocorrido_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    mensagem text NOT NULL CHECK (length(btrim(mensagem)) > 0),
    CONSTRAINT uq_evento_solicitacao_tipo UNIQUE (solicitacao_id, tipo)
);

CREATE FUNCTION fn_evento_solicitacao_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'historico de solicitacao de dados e imutavel'
        USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_evento_solicitacao_imutavel
    BEFORE UPDATE OR DELETE ON eventos_solicitacao_dados
    FOR EACH ROW EXECUTE FUNCTION fn_evento_solicitacao_imutavel();
