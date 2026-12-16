-- BE-S7-07 (RF62, RF60, RNF15, RNF16, RNF17): comunicados direcionados a públicos e grupos.
-- Os valores novos dos enums (COMUNICADO e COMUNICACAO) só são usados a partir da aplicação:
-- um valor acrescentado não pode ser usado na mesma transação em que nasce.
-- referencia_tipo de notificacoes e eventos_auditoria é texto livre (ou com CHECK de formato),
-- então o tipo de referência COMUNICADO não precisa de alteração.

ALTER TYPE tipo_notificacao ADD VALUE 'COMUNICADO';
ALTER TYPE fluxo_auditoria ADD VALUE 'COMUNICACAO';

CREATE TYPE estado_comunicado AS ENUM ('RASCUNHO', 'AGENDADO', 'PUBLICADO', 'CANCELADO');

CREATE TABLE comunicados (
    id                        uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    -- RESTRICT: a edição com comunicado não é apagada em silêncio (o histórico é de interesse)
    hackathon_id              uuid        NOT NULL REFERENCES hackathon (id) ON DELETE RESTRICT,
    criado_por                uuid        NOT NULL REFERENCES usuarios (id),
    titulo                    text        NOT NULL,
    corpo                     text        NOT NULL,
    segmento                  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    canais                    text[]      NOT NULL DEFAULT ARRAY['PLATAFORMA'],
    estado                    estado_comunicado NOT NULL DEFAULT 'RASCUNHO',
    agendado_para             timestamptz,
    agendado_por              uuid        REFERENCES usuarios (id),
    publicado_em              timestamptz,
    publicado_por             uuid        REFERENCES usuarios (id),
    cancelado_em              timestamptz,
    cancelado_por             uuid        REFERENCES usuarios (id),
    -- Preenchidos juntos, uma única vez, na primeira tentativa de publicar
    destinatarios_fixados_em  timestamptz,
    total_destinatarios       integer,
    corrige_comunicado_id     uuid        REFERENCES comunicados (id),
    criado_em                 timestamptz NOT NULL DEFAULT now(),
    atualizado_em             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_comunicados_titulo CHECK (char_length(btrim(titulo)) BETWEEN 1 AND 150),
    CONSTRAINT ck_comunicados_corpo CHECK (char_length(btrim(corpo)) BETWEEN 1 AND 5000),
    CONSTRAINT ck_comunicados_segmento CHECK (jsonb_typeof(segmento) = 'object'),
    -- E-mail de comunicado depende de decisão do grupo: por ora só a plataforma
    CONSTRAINT ck_comunicados_canais CHECK (canais = ARRAY['PLATAFORMA']),
    CONSTRAINT ck_comunicados_agendado CHECK (estado <> 'AGENDADO' OR agendado_para IS NOT NULL),
    CONSTRAINT ck_comunicados_publicado CHECK (
        estado <> 'PUBLICADO' OR (publicado_em IS NOT NULL AND destinatarios_fixados_em IS NOT NULL)
    ),
    CONSTRAINT ck_comunicados_cancelado CHECK (estado <> 'CANCELADO' OR cancelado_em IS NOT NULL),
    CONSTRAINT ck_comunicados_fixacao CHECK (
        (destinatarios_fixados_em IS NULL) = (total_destinatarios IS NULL)
        AND (total_destinatarios IS NULL OR total_destinatarios >= 1)
    ),
    CONSTRAINT ck_comunicados_correcao CHECK (corrige_comunicado_id IS DISTINCT FROM id)
);

CREATE INDEX ix_comunicados_edicao ON comunicados (hackathon_id, criado_em DESC, id);
CREATE INDEX ix_comunicados_agendados ON comunicados (agendado_para) WHERE estado = 'AGENDADO';

-- Destinatários resolvidos na primeira tentativa de publicar. Só recebe INSERT: o conjunto não muda.
-- A ligação com o aviso é a chave comunicado:{id} em notificacoes (por usuário).
CREATE TABLE comunicado_destinatarios (
    comunicado_id uuid        NOT NULL REFERENCES comunicados (id) ON DELETE RESTRICT,
    usuario_id    uuid        NOT NULL REFERENCES usuarios (id) ON DELETE CASCADE,
    criado_em     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (comunicado_id, usuario_id)
);

CREATE INDEX ix_comunicado_destinatarios_usuario ON comunicado_destinatarios (usuario_id);

CREATE FUNCTION fn_comunicado_protegido() RETURNS trigger AS $$
BEGIN
    IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
        RAISE EXCEPTION 'comunicado nao pode ser apagado' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.estado IN ('PUBLICADO', 'CANCELADO') THEN
        RAISE EXCEPTION 'comunicado publicado ou cancelado e imutavel'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.id <> OLD.id
       OR NEW.hackathon_id <> OLD.hackathon_id
       OR NEW.criado_por <> OLD.criado_por
       OR NEW.criado_em <> OLD.criado_em
       OR NEW.corrige_comunicado_id IS DISTINCT FROM OLD.corrige_comunicado_id THEN
        RAISE EXCEPTION 'origem do comunicado nao pode mudar' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.destinatarios_fixados_em IS NOT NULL AND (
           NEW.titulo <> OLD.titulo
           OR NEW.corpo <> OLD.corpo
           OR NEW.segmento <> OLD.segmento
           OR NEW.canais <> OLD.canais
           OR NEW.destinatarios_fixados_em IS DISTINCT FROM OLD.destinatarios_fixados_em
           OR NEW.total_destinatarios IS DISTINCT FROM OLD.total_destinatarios
           OR NEW.estado = 'CANCELADO') THEN
        RAISE EXCEPTION 'comunicado com destinatarios fixados nao pode mudar'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.estado = 'AGENDADO' AND NEW.estado = 'RASCUNHO' THEN
        RAISE EXCEPTION 'comunicado agendado nao volta a rascunho' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_comunicado_protegido
    BEFORE UPDATE OR DELETE ON comunicados
    FOR EACH ROW EXECUTE FUNCTION fn_comunicado_protegido();

CREATE TRIGGER tg_comunicado_sem_truncate
    BEFORE TRUNCATE ON comunicados
    FOR EACH STATEMENT EXECUTE FUNCTION fn_comunicado_protegido();

-- A exclusão de um usuário (cascata da chave estrangeira, profundidade 2) leva a linha dele
-- embora; qualquer exclusão ou alteração direta é recusada.
CREATE FUNCTION fn_comunicado_destinatario_protegido() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' AND pg_trigger_depth() > 1 THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'destinatario de comunicado e imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_comunicado_destinatario_protegido
    BEFORE UPDATE OR DELETE ON comunicado_destinatarios
    FOR EACH ROW EXECUTE FUNCTION fn_comunicado_destinatario_protegido();

CREATE TRIGGER tg_comunicado_destinatario_sem_truncate
    BEFORE TRUNCATE ON comunicado_destinatarios
    FOR EACH STATEMENT EXECUTE FUNCTION fn_comunicado_destinatario_protegido();

COMMENT ON TABLE comunicados IS
    'RF62: comunicados da edição. Publicado ou cancelado não muda nem é apagado; correção é novo comunicado.';
COMMENT ON TABLE comunicado_destinatarios IS
    'Conjunto fixado na primeira tentativa de publicar. Só INSERT; nunca exposto aos demais destinatários.';
