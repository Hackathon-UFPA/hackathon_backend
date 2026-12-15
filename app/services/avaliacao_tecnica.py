"""BE-S6-10: avaliação técnica dos projetos finais (RF16, RF48, RF49, RN10 a RN13, RN20).

Segue o fluxo da avaliação científica (BE-S4-10), com tabelas próprias:
- só avalia quem tem designação vigente, continua elegível e não tem conflito (BE-S6-09);
- o projeto precisa de submissão final válida (BE-S6-07) e de rubrica PROJETO_FINAL publicada;
- o rascunho pode ficar incompleto; o envio exige todas as notas, parecer e classificação;
- enviada, a avaliação é imutável (também no banco, por trigger).
"""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.const.auditoria import AcaoAuditoria, ReferenciaAuditoria
from app.const.enums import FaseRubrica, StatusAvaliacao, TipoMarcoMentoria
from app.controllers.avaliacao_tecnica import (
    get_minha_avaliacao_tecnica,
    listar_notas_tecnicas,
    projetos_com_avaliacao_tecnica,
    salvar_avaliacao_tecnica,
    substituir_notas_tecnicas,
)
from app.controllers.designacao_projeto_final import (
    contar_tecnicos_entre,
    get_projeto_designado,
    impedidos_por_equipe,
    listar_vigentes_do_projeto,
)
from app.controllers.hackathon import get_hackathon_para_atualizar
from app.controllers.mentoria import ultimo_marco
from app.controllers.rubrica import get_rubrica_do_hackathon, listar_criterios
from app.exceptions.db import erro_de_integridade_sql
from app.exceptions.projeto_final import (
    avaliacao_tecnica_encerrada,
    avaliacao_tecnica_enviada,
    avaliacao_tecnica_invalida,
    avaliacao_tecnica_nao_encontrada,
    projeto_final_nao_encontrado,
    projeto_sem_submissao_final,
    quantidade_tecnica_nao_configurada,
    rubrica_tecnica_indisponivel,
)
from app.models import (
    AvaliacaoTecnica,
    CriterioRubrica,
    NotaCriterioAvaliacaoTecnica,
    SubmissaoFinal,
    Usuario,
)
from app.schemas.avaliacao import NotaCriterio
from app.schemas.avaliacao_tecnica import AvaliacaoTecnicaRascunho, AvaliacaoTecnicaResponse
from app.services import auditoria
from app.services.avaliacao import calcular_nota
from app.services.hackathon import STATUS_ENCERRADOS
from app.services.resultado_final import exigir_resultado_final_aberto
from app.validations.inscricao import como_utc


def _validar(
    dados: AvaliacaoTecnicaRascunho, criterios: list[CriterioRubrica], *, definitivo: bool
) -> None:
    por_id = {c.id: c for c in criterios}
    ids = [n.criterio_id for n in dados.notas]
    if len(ids) != len(set(ids)):
        avaliacao_tecnica_invalida("Não repita critérios na avaliação.")
    for nota in dados.notas:
        criterio = por_id.get(nota.criterio_id)
        if criterio is None:
            avaliacao_tecnica_invalida("Critério inexistente ou fora da rubrica do projeto final.")
        if not nota.nota.is_finite() or not criterio.escala_min <= nota.nota <= criterio.escala_max:
            avaliacao_tecnica_invalida(f"Nota fora da escala do critério {criterio.id}.")
    if definitivo:
        if not criterios or set(ids) != set(por_id):
            avaliacao_tecnica_invalida("Informe uma nota para todos os critérios da rubrica.")
        if not dados.parecer or not dados.parecer.strip():
            avaliacao_tecnica_invalida("Informe um parecer justificado não vazio.")
        if dados.classificacao is None:
            avaliacao_tecnica_invalida(
                "Informe a classificação: IDEIAS_INOVADORAS, PRODUTOS_STARTUPS ou NAO_APROVADO."
            )


async def _resposta(db: AsyncSession, avaliacao: AvaliacaoTecnica) -> AvaliacaoTecnicaResponse:
    return AvaliacaoTecnicaResponse(
        id=avaliacao.id,
        versao_id=avaliacao.versao_id,
        submissao_id=avaliacao.submissao_id,
        avaliador_id=avaliacao.avaliador_id,
        rubrica_id=avaliacao.rubrica_id,
        status=avaliacao.status,
        nota_final=avaliacao.nota_final,
        parecer=avaliacao.parecer,
        classificacao=avaliacao.classificacao,
        atualizado_em=avaliacao.atualizado_em,
        enviada_em=avaliacao.enviada_em,
        notas=[
            NotaCriterio(criterio_id=n.criterio_id, nota=n.nota)
            for n in await listar_notas_tecnicas(db, avaliacao.id)
        ],
    )


async def consultar(
    db: AsyncSession, avaliador: Usuario, submissao_id: UUID
) -> AvaliacaoTecnicaResponse:
    """Só a própria avaliação; projeto não designado responde 404, sem revelar que existe."""
    designado = await get_projeto_designado(db, submissao_id, avaliador.id)
    if designado is None:
        projeto_final_nao_encontrado()
    _, _, designacao_id, _ = designado
    avaliacao = await get_minha_avaliacao_tecnica(db, designacao_id)
    if avaliacao is None:
        avaliacao_tecnica_nao_encontrada()
    return await _resposta(db, avaliacao)


