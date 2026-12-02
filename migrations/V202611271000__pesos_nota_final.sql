-- BE-S6-11 (RF50, RF51, RN20, RN26, Q23): composição da nota final e ranking por trilha.
-- Os pesos por comitê são definidos ANTES da abertura da avaliação (a trava fica no serviço, sob o
-- lock da linha do hackathon). Os valores exatos dependem da Q23: ficam sem padrão, NULL até o
-- Organizador configurar, e o ranking responde com pendência enquanto isso.
ALTER TABLE hackathon
    ADD COLUMN peso_comite_cientifico numeric(5, 2),
    ADD COLUMN peso_comite_tecnico numeric(5, 2),
    -- Privacidade: a equipe só enxerga a composição da própria nota se o Organizador liberar.
    ADD COLUMN nota_final_visivel_equipes boolean NOT NULL DEFAULT false;

-- Os dois pesos andam juntos, cada um de 0 a 100, e somam exatamente 100.
ALTER TABLE hackathon
    ADD CONSTRAINT ck_hackathon_pesos_nota_final CHECK (
        (peso_comite_cientifico IS NULL AND peso_comite_tecnico IS NULL)
        OR (
            peso_comite_cientifico BETWEEN 0 AND 100
            AND peso_comite_tecnico BETWEEN 0 AND 100
            AND peso_comite_cientifico + peso_comite_tecnico = 100
        )
    );

-- Liberar a nota para as equipes exige pesos configurados.
ALTER TABLE hackathon
    ADD CONSTRAINT ck_hackathon_nota_final_visivel CHECK (
        NOT nota_final_visivel_equipes OR peso_comite_cientifico IS NOT NULL
    );

COMMENT ON COLUMN hackathon.peso_comite_cientifico IS
    'Peso (%) da nota do Comitê Científico na nota final. Soma 100 com o peso técnico (Q23).';
COMMENT ON COLUMN hackathon.peso_comite_tecnico IS
    'Peso (%) da nota do Comitê Técnico na nota final. Soma 100 com o peso científico (Q23).';
COMMENT ON COLUMN hackathon.nota_final_visivel_equipes IS
    'Quando verdadeiro, cada equipe consulta a composição da própria nota final (RN26).';
