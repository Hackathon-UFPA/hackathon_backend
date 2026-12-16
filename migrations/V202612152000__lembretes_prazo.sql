-- BE-S7-06: registro verificável das rodadas do agendador de lembretes de prazo (RF60, RF61).
-- Só rodadas com avisos a enviar ou com falhas são gravadas; rodadas vazias vão apenas para o log.
-- O tipo PRAZO já existe em tipo_notificacao, e a deduplicação usa o UNIQUE de notificacoes.

CREATE TABLE execucoes_lembrete (
    id                uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id      uuid        NOT NULL REFERENCES hackathon (id) ON DELETE CASCADE,
    origem            text        NOT NULL,
    referencia_agora  timestamptz NOT NULL,
    iniciada_em       timestamptz NOT NULL DEFAULT now(),
    concluida_em      timestamptz NOT NULL DEFAULT now(),
    candidatos        integer     NOT NULL DEFAULT 0,
    enviados          integer     NOT NULL DEFAULT 0,
    falhas            integer     NOT NULL DEFAULT 0,
    erro              text,
    CONSTRAINT ck_execucoes_lembrete_origem CHECK (origem IN ('AGENDADOR', 'MANUAL')),
    CONSTRAINT ck_execucoes_lembrete_contagens CHECK (
        candidatos >= 0 AND enviados >= 0 AND falhas >= 0
    ),
    CONSTRAINT ck_execucoes_lembrete_erro CHECK (erro IS NULL OR char_length(erro) <= 500)
);

CREATE INDEX ix_execucoes_lembrete_edicao ON execucoes_lembrete (hackathon_id, iniciada_em DESC, id);
