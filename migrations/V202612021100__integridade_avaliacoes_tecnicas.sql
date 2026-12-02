-- Mantém o checksum de V202612021000 e preserva avaliações existentes.
ALTER TABLE designacoes_projeto_final
    ADD COLUMN motivo_substituicao text,
    ADD COLUMN substitui_designacao_id uuid REFERENCES designacoes_projeto_final (id),
    ADD CONSTRAINT uq_designacoes_projeto_final_substituicao UNIQUE (substitui_designacao_id),
    ADD CONSTRAINT uq_designacoes_projeto_final_identidade
        UNIQUE (id, submissao_id, equipe_id, hackathon_id, avaliador_id),
    ADD CONSTRAINT ck_designacoes_projeto_final_motivo CHECK (
        motivo_substituicao IS NULL OR (
            motivo_substituicao ~ '[^[:space:]]'
            AND removida_em IS NOT NULL AND removida_por IS NOT NULL
        )
    );

ALTER TABLE avaliacoes_tecnicas ADD COLUMN designacao_id uuid;

-- O vínculo histórico é preenchido sob a trava do DDL, na mesma transação do Flyway.
-- Uma correspondência ambígua ou inexistente impede a migração.
DROP TRIGGER tg_avaliacoes_tecnicas_imutavel ON avaliacoes_tecnicas;
UPDATE avaliacoes_tecnicas a
SET designacao_id = (
    SELECT d.id
    FROM designacoes_projeto_final d
    WHERE (d.submissao_id, d.equipe_id, d.hackathon_id, d.avaliador_id) =
          (a.submissao_id, a.equipe_id, a.hackathon_id, a.avaliador_id)
      AND d.atribuido_em <= a.atualizado_em
      AND (d.removida_em IS NULL OR d.removida_em > a.atualizado_em)
);

ALTER TABLE avaliacoes_tecnicas
    ALTER COLUMN designacao_id SET NOT NULL,
    DROP CONSTRAINT uq_avaliacoes_tecnicas_submissao_avaliador,
    ADD CONSTRAINT uq_avaliacoes_tecnicas_designacao UNIQUE (designacao_id),
    ADD CONSTRAINT fk_avaliacoes_tecnicas_designacao
        FOREIGN KEY (designacao_id, submissao_id, equipe_id, hackathon_id, avaliador_id)
        REFERENCES designacoes_projeto_final (id, submissao_id, equipe_id, hackathon_id, avaliador_id),
    DROP CONSTRAINT ck_avaliacoes_tecnicas_envio,
    ADD CONSTRAINT ck_avaliacoes_tecnicas_envio CHECK (
        (status = 'RASCUNHO' AND nota_final IS NULL AND enviada_em IS NULL)
        OR (
            status = 'ENVIADA'
            AND nota_final IS NOT NULL AND nota_final BETWEEN 0 AND 10
            AND classificacao IS NOT NULL AND enviada_em IS NOT NULL
            AND parecer IS NOT NULL AND parecer ~ '[^[:space:]]'
        )
    );

CREATE OR REPLACE FUNCTION fn_avaliacao_tecnica_enviada_imutavel() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'ENVIADA' THEN
        RAISE EXCEPTION 'avaliacao_tecnica_imutavel: avaliação técnica enviada não pode mudar'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    IF (NEW.id, NEW.designacao_id, NEW.rubrica_id)
        IS DISTINCT FROM (OLD.id, OLD.designacao_id, OLD.rubrica_id)
    THEN
        RAISE EXCEPTION 'avaliacao_tecnica_identidade: designação e rubrica são fixas'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_avaliacoes_tecnicas_imutavel
    BEFORE UPDATE OR DELETE ON avaliacoes_tecnicas
    FOR EACH ROW EXECUTE FUNCTION fn_avaliacao_tecnica_enviada_imutavel();

CREATE FUNCTION fn_proteger_truncate_avaliacoes_tecnicas() RETURNS trigger AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM avaliacoes_tecnicas WHERE status = 'ENVIADA') THEN
        RAISE EXCEPTION 'avaliacao_tecnica_imutavel: truncamento apagaria avaliações enviadas'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_avaliacoes_tecnicas_proteger_truncate
    BEFORE TRUNCATE ON avaliacoes_tecnicas
    FOR EACH STATEMENT EXECUTE FUNCTION fn_proteger_truncate_avaliacoes_tecnicas();

CREATE TRIGGER tg_notas_avaliacao_tecnica_proteger_truncate
    BEFORE TRUNCATE ON notas_criterio_avaliacao_tecnica
    FOR EACH STATEMENT EXECUTE FUNCTION fn_proteger_truncate_avaliacoes_tecnicas();

