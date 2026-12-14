-- BE-S7-02: catálogo de prêmios por edição e trilha, atribuição a finalistas, decisão do
-- Organizador e auditoria. Nada aqui é público: a divulgação fica para o card seguinte.
CREATE TYPE estado_decisao_premiacao AS ENUM ('APROVADA');
CREATE TYPE tipo_evento_premiacao AS ENUM (
    'PREMIO_CRIADO',
    'PREMIO_ATUALIZADO',
    'PREMIO_REMOVIDO',
    'PREMIO_ATRIBUIDO',
    'ATRIBUICAO_REMOVIDA',
    'PREMIACAO_APROVADA'
);

-- Chave composta: a atribuição referencia o finalista junto com a trilha dele.
ALTER TABLE finalistas ADD CONSTRAINT uq_finalistas_id_trilha UNIQUE (id, trilha_codigo);

CREATE TABLE premios (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid NOT NULL REFERENCES hackathon (id) ON DELETE CASCADE,
    trilha_codigo text NOT NULL CHECK (length(btrim(trilha_codigo)) > 0),
    nome text NOT NULL CHECK (length(btrim(nome)) > 0),
    descricao text,
    valor numeric(12, 2) CHECK (valor IS NULL OR valor >= 0),
    criado_por uuid NOT NULL REFERENCES usuarios (id),
    criado_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    atualizado_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    CONSTRAINT uq_premios_id_trilha UNIQUE (id, trilha_codigo),
    CONSTRAINT uq_premios_id_hackathon UNIQUE (id, hackathon_id)
);

-- Sem duplicar o mesmo prêmio na mesma trilha e edição, ignorando caixa e espaços nas pontas.
CREATE UNIQUE INDEX uq_premios_nome_por_trilha
    ON premios (hackathon_id, trilha_codigo, lower(btrim(nome)));

CREATE TABLE atribuicoes_premio (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid NOT NULL REFERENCES hackathon (id) ON DELETE CASCADE,
    premio_id uuid NOT NULL,
    finalista_id uuid NOT NULL,
    trilha_codigo text NOT NULL,
    atribuido_por uuid NOT NULL REFERENCES usuarios (id),
    atribuido_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    -- Um vencedor por prêmio e um prêmio por finalista (provisório até a Q15).
    CONSTRAINT uq_atribuicao_premio UNIQUE (premio_id),
    CONSTRAINT uq_atribuicao_finalista UNIQUE (finalista_id),
    -- Prêmio e finalista precisam ser da mesma trilha e o prêmio, da mesma edição.
    CONSTRAINT fk_atribuicao_premio_trilha FOREIGN KEY (premio_id, trilha_codigo)
        REFERENCES premios (id, trilha_codigo),
    CONSTRAINT fk_atribuicao_premio_edicao FOREIGN KEY (premio_id, hackathon_id)
        REFERENCES premios (id, hackathon_id),
    CONSTRAINT fk_atribuicao_finalista_trilha FOREIGN KEY (finalista_id, trilha_codigo)
        REFERENCES finalistas (id, trilha_codigo)
);

CREATE INDEX idx_atribuicoes_premio_edicao ON atribuicoes_premio (hackathon_id);

-- O finalista precisa pertencer à seleção da mesma edição do prêmio.
CREATE FUNCTION fn_atribuicao_premio_mesma_edicao() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM finalistas f
        JOIN selecoes_finalistas s ON s.id = f.selecao_id
        WHERE f.id = NEW.finalista_id AND s.hackathon_id = NEW.hackathon_id
    ) THEN
        RAISE EXCEPTION 'finalista pertence a outra edicao' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_atribuicao_premio_mesma_edicao
    BEFORE INSERT OR UPDATE ON atribuicoes_premio
    FOR EACH ROW EXECUTE FUNCTION fn_atribuicao_premio_mesma_edicao();

-- A decisão do Organizador existe só depois da aprovação: é um retrato único e imutável.
CREATE TABLE decisoes_premiacao (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid NOT NULL UNIQUE REFERENCES hackathon (id) ON DELETE CASCADE,
    estado estado_decisao_premiacao NOT NULL DEFAULT 'APROVADA',
    decidido_por uuid NOT NULL REFERENCES usuarios (id),
    decidido_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    observacao text,
    hash_requisicao text NOT NULL,
    total_premios integer NOT NULL CHECK (total_premios >= 0),
    total_atribuicoes integer NOT NULL CHECK (total_atribuicoes > 0)
);

-- Aprovada a premiação, o catálogo e as atribuições da edição não mudam mais.
CREATE FUNCTION fn_premiacao_aprovada_bloqueia() RETURNS trigger AS $$
DECLARE
    edicao uuid;
BEGIN
    IF TG_OP = 'DELETE' THEN
        edicao := OLD.hackathon_id;
        -- Exclusão em cascata da própria edição (já removida) segue livre.
        IF NOT EXISTS (SELECT 1 FROM hackathon WHERE id = edicao) THEN
            RETURN OLD;
        END IF;
    ELSE
        edicao := NEW.hackathon_id;
    END IF;
    IF EXISTS (SELECT 1 FROM decisoes_premiacao WHERE hackathon_id = edicao) THEN
        RAISE EXCEPTION 'premiacao aprovada nao pode ser alterada' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_premios_premiacao_aprovada
    BEFORE INSERT OR UPDATE OR DELETE ON premios
    FOR EACH ROW EXECUTE FUNCTION fn_premiacao_aprovada_bloqueia();

CREATE TRIGGER tg_atribuicoes_premiacao_aprovada
    BEFORE INSERT OR UPDATE OR DELETE ON atribuicoes_premio
    FOR EACH ROW EXECUTE FUNCTION fn_premiacao_aprovada_bloqueia();

-- Auditoria append-only. Sem chave estrangeira para o prêmio: o histórico sobrevive à remoção.
CREATE TABLE eventos_premiacao (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid NOT NULL REFERENCES hackathon (id) ON DELETE CASCADE,
    tipo tipo_evento_premiacao NOT NULL,
    premio_id uuid,
    usuario_id uuid NOT NULL REFERENCES usuarios (id),
    ocorrido_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    dados jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX idx_eventos_premiacao_edicao ON eventos_premiacao (hackathon_id, ocorrido_em, id);

CREATE FUNCTION fn_evento_premiacao_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'evento de premiacao e imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_evento_premiacao_imutavel
    BEFORE UPDATE ON eventos_premiacao
    FOR EACH ROW EXECUTE FUNCTION fn_evento_premiacao_imutavel();
