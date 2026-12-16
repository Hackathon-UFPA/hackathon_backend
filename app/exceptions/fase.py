from fastapi import HTTPException, status

from app.const.enums import FaseDoEdital, StatusHackathon


def _conflito(mensagem: str):
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=mensagem)


def transicao_invalida(origem: StatusHackathon, destino: StatusHackathon, permitidas: list[str]):
    opcoes = ", ".join(permitidas) if permitidas else "nenhuma: a edição terminou"
    _conflito(
        f"A edição não pode ir de {origem.value} para {destino.value}. "
        f"Destinos permitidos agora: {opcoes}."
    )


def edicao_sem_status():
    _conflito("A edição não tem status definido. Defina um pelo cadastro da edição (PATCH).")


def justificativa_obrigatoria(motivo: str):
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=f"Informe a justificativa: {motivo}.",
    )


def reabertura_sem_novo_prazo():
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Para reabrir as inscrições informe `novo_fim_inscricoes`, no futuro.",
    )


def resultado_homologado_bloqueia(o_que: str):
    _conflito(
        f"O resultado científico já foi homologado: {o_que} não pode mais mudar nesta edição."
    )


def edicao_terminada(o_que: str):
    _conflito(f"A edição está FINALIZADA ou CANCELADA: {o_que} não pode mais mudar.")


def status_so_pelas_fases():
    _conflito(
        "O status da edição muda pela rota de fases: POST /admin/hackathons/{id}/fases/transicoes."
    )


def prazo_so_por_prorrogacao(fase: FaseDoEdital):
    _conflito(
        f"A fase {fase.value} já começou: o prazo dela só se estende pela rota de prorrogação "
        "(POST /admin/hackathons/{id}/fases/{fase}/prorrogacoes), com justificativa."
    )


def fase_nao_prorrogavel(fase: FaseDoEdital, status_atual: StatusHackathon):
    _conflito(f"A fase {fase.value} não aceita prorrogação com a edição em {status_atual.value}.")


def fase_sem_prazo(fase: FaseDoEdital):
    _conflito(
        f"A fase {fase.value} ainda não tem prazo de fim. Defina o prazo pelo cadastro da edição."
    )


def prorrogacao_nao_estende():
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="O novo fim precisa ser depois do fim atual da fase: prorrogar só estende.",
    )


def prorrogacao_alem_do_evento():
    _conflito("O novo fim passa do fim do evento (`data_fim`). Ajuste o evento antes.")


def prorrogacao_alem_da_mentoria():
    _conflito(
        "O novo fim das propostas passaria de um marco da mentoria já cadastrado. "
        "Ajuste o calendário da mentoria antes."
    )
