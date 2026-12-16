-- BE-S7-14: fecha critérios de aceite dos requisitos que já estavam definidos.
-- RF07: a gestão de contas entra na trilha de auditoria (fluxo USUARIO).
-- RF21: a pessoa é avisada da conferência do comprovante (e-mail COMPROVANTE_CONFERIDO).
-- Os valores só são usados a partir da aplicação: um valor acrescentado a um enum não pode ser
-- usado na mesma transação em que nasce.

ALTER TYPE fluxo_auditoria ADD VALUE 'USUARIO';
ALTER TYPE tipo_email ADD VALUE 'COMPROVANTE_CONFERIDO';