-- A publicação torna a rubrica e seus critérios imutáveis pelos gatilhos da RN09.
CREATE OR REPLACE FUNCTION fn_avaliacao_tecnica_usa_rubrica_do_projeto_final()
RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM rubricas
        WHERE id = NEW.rubrica_id AND hackathon_id = NEW.hackathon_id
          AND fase = 'PROJETO_FINAL' AND publicada_em IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'avaliacao_tecnica_rubrica: use a rubrica PROJETO_FINAL publicada da edição'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fn_nota_de_avaliacao_tecnica_enviada() RETURNS trigger AS $$
DECLARE
    ids uuid[];
    aval avaliacoes_tecnicas%ROWTYPE;
BEGIN
    CASE TG_OP
        WHEN 'INSERT' THEN ids := ARRAY[NEW.avaliacao_id];
        WHEN 'UPDATE' THEN ids := ARRAY[OLD.avaliacao_id, NEW.avaliacao_id];
        ELSE ids := ARRAY[OLD.avaliacao_id];
    END CASE;

    FOR aval IN
        SELECT * FROM avaliacoes_tecnicas WHERE id = ANY(ids) ORDER BY id FOR NO KEY UPDATE
    LOOP
        IF aval.status = 'ENVIADA' THEN
            RAISE EXCEPTION 'avaliacao_tecnica_imutavel: notas de avaliação enviada não podem mudar'
                USING ERRCODE = 'check_violation';
        END IF;
        IF TG_OP <> 'DELETE' AND aval.id = NEW.avaliacao_id AND NOT EXISTS (
            SELECT 1 FROM criterios_rubrica c
            WHERE c.id = NEW.criterio_id AND c.rubrica_id = aval.rubrica_id
              AND NEW.nota BETWEEN c.escala_min AND c.escala_max
        ) THEN
            RAISE EXCEPTION 'avaliacao_tecnica_criterio: critério fora da rubrica ou nota fora da escala'
                USING ERRCODE = 'check_violation';
        END IF;
        -- Versiona a linha pai junto com a nota. Um envio com snapshot anterior não pode
        -- validar notas obsoletas, mesmo quando o escritor usa REPEATABLE READ.
        UPDATE avaliacoes_tecnicas SET atualizado_em = atualizado_em WHERE id = aval.id;
    END LOOP;
    -- Na cascata de um rascunho, a linha pai já foi apagada e o laço não executa.
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION fn_validar_notas_tecnicas_completas(alvo uuid, rubrica uuid)
RETURNS void AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM criterios_rubrica WHERE rubrica_id = rubrica
    ) OR EXISTS (
        SELECT 1 FROM criterios_rubrica c
        WHERE c.rubrica_id = rubrica AND NOT EXISTS (
            SELECT 1 FROM notas_criterio_avaliacao_tecnica n
            WHERE n.avaliacao_id = alvo AND n.criterio_id = c.id
        )
    ) THEN
        RAISE EXCEPTION 'avaliacao_tecnica_notas: informe uma nota para cada critério da rubrica'
            USING ERRCODE = 'check_violation';
    END IF;
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION fn_avaliacao_tecnica_notas_completas() RETURNS trigger AS $$
BEGIN
    IF NEW.status = 'ENVIADA' THEN
        PERFORM fn_validar_notas_tecnicas_completas(NEW.id, NEW.rubrica_id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_avaliacoes_tecnicas_notas_completas
    BEFORE INSERT OR UPDATE OF status ON avaliacoes_tecnicas
    FOR EACH ROW EXECUTE FUNCTION fn_avaliacao_tecnica_notas_completas();

-- Valida o legado sem corrigir pareceres, notas ou classificações automaticamente.
DO $$
DECLARE
    aval record;
BEGIN
    IF EXISTS (
        SELECT 1 FROM avaliacoes_tecnicas a JOIN rubricas r ON r.id = a.rubrica_id
        WHERE r.hackathon_id <> a.hackathon_id OR r.fase <> 'PROJETO_FINAL'
           OR r.publicada_em IS NULL
    ) OR EXISTS (
        SELECT 1 FROM notas_criterio_avaliacao_tecnica n
        JOIN avaliacoes_tecnicas a ON a.id = n.avaliacao_id
        JOIN criterios_rubrica c ON c.id = n.criterio_id
        WHERE c.rubrica_id <> a.rubrica_id OR n.nota NOT BETWEEN c.escala_min AND c.escala_max
    ) THEN
        RAISE EXCEPTION 'avaliações técnicas legadas exigem regularização de rubrica ou critérios'
            USING ERRCODE = 'check_violation';
    END IF;
    FOR aval IN SELECT id, rubrica_id FROM avaliacoes_tecnicas WHERE status = 'ENVIADA'
    LOOP
        PERFORM fn_validar_notas_tecnicas_completas(aval.id, aval.rubrica_id);
    END LOOP;
END;
$$;
