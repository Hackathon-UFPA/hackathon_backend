-- BE-S7-03: publicação pública dos vencedores e resultados finais. Retrato único e imutável
-- por edição, gravado pelo Organizador depois da homologação do resultado final, da seleção
-- de finalistas e da aprovação da premiação.

-- Chaves compostas: a publicação aponta para as decisões da mesma edição.
ALTER TABLE selecoes_finalistas
    ADD CONSTRAINT uq_selecoes_finalistas_id_hackathon UNIQUE (id, hackathon_id);
ALTER TABLE decisoes_premiacao
    ADD CONSTRAINT uq_decisoes_premiacao_id_hackathon UNIQUE (id, hackathon_id);

CREATE TABLE publicacoes_resultado (
    id uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid NOT NULL REFERENCES hackathon (id) ON DELETE CASCADE,
    homologacao_id uuid NOT NULL,
    selecao_id uuid NOT NULL,
    decisao_premiacao_id uuid NOT NULL,
    publicado_por uuid NOT NULL REFERENCES usuarios (id),
    publicado_em timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    posicoes_divulgadas boolean NOT NULL,
    total_vencedores integer NOT NULL CHECK (total_vencedores > 0),
    total_finalistas integer NOT NULL CHECK (total_finalistas > 0),
    -- Retrato do que o público vê: trilhas, vencedores e finalistas, sem dados pessoais.
    conteudo jsonb NOT NULL,
    CONSTRAINT uq_publicacoes_resultado_hackathon UNIQUE (hackathon_id),
    CONSTRAINT fk_publicacao_homologacao FOREIGN KEY (homologacao_id, hackathon_id)
        REFERENCES homologacoes_resultado_final (id, hackathon_id),
    CONSTRAINT fk_publicacao_selecao FOREIGN KEY (selecao_id, hackathon_id)
        REFERENCES selecoes_finalistas (id, hackathon_id),
    CONSTRAINT fk_publicacao_premiacao FOREIGN KEY (decisao_premiacao_id, hackathon_id)
        REFERENCES decisoes_premiacao (id, hackathon_id),
    CONSTRAINT ck_publicacao_conteudo CHECK (coalesce(jsonb_typeof(conteudo -> 'trilhas'), '') = 'array')
);

-- Publicado, o retrato não muda. Excluir segue possível, para remover a edição inteira.
CREATE FUNCTION fn_publicacao_resultado_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'publicacao de resultado e imutavel' USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_publicacao_resultado_imutavel
    BEFORE UPDATE ON publicacoes_resultado
    FOR EACH ROW EXECUTE FUNCTION fn_publicacao_resultado_imutavel();
