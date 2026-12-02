-- BE-S6-05 (RF43, RF38, RF60, RN16, Q30): chat privado equipe–mentor com histórico.
-- Mensagens são imutáveis (só inserção). Cada usuário tem um ponteiro de leitura por equipe,
-- a única tabela mutável. O envio toma um lock por equipe (pg_advisory_xact_lock), então dentro
-- de uma equipe a ordem de `seq` é a ordem de commit e o cursor nunca perde mensagem.
-- Q30 (pendente): guardar tudo, sem apagar e sem moderação.
CREATE TABLE mensagens_chat_mentoria (
    id uuid PRIMARY KEY,
    -- Cursor de paginação e de polling. Único em toda a tabela, crescente por equipe.
    seq bigint GENERATED ALWAYS AS IDENTITY,
    equipe_id uuid NOT NULL,
    hackathon_id uuid NOT NULL,
    autor_id uuid NOT NULL REFERENCES usuarios(id),
    -- Vínculo vigente do mentor, só quando o autor é o mentor. Não é exposto pela API.
    atribuicao_id uuid REFERENCES atribuicoes_mentor(id),
    conteudo text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    chave_idempotencia varchar(128),
    CONSTRAINT uq_mensagens_chat_mentoria_seq UNIQUE (seq),
    CONSTRAINT fk_mensagens_chat_mentoria_equipe_edicao FOREIGN KEY (equipe_id, hackathon_id)
        REFERENCES equipes(id, hackathon_id),
    CONSTRAINT uq_mensagens_chat_mentoria_autor_chave UNIQUE (autor_id, chave_idempotencia),
    CONSTRAINT ck_mensagens_chat_mentoria_conteudo CHECK (length(btrim(conteudo)) BETWEEN 1 AND 2000),
    CONSTRAINT ck_mensagens_chat_mentoria_chave CHECK (
        chave_idempotencia IS NULL OR length(chave_idempotencia) BETWEEN 1 AND 128
    )
);

CREATE INDEX ix_mensagens_chat_mentoria_equipe_seq ON mensagens_chat_mentoria (equipe_id, seq DESC);
-- Limite de envio: mensagens recentes do autor.
CREATE INDEX ix_mensagens_chat_mentoria_autor ON mensagens_chat_mentoria (autor_id, criado_em);

-- Append-only: a API não tem UPDATE nem DELETE, e o banco recusa os dois. As chaves estrangeiras
-- não têm ON DELETE CASCADE: apagar equipe, usuário ou atribuição com mensagens falha.
CREATE FUNCTION bloquear_alteracao_chat_mentoria() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'mensagens_chat_mentoria é imutável: % não é permitido', TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_mensagens_chat_mentoria_imutavel
    BEFORE UPDATE OR DELETE ON mensagens_chat_mentoria
    FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_chat_mentoria();

-- Ponteiro de leitura: um por usuário e equipe, que só avança.
-- Não lidas = mensagens com seq maior que `ultima_seq_lida` e autor diferente do usuário.
CREATE TABLE leituras_chat_mentoria (
    equipe_id uuid NOT NULL REFERENCES equipes(id),
    usuario_id uuid NOT NULL REFERENCES usuarios(id),
    ultima_seq_lida bigint NOT NULL DEFAULT 0,
    atualizada_em timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (equipe_id, usuario_id),
    CONSTRAINT ck_leituras_chat_mentoria_seq CHECK (ultima_seq_lida >= 0)
);

CREATE INDEX ix_leituras_chat_mentoria_usuario ON leituras_chat_mentoria (usuario_id);

COMMENT ON TABLE mensagens_chat_mentoria IS 'Mensagens do chat equipe–mentor (append-only); `seq` é o cursor';
COMMENT ON COLUMN mensagens_chat_mentoria.atribuicao_id IS 'Vínculo vigente do mentor autor; não exposto na API';
COMMENT ON TABLE leituras_chat_mentoria IS 'Ponteiro de leitura do chat por usuário e equipe; só avança';
