-- BE-S6-10 (RF16, RF48, RF49, RN10 a RN13, RN20): avaliação técnica dos projetos finais.
-- Fica separada de `avaliacoes`, que é da avaliação científica das propostas.

CREATE TYPE classificacao_projeto_final AS ENUM (
    'IDEIAS_INOVADORAS', 'PRODUTOS_STARTUPS', 'NAO_APROVADO'
);

-- Uma avaliação por avaliador e projeto. Reaproveita o tipo status_avaliacao (RASCUNHO/ENVIADA).
CREATE TABLE avaliacoes_tecnicas (
    id            uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    submissao_id  uuid      NOT NULL,
    equipe_id     uuid      NOT NULL,
    hackathon_id  uuid      NOT NULL,
    avaliador_id  uuid      NOT NULL REFERENCES usuarios (id),
    rubrica_id    uuid      NOT NULL REFERENCES rubricas (id),
    status        status_avaliacao NOT NULL DEFAULT 'RASCUNHO',
    nota_final    numeric(5, 2),
    parecer       text,
    classificacao classificacao_projeto_final,
    criado_em     timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    atualizado_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    enviada_em    timestamp,
    CONSTRAINT fk_avaliacoes_tecnicas_submissao_equipe_edicao
        FOREIGN KEY (submissao_id, equipe_id, hackathon_id)
        REFERENCES submissoes (id, equipe_id, hackathon_id),
    CONSTRAINT uq_avaliacoes_tecnicas_submissao_avaliador UNIQUE (submissao_id, avaliador_id),
    -- Enviada exige nota, parecer com texto, classificação única e data; rascunho não tem nota.
    CONSTRAINT ck_avaliacoes_tecnicas_envio CHECK (
        (status = 'RASCUNHO' AND nota_final IS NULL AND enviada_em IS NULL)
        OR (
            status = 'ENVIADA'
            AND nota_final IS NOT NULL
            AND enviada_em IS NOT NULL
            AND classificacao IS NOT NULL
            AND length(btrim(parecer)) > 0
        )
    )
);

CREATE INDEX idx_avaliacoes_tecnicas_hackathon_id ON avaliacoes_tecnicas (hackathon_id);
CREATE INDEX idx_avaliacoes_tecnicas_avaliador_id ON avaliacoes_tecnicas (avaliador_id);

CREATE TABLE notas_criterio_avaliacao_tecnica (
    id           uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    avaliacao_id uuid    NOT NULL REFERENCES avaliacoes_tecnicas (id) ON DELETE CASCADE,
    criterio_id  uuid    NOT NULL REFERENCES criterios_rubrica (id),
    nota         numeric NOT NULL,
    CONSTRAINT uq_notas_avaliacao_tecnica_criterio UNIQUE (avaliacao_id, criterio_id)
);

-- A avaliação técnica só usa a rubrica PROJETO_FINAL da mesma edição.
CREATE FUNCTION fn_avaliacao_tecnica_usa_rubrica_do_projeto_final() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM rubricas
        WHERE id = NEW.rubrica_id AND hackathon_id = NEW.hackathon_id AND fase = 'PROJETO_FINAL'
    ) THEN
        RAISE EXCEPTION 'avaliacao_tecnica_rubrica: use a rubrica PROJETO_FINAL da mesma edição'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_avaliacoes_tecnicas_rubrica
    BEFORE INSERT OR UPDATE OF rubrica_id, hackathon_id ON avaliacoes_tecnicas
    FOR EACH ROW EXECUTE FUNCTION fn_avaliacao_tecnica_usa_rubrica_do_projeto_final();

-- Imutabilidade (RN12): avaliação enviada não muda, nem suas notas.
CREATE FUNCTION fn_avaliacao_tecnica_enviada_imutavel() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'ENVIADA' THEN
        RAISE EXCEPTION 'avaliacao_tecnica_imutavel: avaliação técnica enviada não pode mudar'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_avaliacoes_tecnicas_imutavel
    BEFORE UPDATE ON avaliacoes_tecnicas
    FOR EACH ROW EXECUTE FUNCTION fn_avaliacao_tecnica_enviada_imutavel();

CREATE FUNCTION fn_nota_de_avaliacao_tecnica_enviada() RETURNS trigger AS $$
BEGIN
    -- Na exclusão em cascata a avaliação já não existe: a consulta não acha nada e libera.
    IF EXISTS (
        SELECT 1 FROM avaliacoes_tecnicas
        WHERE status = 'ENVIADA'
          AND id IN (
              CASE WHEN TG_OP <> 'DELETE' THEN NEW.avaliacao_id END,
              CASE WHEN TG_OP <> 'INSERT' THEN OLD.avaliacao_id END
          )
    ) THEN
        RAISE EXCEPTION 'avaliacao_tecnica_imutavel: notas de avaliação enviada não podem mudar'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_notas_avaliacao_tecnica_imutavel
    BEFORE INSERT OR UPDATE OR DELETE ON notas_criterio_avaliacao_tecnica
    FOR EACH ROW EXECUTE FUNCTION fn_nota_de_avaliacao_tecnica_enviada();

COMMENT ON TABLE avaliacoes_tecnicas IS
    'Avaliação do projeto final pelo Comitê Técnico (BE-S6-10). Enviada é imutável.';
COMMENT ON COLUMN avaliacoes_tecnicas.nota_final IS
    'Média ponderada calculada pelo backend, normalizada para 0 a 10 (mesma hipótese da científica).';
