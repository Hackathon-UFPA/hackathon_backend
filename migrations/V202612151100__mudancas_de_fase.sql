-- BE-S7-05 (RF59, RN07, RN09, RN14, RN15, RNF13): histórico das mudanças de fase da edição.
--
-- Cada mudança de status (transição ou reabertura das inscrições) e cada prorrogação de prazo
-- grava uma linha com quem fez, quando (UTC do servidor), de onde para onde e a justificativa.
-- A justificativa fica aqui, e não na trilha de auditoria, que não guarda texto livre.

CREATE TYPE fase_do_edital AS ENUM ('INSCRICOES', 'HOMOLOGACAO', 'PROPOSTAS');
CREATE TYPE tipo_mudanca_de_fase AS ENUM ('TRANSICAO', 'REABERTURA', 'PRORROGACAO');

CREATE TABLE mudancas_de_fase (
    id              uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id    uuid                 NOT NULL REFERENCES hackathon (id),
    usuario_id      uuid                 NOT NULL REFERENCES usuarios (id),
    tipo            tipo_mudanca_de_fase NOT NULL,
    status_anterior status_hackathon     NOT NULL,
    status_novo     status_hackathon     NOT NULL,
    -- Só prorrogação e reabertura mexem em prazo: a fase e o fim antes e depois
    fase            fase_do_edital,
    fim_anterior    timestamp,
    fim_novo        timestamp,
    justificativa   text,
    criada_em       timestamp            NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    CONSTRAINT ck_mudancas_de_fase_justificativa
        CHECK (justificativa IS NULL OR length(btrim(justificativa)) BETWEEN 1 AND 1000),
    CONSTRAINT ck_mudancas_de_fase_tipo CHECK (
        CASE tipo
            WHEN 'TRANSICAO' THEN status_anterior <> status_novo
                AND fase IS NULL AND fim_anterior IS NULL AND fim_novo IS NULL
            WHEN 'REABERTURA' THEN status_anterior = 'INSCRICOES_ENCERRADAS'
                AND status_novo = 'INSCRICOES' AND fase = 'INSCRICOES'
                AND fim_novo IS NOT NULL AND justificativa IS NOT NULL
            WHEN 'PRORROGACAO' THEN status_anterior = status_novo AND fase IS NOT NULL
                AND fim_anterior IS NOT NULL AND fim_novo > fim_anterior
                AND justificativa IS NOT NULL
        END
    )
);

CREATE INDEX idx_mudancas_de_fase_edicao ON mudancas_de_fase (hackathon_id, criada_em DESC, id);
CREATE INDEX idx_mudancas_de_fase_usuario ON mudancas_de_fase (usuario_id);

-- É registro de auditoria da edição: nada se altera nem se apaga.
CREATE FUNCTION fn_mudancas_de_fase_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'historico de fases e imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_mudancas_de_fase_imutavel
    BEFORE UPDATE OR DELETE ON mudancas_de_fase
    FOR EACH ROW EXECUTE FUNCTION fn_mudancas_de_fase_imutavel();

COMMENT ON TABLE mudancas_de_fase IS
    'RF59: quem mudou a fase da edição, quando, de onde para onde e por quê. Imutável.';
