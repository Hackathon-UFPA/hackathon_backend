-- BE-S6-12 (RF52, RF53, RN14, RN20, RN22, RN26): homologação do resultado técnico definitivo,
-- divulgação dos resultados autorizados e aviso às equipes pela central de notificações.
--
-- A homologação é única por hackathon e grava um retrato do ranking da BE-S6-11 no momento em
-- que foi feita: pesos, notas de cada fase, trilha, posição e os pareceres anônimos do Comitê
-- Técnico. O painel da equipe e a consulta pública leem esse retrato, então nada que mude
-- depois (nome da equipe, avaliações, pesos) altera o resultado oficial.

-- O valor novo só é usado pela aplicação, nunca nesta transação (exigência do ADD VALUE).
ALTER TYPE tipo_notificacao ADD VALUE 'RESULTADO_FINAL';

CREATE TYPE situacao_resultado_final AS ENUM ('CLASSIFICADO', 'NAO_APROVADO');

CREATE TABLE homologacoes_resultado_final (
    id                        uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    hackathon_id              uuid          NOT NULL REFERENCES hackathon (id),
    -- O resultado científico de onde vieram os projetos e a nota científica oficial
    homologacao_cientifica_id uuid          NOT NULL REFERENCES homologacoes_resultado (id),
    homologado_por            uuid          NOT NULL REFERENCES usuarios (id),
    homologado_em             timestamp     NOT NULL DEFAULT (now() AT TIME ZONE 'utc'),
    -- Pesos em vigor na homologação (RN20): o retrato não depende mais do hackathon
    peso_comite_cientifico    numeric(5, 2) NOT NULL,
    peso_comite_tecnico       numeric(5, 2) NOT NULL,
    -- Decisão do Organizador sobre o que é divulgado além da trilha (RN26)
    divulgar_posicoes         boolean       NOT NULL,
    total_projetos            integer       NOT NULL,
    total_classificados       integer       NOT NULL,
    total_nao_aprovados       integer       NOT NULL,
    total_notificacoes        integer       NOT NULL,
    CONSTRAINT uq_homologacoes_resultado_final_hackathon UNIQUE (hackathon_id),
    CONSTRAINT uq_homologacoes_resultado_final_cientifica UNIQUE (homologacao_cientifica_id),
    CONSTRAINT ck_homologacoes_resultado_final_pesos CHECK (
        peso_comite_cientifico BETWEEN 0 AND 100
        AND peso_comite_tecnico BETWEEN 0 AND 100
        AND peso_comite_cientifico + peso_comite_tecnico = 100
    ),
    CONSTRAINT ck_homologacoes_resultado_final_totais CHECK (
        total_projetos >= 1
        AND total_classificados >= 0
        AND total_nao_aprovados >= 0
        AND total_classificados + total_nao_aprovados = total_projetos
        AND total_notificacoes >= 0
    )
);

CREATE TABLE resultados_projeto_final (
    id                  uuid PRIMARY KEY DEFAULT uuid_generate_v4(),
    homologacao_id      uuid          NOT NULL
        REFERENCES homologacoes_resultado_final (id) ON DELETE CASCADE,
    hackathon_id        uuid          NOT NULL,
    -- Só entra projeto aprovado no resultado científico (a FK exige a linha do RF31)
    submissao_id        uuid          NOT NULL REFERENCES resultados_proposta (submissao_id),
    equipe_id           uuid          NOT NULL,
    -- Cópia dos textos divulgados: o resultado não muda se a equipe for renomeada depois
    equipe_nome         text,
    titulo              text,
    tema_titulo         text,
    situacao            situacao_resultado_final NOT NULL,
    trilha_codigo       text,
    trilha_titulo       text,
    posicao             integer,
    nota_cientifica     numeric(5, 2) NOT NULL,
    nota_tecnica        numeric(5, 2) NOT NULL,
    nota_final          numeric(5, 2) NOT NULL,
    avaliacoes_tecnicas smallint      NOT NULL,
    -- Pareceres anônimos: [{"parecer": "...", "classificacao": "..."}], sem avaliador nem nota
    pareceres           jsonb         NOT NULL,
    CONSTRAINT uq_resultados_projeto_final_submissao UNIQUE (submissao_id),
    CONSTRAINT uq_resultados_projeto_final_posicao UNIQUE (homologacao_id, trilha_codigo, posicao),
    CONSTRAINT fk_resultados_projeto_final_submissao_equipe_edicao
        FOREIGN KEY (submissao_id, equipe_id, hackathon_id)
        REFERENCES submissoes (id, equipe_id, hackathon_id),
    CONSTRAINT ck_resultados_projeto_final_situacao CHECK (
        CASE situacao
            WHEN 'CLASSIFICADO' THEN trilha_codigo IS NOT NULL AND trilha_titulo IS NOT NULL
                AND posicao IS NOT NULL AND posicao >= 1
            ELSE trilha_codigo IS NULL AND trilha_titulo IS NULL AND posicao IS NULL
        END
    ),
    CONSTRAINT ck_resultados_projeto_final_notas CHECK (
        nota_cientifica BETWEEN 0 AND 10
        AND nota_tecnica BETWEEN 0 AND 10
        AND nota_final BETWEEN 0 AND 10
        AND avaliacoes_tecnicas >= 1
    ),
    CONSTRAINT ck_resultados_projeto_final_pareceres CHECK (jsonb_typeof(pareceres) = 'array')
);

CREATE INDEX idx_resultados_projeto_final_homologacao ON resultados_projeto_final (homologacao_id);
CREATE INDEX idx_resultados_projeto_final_equipe ON resultados_projeto_final (equipe_id);

-- O resultado definitivo fica bloqueado também fora da API. Excluir continua possível
-- (remoção de uma edição inteira), como no resultado científico; alterar, não.
CREATE FUNCTION fn_resultado_final_imutavel() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'resultado_final_imutavel: o resultado final homologado não pode ser alterado'
        USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_homologacoes_resultado_final_imutavel
    BEFORE UPDATE ON homologacoes_resultado_final
    FOR EACH ROW EXECUTE FUNCTION fn_resultado_final_imutavel();

CREATE TRIGGER tg_resultados_projeto_final_imutavel
    BEFORE UPDATE ON resultados_projeto_final
    FOR EACH ROW EXECUTE FUNCTION fn_resultado_final_imutavel();

COMMENT ON TABLE homologacoes_resultado_final IS
    'BE-S6-12: homologação única do resultado técnico definitivo (auditoria: quem, quando e pesos).';
COMMENT ON TABLE resultados_projeto_final IS
    'BE-S6-12: retrato imutável do resultado final de cada projeto no momento da homologação.';
COMMENT ON COLUMN homologacoes_resultado_final.divulgar_posicoes IS
    'Se a posição na trilha aparece no painel da equipe e na lista pública (decisão do Organizador).';
COMMENT ON COLUMN resultados_projeto_final.pareceres IS
    'Pareceres do Comitê Técnico sem identificar o avaliador; só o painel da própria equipe os mostra.';
