-- BE-S7-08 (RF63, RNF16, RNF18): registro de cada exportação de dados em CSV.
--
-- Guarda quem exportou, qual conjunto, com quais filtros e quantas linhas saíram, sem guardar
-- os dados exportados. A linha nasce quando a exportação começa e é fechada uma única vez, com o
-- total de linhas, quando o último trecho do arquivo é enviado. Uma exportação interrompida
-- (erro ou cliente desconectado) fica sem `concluida_em`, o que a API mostra como incompleta.

CREATE TYPE conjunto_exportacao AS ENUM (
    'INSCRITOS',
    'AVALIACOES',
    'RESULTADOS_CIENTIFICOS',
    'RESULTADOS_FINAIS'
);

CREATE TABLE exportacoes_csv (
    id           uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id uuid                NOT NULL REFERENCES hackathon (id),
    usuario_id   uuid                NOT NULL REFERENCES usuarios (id),
    conjunto     conjunto_exportacao NOT NULL,
    -- Só os filtros pedidos (nomes e valores), nunca os dados exportados
    filtros      jsonb               NOT NULL DEFAULT '{}'::jsonb,
    iniciada_em  timestamp           NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    concluida_em timestamp,
    total_linhas integer,
    CONSTRAINT ck_exportacoes_csv_conclusao CHECK ((concluida_em IS NULL) = (total_linhas IS NULL)),
    CONSTRAINT ck_exportacoes_csv_total CHECK (total_linhas IS NULL OR total_linhas >= 0)
);

CREATE INDEX idx_exportacoes_csv_edicao ON exportacoes_csv (hackathon_id, iniciada_em DESC, id);
CREATE INDEX idx_exportacoes_csv_usuario ON exportacoes_csv (usuario_id);

-- O registro é de auditoria: nada se apaga, e a única alteração aceita é fechar a exportação
-- uma vez, sem mexer nos demais campos.
CREATE FUNCTION fn_exportacoes_csv_imutavel() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'registro de exportacao e imutavel' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.concluida_em IS NOT NULL
       OR NEW.concluida_em IS NULL
       OR ROW(NEW.id, NEW.hackathon_id, NEW.usuario_id, NEW.conjunto, NEW.filtros, NEW.iniciada_em)
          IS DISTINCT FROM
          ROW(OLD.id, OLD.hackathon_id, OLD.usuario_id, OLD.conjunto, OLD.filtros, OLD.iniciada_em)
    THEN
        RAISE EXCEPTION 'registro de exportacao so pode ser fechado uma vez'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_exportacoes_csv_imutavel
    BEFORE UPDATE OR DELETE ON exportacoes_csv
    FOR EACH ROW EXECUTE FUNCTION fn_exportacoes_csv_imutavel();

COMMENT ON TABLE exportacoes_csv IS
    'RF63, RNF18: quem exportou o quê, com quais filtros e quantas linhas. Imutável, exceto o fechamento.';
