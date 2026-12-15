-- BE-S7-10 (RNF18, RNF11, RNF12; RF31, RF52, RF59): trilha única e imutável dos fluxos críticos.
--
-- Cada evento diz quem fez, o que fez, quando (UTC), em qual registro e, quando cabe, os valores de
-- antes e de depois. É gravado na mesma transação da operação: ou os dois valem, ou nenhum.
--
-- Sem chaves estrangeiras de propósito: o evento sobrevive à exclusão da edição, da equipe ou da
-- conta, e a trilha nunca impede uma exclusão permitida. Pelo mesmo motivo a organização é copiada
-- para o evento: sem a edição, é ela que diz quem pode consultá-lo.

CREATE TYPE fluxo_auditoria AS ENUM (
    'EQUIPE',
    'PROPOSTA',
    'AVALIACAO',
    'RESULTADO',
    'FASE',
    'MENTORIA',
    'PREMIACAO',
    'EXPORTACAO',
    'PAINEL'
);

CREATE TABLE eventos_auditoria (
    id              uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    -- Ordem de gravação: eventos da mesma transação têm a mesma hora
    sequencia       bigint          NOT NULL GENERATED ALWAYS AS IDENTITY,
    organizacao_id  uuid,
    -- Vazio só no que não é de uma edição, como a conta de um mentor
    hackathon_id    uuid,
    fluxo           fluxo_auditoria NOT NULL,
    -- Texto, e não enum, para um fluxo novo criar ações sem outra migration
    acao            text            NOT NULL,
    -- Vazio quando a própria plataforma agiu, como na homologação automática da equipe
    ator_id         uuid,
    ator_papel      papel_usuario,
    referencia_tipo text            NOT NULL,
    referencia_id   uuid            NOT NULL,
    antes           jsonb,
    depois          jsonb,
    ocorrido_em     timestamp       NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    CONSTRAINT ck_eventos_auditoria_acao CHECK (acao ~ '^[A-Z][A-Z_]*$'),
    CONSTRAINT ck_eventos_auditoria_referencia CHECK (referencia_tipo ~ '^[A-Z][A-Z_]*$'),
    CONSTRAINT ck_eventos_auditoria_ator CHECK ((ator_id IS NULL) = (ator_papel IS NULL)),
    CONSTRAINT ck_eventos_auditoria_antes CHECK (antes IS NULL OR jsonb_typeof(antes) = 'object'),
    CONSTRAINT ck_eventos_auditoria_depois CHECK (depois IS NULL OR jsonb_typeof(depois) = 'object')
);

CREATE INDEX idx_eventos_auditoria_organizacao ON eventos_auditoria (organizacao_id, sequencia DESC);
CREATE INDEX idx_eventos_auditoria_edicao ON eventos_auditoria (hackathon_id, sequencia DESC);
CREATE INDEX idx_eventos_auditoria_referencia ON eventos_auditoria (referencia_id, sequencia DESC);
CREATE INDEX idx_eventos_auditoria_ator ON eventos_auditoria (ator_id, sequencia DESC);

-- A organização vem da edição quando quem grava não a informa.
CREATE FUNCTION fn_evento_auditoria_organizacao() RETURNS trigger AS $$
BEGIN
    IF NEW.organizacao_id IS NULL AND NEW.hackathon_id IS NOT NULL THEN
        SELECT h.organizacao_id INTO NEW.organizacao_id FROM hackathon h WHERE h.id = NEW.hackathon_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_evento_auditoria_organizacao
    BEFORE INSERT ON eventos_auditoria
    FOR EACH ROW EXECUTE FUNCTION fn_evento_auditoria_organizacao();

CREATE FUNCTION fn_evento_auditoria_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'evento de auditoria e imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_evento_auditoria_imutavel
    BEFORE UPDATE OR DELETE ON eventos_auditoria
    FOR EACH ROW EXECUTE FUNCTION fn_evento_auditoria_imutavel();

CREATE TRIGGER tg_evento_auditoria_truncate
    BEFORE TRUNCATE ON eventos_auditoria
    FOR EACH STATEMENT EXECUTE FUNCTION fn_evento_auditoria_imutavel();

-- O histórico da premiação (BE-S7-02) só recusava UPDATE. Passa a recusar também a exclusão direta;
-- a exclusão da própria edição continua levando o histórico junto (profundidade 2: o gatilho é
-- chamado pela cascata da chave estrangeira).
CREATE FUNCTION fn_evento_premiacao_sem_exclusao() RETURNS trigger AS $$
BEGIN
    IF pg_trigger_depth() > 1 THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'evento de premiacao e imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_evento_premiacao_sem_exclusao
    BEFORE DELETE ON eventos_premiacao
    FOR EACH ROW EXECUTE FUNCTION fn_evento_premiacao_sem_exclusao();

COMMENT ON TABLE eventos_auditoria IS
    'RNF18: trilha única dos fluxos críticos. Só recebe INSERT; sem dados secretos nem conteúdo de pareceres.';
