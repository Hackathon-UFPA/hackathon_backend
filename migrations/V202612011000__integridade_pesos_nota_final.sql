-- Mantém o checksum da migration que criou as colunas e valida também as linhas existentes.
ALTER TABLE hackathon
    DROP CONSTRAINT ck_hackathon_pesos_nota_final,
    DROP CONSTRAINT ck_hackathon_nota_final_visivel,
    ADD CONSTRAINT ck_hackathon_pesos_nota_final CHECK (
        (peso_comite_cientifico IS NULL AND peso_comite_tecnico IS NULL)
        OR (
            peso_comite_cientifico IS NOT NULL
            AND peso_comite_tecnico IS NOT NULL
            AND peso_comite_cientifico BETWEEN 0 AND 100
            AND peso_comite_tecnico BETWEEN 0 AND 100
            AND peso_comite_cientifico + peso_comite_tecnico = 100
        )
    ),
    ADD CONSTRAINT ck_hackathon_nota_final_visivel CHECK (
        NOT nota_final_visivel_equipes OR (
            peso_comite_cientifico IS NOT NULL AND peso_comite_tecnico IS NOT NULL
        )
    );