async def salvar(
    db: AsyncSession,
    avaliador: Usuario,
    submissao_id: UUID,
    dados: AvaliacaoTecnicaRascunho | None,
    *,
    definitivo: bool = False,
) -> AvaliacaoTecnicaResponse:
    try:
        # Confere a designação antes de travar, sem revelar projetos alheios.
        designado = await get_projeto_designado(db, submissao_id, avaliador.id)
        if designado is None:
            projeto_final_nao_encontrado()
        projeto = designado[0]
        # Mesma trava da distribuição/redistribuição (BE-S6-09): enquanto a avaliação é criada,
        # o projeto não pode ser redistribuído, e a redistribuição vê a avaliação iniciada.
        hackathon = await get_hackathon_para_atualizar(db, projeto.hackathon_id)
        if hackathon.status in STATUS_ENCERRADOS:
            avaliacao_tecnica_encerrada()
        # BE-S6-12: o resultado final homologado congela as avaliações técnicas da edição
        await exigir_resultado_final_aberto(db, hackathon.id)
        marco = await ultimo_marco(db, hackathon.id, TipoMarcoMentoria.FINAL)
        if marco is None or datetime.now(UTC) <= como_utc(marco.data_limite):
            raise HTTPException(409, "A avaliação técnica começa após o prazo final de submissão.")
        # Revalida depois da trava: uma redistribuição ou conflito pode ter tirado o acesso.
        designado = await get_projeto_designado(db, submissao_id, avaliador.id)
        if designado is None:
            projeto_final_nao_encontrado()
        projeto, submissao_final, designacao_id, _ = designado
        if submissao_final is None:
            projeto_sem_submissao_final()

        avaliacao = await get_minha_avaliacao_tecnica(db, designacao_id)
        if avaliacao is not None and avaliacao.status == StatusAvaliacao.ENVIADA:
            avaliacao_tecnica_enviada()
        if hackathon.avaliadores_por_projeto_final is None:
            quantidade_tecnica_nao_configurada()
        # Só a primeira avaliação do projeto exige distribuição completa. Avaliações
        # existentes e novos avaliadores de substituições excepcionais podem prosseguir.
        if not await projetos_com_avaliacao_tecnica(db, [submissao_id]):
            designacoes = await listar_vigentes_do_projeto(db, submissao_id)
            impedidos = (await impedidos_por_equipe(db, [projeto.equipe_id]))[projeto.equipe_id]
            candidatos = [d.avaliador_id for d in designacoes if d.avaliador_id not in impedidos]
            elegiveis = await contar_tecnicos_entre(db, candidatos, hackathon.organizacao_id)
            quantidade = hackathon.avaliadores_por_projeto_final
            if len(designacoes) != quantidade or elegiveis != quantidade:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Organizador, regularize a distribuição antes da primeira avaliação "
                        f"técnica. O projeto precisa de exatamente {quantidade} designações "
                        "vigentes e elegíveis, sem conflitos de interesse RN13."
                    ),
                )
        rubrica = await get_rubrica_do_hackathon(
            db, projeto.hackathon_id, FaseRubrica.PROJETO_FINAL
        )
        if rubrica is None or rubrica.publicada_em is None:
            rubrica_tecnica_indisponivel()
        if avaliacao is not None and avaliacao.rubrica_id != rubrica.id:
            rubrica_tecnica_indisponivel()
        criterios = await listar_criterios(db, rubrica.id)

        if dados is None:
            # Enviar sem corpo: usa o rascunho salvo.
            if avaliacao is None:
                avaliacao_tecnica_nao_encontrada()
            dados = AvaliacaoTecnicaRascunho(
                notas=[
                    NotaCriterio(criterio_id=n.criterio_id, nota=n.nota)
                    for n in await listar_notas_tecnicas(db, avaliacao.id)
                ],
                parecer=avaliacao.parecer,
                classificacao=avaliacao.classificacao,
            )
        _validar(dados, criterios, definitivo=definitivo)

        agora = datetime.now(UTC)
        if avaliacao is None:
            identidade = (
                await db.exec(
                    select(SubmissaoFinal).where(SubmissaoFinal.submissao_id == submissao_id)
                )
            ).one()
            if identidade.versao_avaliacao_id is None:
                identidade.versao_avaliacao_id = submissao_final.id
                db.add(identidade)
                await db.flush()
            avaliacao = AvaliacaoTecnica(
                versao_id=identidade.versao_avaliacao_id,
                designacao_id=designacao_id,
                submissao_id=projeto.id,
                equipe_id=projeto.equipe_id,
                hackathon_id=projeto.hackathon_id,
                avaliador_id=avaliador.id,
                rubrica_id=rubrica.id,
            )
        avaliacao.parecer = dados.parecer
        avaliacao.classificacao = dados.classificacao
        avaliacao.atualizado_em = agora
        # As notas são gravadas ainda em rascunho: depois do envio o banco não aceita mudanças.
        await salvar_avaliacao_tecnica(db, avaliacao)
        await substituir_notas_tecnicas(
            db,
            avaliacao.id,
            [
                NotaCriterioAvaliacaoTecnica(avaliacao_id=avaliacao.id, **n.model_dump())
                for n in dados.notas
            ],
        )
        if definitivo:
            avaliacao.status = StatusAvaliacao.ENVIADA
            avaliacao.enviada_em = agora
            avaliacao.nota_final = calcular_nota(criterios, dados.notas)
            await salvar_avaliacao_tecnica(db, avaliacao)
            auditoria.registrar(
                db,
                acao=AcaoAuditoria.AVALIACAO_ENVIADA,
                ator=avaliador,
                referencia=ReferenciaAuditoria.AVALIACAO,
                referencia_id=avaliacao.id,
                hackathon_id=projeto.hackathon_id,
                depois={
                    "fase": FaseRubrica.PROJETO_FINAL,
                    "submissao_id": projeto.id,
                    "status": avaliacao.status,
                },
            )
        resposta = await _resposta(db, avaliacao)
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        erro_de_integridade_sql(error)
    except Exception:
        await db.rollback()
        raise
    return resposta
