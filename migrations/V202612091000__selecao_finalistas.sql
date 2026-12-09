-- BE-S7-01: decisão independente do resultado final homologado.
ALTER TYPE tipo_notificacao ADD VALUE 'FINALISTA';

CREATE TYPE estado_selecao_finalistas AS ENUM ('CONCLUIDA');
CREATE TYPE estado_finalista AS ENUM ('SELECIONADO');
CREATE TYPE formato_apresentacao_finalista AS ENUM ('PRESENCIAL', 'ONLINE', 'HIBRIDO');

-- Chaves compostas impedem misturar retratos de edições ou trilhas diferentes.
ALTER TABLE homologacoes_resultado_final
    ADD CONSTRAINT uq_homologacoes_resultado_final_id_hackathon UNIQUE (id, hackathon_id);
ALTER TABLE resultados_projeto_final
    ADD CONSTRAINT uq_resultados_projeto_final_origem_finalista
    UNIQUE (id, homologacao_id, trilha_codigo, posicao);

CREATE TABLE selecoes_finalistas (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid NOT NULL UNIQUE,
    homologacao_id uuid NOT NULL UNIQUE,
    estado estado_selecao_finalistas NOT NULL DEFAULT 'CONCLUIDA',
    decidido_por uuid NOT NULL REFERENCES usuarios (id),
    decidido_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    hash_requisicao text NOT NULL,
    total_notificacoes integer NOT NULL CHECK (total_notificacoes >= 0),
    CONSTRAINT fk_selecao_finalistas_homologacao_edicao
        FOREIGN KEY (homologacao_id, hackathon_id)
        REFERENCES homologacoes_resultado_final (id, hackathon_id)
);

CREATE TABLE trilhas_selecao_finalistas (
    selecao_id uuid NOT NULL REFERENCES selecoes_finalistas (id) ON DELETE CASCADE,
    codigo text NOT NULL,
    titulo text NOT NULL,
    quantidade integer NOT NULL CHECK (quantidade > 0),
    PRIMARY KEY (selecao_id, codigo)
);

CREATE TABLE finalistas (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    selecao_id uuid NOT NULL REFERENCES selecoes_finalistas (id) ON DELETE CASCADE,
    homologacao_id uuid NOT NULL,
    resultado_final_id uuid NOT NULL UNIQUE,
    trilha_codigo text NOT NULL,
    posicao integer NOT NULL CHECK (posicao > 0),
    estado estado_finalista NOT NULL DEFAULT 'SELECIONADO',
    apresentacao_em timestamp NOT NULL,
    local_ou_link text NOT NULL CHECK (length(btrim(local_ou_link)) > 0),
    formato formato_apresentacao_finalista NOT NULL,
    CONSTRAINT fk_finalista_trilha FOREIGN KEY (selecao_id, trilha_codigo)
        REFERENCES trilhas_selecao_finalistas (selecao_id, codigo),
    CONSTRAINT fk_finalista_resultado_oficial
        FOREIGN KEY (resultado_final_id, homologacao_id, trilha_codigo, posicao)
        REFERENCES resultados_projeto_final (id, homologacao_id, trilha_codigo, posicao),
    CONSTRAINT uq_finalista_posicao UNIQUE (selecao_id, trilha_codigo, posicao)
);

CREATE INDEX idx_finalistas_selecao ON finalistas (selecao_id, trilha_codigo, posicao);

-- Um finalista não pode apontar para a seleção de outra homologação.
CREATE FUNCTION fn_finalista_mesma_homologacao() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM selecoes_finalistas s
        WHERE s.id = NEW.selecao_id AND s.homologacao_id = NEW.homologacao_id
    ) THEN
        RAISE EXCEPTION 'finalista pertence a outra homologacao' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_finalista_mesma_homologacao
    BEFORE INSERT OR UPDATE ON finalistas
    FOR EACH ROW EXECUTE FUNCTION fn_finalista_mesma_homologacao();
