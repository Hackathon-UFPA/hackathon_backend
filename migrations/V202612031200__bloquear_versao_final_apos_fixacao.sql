-- Serializa inserções com a fixação da versão para avaliação na mesma identidade.
-- FOR UPDATE espera uma fixação concorrente e lê o valor confirmado antes de inserir.
CREATE FUNCTION fn_versao_final_exige_avaliacao_aberta() RETURNS trigger AS $$
DECLARE
    versao_fixada uuid;
BEGIN
    SELECT versao_avaliacao_id INTO versao_fixada
    FROM submissoes_finais
    WHERE entrega_id = NEW.entrega_id AND submissao_id = NEW.submissao_id
    FOR UPDATE;

    IF versao_fixada IS NOT NULL THEN
        RAISE EXCEPTION 'versao_final_avaliacao_iniciada' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_versao_final_exige_avaliacao_aberta
    BEFORE INSERT ON versoes_submissao_final
    FOR EACH ROW EXECUTE FUNCTION fn_versao_final_exige_avaliacao_aberta();
