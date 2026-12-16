from fastapi import APIRouter

from app.views.atribuicoes_mentor import router as atribuicoes_mentor
from app.views.auditoria import router as auditoria
from app.views.auth import router as auth
from app.views.autodeclaracao import router as autodeclaracao
from app.views.avaliacao import router_admin as avaliacao_admin
from app.views.avaliacao import router_avaliador as avaliacao_avaliador
from app.views.avaliacao_tecnica import router_admin as avaliacao_tecnica_admin
from app.views.avaliacao_tecnica import router_avaliador as avaliacao_tecnica_avaliador
from app.views.cadastro_convite import router as cadastro_convite
from app.views.chat_mentoria import router as chat_mentoria
from app.views.comprovantes import router as comprovantes
from app.views.comunicado import router as comunicado
from app.views.conteudo import router as conteudo
from app.views.conteudo import router_publico as conteudo_publico
from app.views.convites import router as convites
from app.views.dados_pessoais import router_admin as dados_pessoais_admin
from app.views.dados_pessoais import router_titular as dados_pessoais_titular
from app.views.emails import router as emails
from app.views.equipe import router as equipes
from app.views.equipe import router_publico as equipes_publico
from app.views.exportacao import router as exportacao
from app.views.fases import router as fases
from app.views.feedback_mentoria import router as feedback_mentoria
from app.views.finalistas import router_admin as finalistas_admin
from app.views.finalistas import router_equipe as finalistas_equipe
from app.views.hackathons import router as hackathons
from app.views.hackathons import router_publico as hackathons_publico
from app.views.health import router as health
from app.views.inscricao import router as inscricao
from app.views.lembretes import router as lembretes
from app.views.membro_equipe import router as membros_equipe
from app.views.mentores import router as mentores
from app.views.mentores import router_publico as mentores_publico
from app.views.mentoria import router as mentoria
from app.views.nota_final import router_admin as nota_final_admin
from app.views.nota_final import router_equipe as nota_final_equipe
from app.views.notificacoes import router as notificacoes
from app.views.organizacoes import router as organizacoes
from app.views.painel_admin import router as painel_admin
from app.views.painel_mentor import router as painel_mentor
from app.views.perfil import router as perfil
from app.views.premiacao import router as premiacao
from app.views.publicacao_resultado import router_admin as publicacao_admin
from app.views.publicacao_resultado import router_publico as publicacao_publico
from app.views.regulamento import router as regulamento
from app.views.resultado import router_admin as resultado_admin
from app.views.resultado import router_equipe as resultado_equipe
from app.views.resultado import router_publico as resultado_publico
from app.views.resultado_final import router_admin as resultado_final_admin
from app.views.resultado_final import router_equipe as resultado_final_equipe
from app.views.resultado_final import router_publico as resultado_final_publico
from app.views.rubrica import router as rubrica
from app.views.submissao import router as submissoes
from app.views.submissao import router_proposta
from app.views.temas import router as temas
from app.views.temas import router_hackathon as temas_hackathon
from app.views.termos import router as termos
from app.views.treinamento import router as treinamento
from app.views.treinamento import router_consulta as treinamento_consulta
from app.views.usuarios import router as usuarios

router = APIRouter()

router.include_router(health)
router.include_router(auth)
router.include_router(cadastro_convite)
router.include_router(perfil)
router.include_router(autodeclaracao)
router.include_router(atribuicoes_mentor)
router.include_router(mentoria)
router.include_router(feedback_mentoria)
router.include_router(chat_mentoria)
router.include_router(lembretes)
router.include_router(comunicado)
router.include_router(painel_mentor)
router.include_router(usuarios)
router.include_router(mentores)
router.include_router(mentores_publico)
router.include_router(organizacoes)
router.include_router(hackathons)
router.include_router(hackathons_publico)
router.include_router(fases)
router.include_router(conteudo)
router.include_router(conteudo_publico)
router.include_router(regulamento)
router.include_router(treinamento)
router.include_router(treinamento_consulta)
router.include_router(equipes)
router.include_router(equipes_publico)
router.include_router(membros_equipe)
router.include_router(convites)
router.include_router(termos)
router.include_router(comprovantes)
router.include_router(inscricao)
router.include_router(submissoes)
router.include_router(router_proposta)
router.include_router(temas_hackathon)
router.include_router(temas)
router.include_router(rubrica)
router.include_router(emails)
router.include_router(exportacao)
router.include_router(auditoria)
router.include_router(avaliacao_admin)
router.include_router(avaliacao_avaliador)
router.include_router(avaliacao_tecnica_admin)
router.include_router(avaliacao_tecnica_avaliador)
router.include_router(resultado_admin)
router.include_router(resultado_publico)
router.include_router(resultado_equipe)
router.include_router(nota_final_admin)
router.include_router(nota_final_equipe)
router.include_router(resultado_final_admin)
router.include_router(resultado_final_publico)
router.include_router(resultado_final_equipe)
router.include_router(dados_pessoais_titular)
router.include_router(dados_pessoais_admin)
router.include_router(finalistas_admin)
router.include_router(finalistas_equipe)
router.include_router(painel_admin)
router.include_router(premiacao)
router.include_router(publicacao_admin)
router.include_router(publicacao_publico)
router.include_router(notificacoes)
