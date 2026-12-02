"""Popula o banco de DESENVOLVIMENTO com dados de exemplo (organizações, hackathons, equipes...).

Uso (com a API do Compose local e EMAIL_PROVIDER=console):
    docker compose exec -T -e CARGA_DEMO_LOCAL=1 app python - < scripts/popular_banco.py

Tudo passa pela API, com as mesmas regras do sistema; só a ativação dos mentores vai direto ao
banco (pela API ela exige o link do e-mail). Os nomes de organizações e pessoas são fictícios.
Todas as contas criadas usam a senha definida em SENHA, e a lista de logins é gravada em
/tmp/contas_de_exemplo.txt dentro do container (e impressa no final).

Rodar duas vezes não duplica: se a primeira organização de exemplo já existir, o script para.
"""

import asyncio
import os
import random
import unicodedata
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import text

from app.const.config import settings
from app.db.db import async_engine
from app.security.senha import gerar_hash

API = "http://localhost:8000"
SENHA = "Exemplo2026"
DOMINIO = "exemplo.com.br"
random.seed(2026)
agora = datetime.now(UTC)


def iso(delta_dias: float) -> str:
    return (agora + timedelta(days=delta_dias)).isoformat()


def slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return "".join(c for c in sem_acento.lower() if c.isalnum() or c == ".")


cliente = httpx.Client(base_url=API, timeout=60, trust_env=False)
contas: list[tuple[str, str, str]] = []  # (perfil, nome, email)


def api(metodo: str, caminho: str, token: str | None = None, esperado=(200, 201, 204), **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    resposta = cliente.request(metodo, caminho, headers=headers, **kw)
    if resposta.status_code not in esperado:
        raise SystemExit(f"{metodo} {caminho} -> {resposta.status_code}: {resposta.text[:600]}")
    return resposta.json() if resposta.content else None


def login(email: str) -> str:
    return api("POST", "/auth/login", json={"email": email, "senha": SENHA})["access_token"]


# --------------------------------------------------------------------------- dados de exemplo

ORGANIZACOES = [
    {
        "nome": "Faculdade Ribeirinha de Tecnologia",
        "tipo": "INSTITUICAO_ENSINO",
        "site": "https://ribeirinha.exemplo.com.br",
        "descricao": "Faculdade de tecnologia às margens do rio, com cursos de computação, "
        "engenharia e design.",
        "responsavel": "Marina Tavares",
        "comite": "Prof. Ricardo Amaral",
        "mentor": ("Juliana Paes Leme", "Nuvem Norte Consultoria", "Engenharia de dados"),
    },
    {
        "nome": "Açaí Labs",
        "tipo": "EMPRESA",
        "site": "https://acailabs.exemplo.com.br",
        "descricao": "Startup de tecnologia para cadeias produtivas da Amazônia.",
        "responsavel": "Diego Monteiro",
        "comite": "Fernanda Lobato",
        "mentor": ("Caio Brandão", "Açaí Labs", "Produto e UX"),
    },
    {
        "nome": "Instituto Floresta Viva",
        "tipo": "OUTRO",
        "site": "https://florestaviva.exemplo.com.br",
        "descricao": "Organização sem fins lucrativos dedicada à conservação e ao clima.",
        "responsavel": "Beatriz Sarmento",
        "comite": "Dr. Henrique Valente",
        "mentor": None,
    },
    {
        "nome": "Cooperativa Digital do Norte",
        "tipo": "EMPRESA",
        "site": "https://coopdigital.exemplo.com.br",
        "descricao": "Cooperativa de crédito digital para pequenos produtores.",
        "responsavel": "Otávio Rezende",
        "comite": "Larissa Quaresma",
        "mentor": None,
    },
]

# (organização, dados do hackathon, cenário). Cenários:
#   "completo": inscrições e propostas abertas, equipes homologadas e propostas enviadas
#   "inscricoes": inscrições abertas, equipes homologadas e em formação
#   "em_breve": inscrições começam daqui a alguns dias
#   "encerrado" / "rascunho" / "finalizado": só a edição, no status indicado
HACKATHONS = [
    (
        0,
        {
            "nome": "Hack Ribeirinho 2026",
            "tema": "Tecnologia para comunidades ribeirinhas",
            "descricao": "48 horas para criar soluções digitais que melhorem a vida nas "
            "comunidades ribeirinhas: saúde, educação, transporte fluvial e renda.",
            "local": "Belém, PA",
        },
        "completo",
    ),
    (
        0,
        {
            "nome": "Maratona de Dados Abertos 2025",
            "tema": "Dados públicos a serviço da cidade",
            "descricao": "Edição passada: visualizações e aplicativos com dados abertos.",
            "local": "Belém, PA",
        },
        "finalizado",
    ),
    (
        1,
        {
            "nome": "Desafio Açaí Tech",
            "tema": "Rastreabilidade e renda na cadeia do açaí",
            "descricao": "Como a tecnologia pode garantir origem, qualidade e preço justo do "
            "açaí, do extrativista ao consumidor?",
            "local": "On-line",
        },
        "inscricoes",
    ),
    (
        2,
        {
            "nome": "Hackathon Clima e Floresta",
            "tema": "Monitoramento ambiental e adaptação climática",
            "descricao": "Soluções para monitorar desmatamento, queimadas e eventos climáticos "
            "extremos com dados de satélite e sensores.",
            "local": "Manaus, AM",
        },
        "em_breve",
    ),
    (
        2,
        {
            "nome": "Hack Biodiversidade",
            "tema": "Catálogo vivo da fauna e flora",
            "descricao": "Edição em preparação.",
            "local": "Manaus, AM",
        },
        "rascunho",
    ),
    (
        3,
        {
            "nome": "Fintech Solidária",
            "tema": "Crédito e educação financeira para pequenos produtores",
            "descricao": "Produtos financeiros simples e inclusivos para quem produz no campo.",
            "local": "Santarém, PA",
        },
        "encerrado",
    ),
]

TEMAS = {
    "Hack Ribeirinho 2026": [
        (
            "Saúde nas comunidades",
            "Teleatendimento, agendamento e acompanhamento de saúde em locais de difícil acesso.",
            [3, 10],
        ),
        (
            "Transporte fluvial seguro",
            "Informação em tempo real sobre embarcações, rotas e segurança no rio.",
            [9, 11],
        ),
        ("Renda e economia local", "Venda e logística da produção ribeirinha.", [1, 8]),
    ],
    "Desafio Açaí Tech": [
        ("Rastreabilidade do fruto", "Origem e caminho do açaí, da coleta ao consumidor.", [9, 12]),
        ("Preço justo", "Transparência de preços para extrativistas e cooperativas.", [1, 10]),
    ],
    "Hackathon Clima e Floresta": [
        ("Alerta de queimadas", "Detecção precoce de focos de incêndio.", [13, 15]),
        ("Cidades resilientes", "Adaptação a cheias e ondas de calor.", [11, 13]),
    ],
    "Fintech Solidária": [
        ("Microcrédito", "Crédito simples para pequenos produtores.", [1, 8]),
    ],
}

CRITERIOS = [
    ("Inovação", "Originalidade da solução proposta.", "30"),
    ("Impacto", "Benefício esperado para o público do desafio.", "30"),
    ("Viabilidade técnica", "Possibilidade real de construir a solução.", "25"),
    ("Aderência ao tema", "Relação com o tema escolhido.", "15"),
]

FAQ = [
    ("Preciso pagar para participar?", "Não. A participação é gratuita."),
    ("Quantas pessoas por equipe?", "De 3 a 5 integrantes, incluindo o líder."),
    ("Posso participar sozinho?", "Não, mas você pode entrar numa equipe por convite."),
    ("Quem pode participar?", "Estudantes com comprovante de vínculo aprovado."),
]

APOIADORES = [
    ("Rede Amazônia Conectada", "Patrocínio Ouro"),
    ("Café Tapajós", "Apoio"),
    ("Coletivo Dev Norte", "Comunidade"),
]

NOMES = [
    "Ana Clara Souza",
    "Bruno Farias",
    "Camila Rocha",
    "Davi Nogueira",
    "Eduarda Lima",
    "Felipe Cardoso",
    "Gabriela Pinheiro",
    "Heitor Barros",
    "Isabela Moura",
    "João Pedro Alves",
    "Kauã Ribeiro",
    "Laura Mendes",
    "Matheus Costa",
    "Natália Freitas",
    "Otávio Brito",
    "Paula Cristina Dias",
    "Rafael Guedes",
    "Sofia Carvalho",
    "Thiago Lopes",
    "Vitória Batista",
    "Yuri Teixeira",
    "Lívia Araújo",
    "Gustavo Pimentel",
    "Manuela Castro",
    "Pedro Henrique Sá",
    "Larissa Neves",
    "Enzo Martins",
    "Beatriz Fonseca",
]
INSTITUICOES = [
    "Faculdade Ribeirinha de Tecnologia",
    "Universidade do Norte",
    "Instituto Técnico Amazônico",
]
CURSOS = [
    "Ciência da Computação",
    "Sistemas de Informação",
    "Engenharia de Software",
    "Design",
    "Engenharia Ambiental",
]
NOMES_EQUIPES = [
    "Remo Digital",
    "Igarapé Code",
    "Maré Alta",
    "Canoa Labs",
    "Vitória-Régia",
    "Pororoca Dev",
    "Boto Bytes",
    "Tucunaré Tech",
]


# --------------------------------------------------------------------------- passos


def ja_populado() -> bool:
    lista = api("GET", "/hackathons")
    return any(h.get("nome") == HACKATHONS[0][1]["nome"] for h in lista)


def criar_organizacao(dados: dict) -> dict:
    responsavel = slug(dados["responsavel"].split()[0])
    organizacao = slug(dados["nome"].split()[0])
    email = f"{responsavel}.organizador@{organizacao}.{DOMINIO}"
    resposta = api(
        "POST",
        "/auth/cadastro-organizacao",
        json={
            "organizacao": {k: dados[k] for k in ("nome", "tipo", "site", "descricao")},
            "responsavel": {"nome": dados["responsavel"], "email": email, "senha": SENHA},
        },
    )
    contas.append(("Organizador", f"{dados['responsavel']} ({dados['nome']})", email))
    token = resposta["access_token"]
    comite_email = f"comite@{slug(dados['nome'].split()[0])}.{DOMINIO}"
    api(
        "POST",
        "/admin/usuarios",
        token,
        json={
            "nome": dados["comite"],
            "email": comite_email,
            "papel": "COMITE_CIENTIFICO",
            "senha": SENHA,
        },
    )
    contas.append(("Comitê Científico", f"{dados['comite']} ({dados['nome']})", comite_email))
    return {"token": token, "dados": dados, "hackathons": []}


def datas(cenario: str) -> dict:
    if cenario in ("completo", "inscricoes"):
        return {
            "inscricoes_inicio": iso(-10),
            "inscricoes_fim": iso(20),
            "homologacao_fim": iso(25),
            "propostas_inicio": iso(-5) if cenario == "completo" else iso(26),
            "propostas_fim": iso(30),
            "data_inicio": iso(35),
            "data_fim": iso(37),
        }
    if cenario == "em_breve":
        return {
            "inscricoes_inicio": iso(7),
            "inscricoes_fim": iso(30),
            "homologacao_fim": iso(33),
            "propostas_inicio": iso(34),
            "propostas_fim": iso(45),
            "data_inicio": iso(50),
            "data_fim": iso(52),
        }
    if cenario == "encerrado":
        return {
            "inscricoes_inicio": iso(-40),
            "inscricoes_fim": iso(-3),
            "homologacao_fim": iso(2),
            "propostas_inicio": iso(5),
            "propostas_fim": iso(15),
            "data_inicio": iso(20),
            "data_fim": iso(22),
        }
    if cenario == "finalizado":
        return {
            "inscricoes_inicio": iso(-300),
            "inscricoes_fim": iso(-270),
            "homologacao_fim": iso(-265),
            "propostas_inicio": iso(-264),
            "propostas_fim": iso(-250),
            "data_inicio": iso(-240),
            "data_fim": iso(-238),
        }
    return {"data_inicio": iso(120), "data_fim": iso(122)}


STATUS = {
    "completo": "INSCRICOES",
    "inscricoes": "INSCRICOES",
    "em_breve": "INSCRICOES",
    "encerrado": "INSCRICOES_ENCERRADAS",
    "finalizado": "FINALIZADO",
    "rascunho": "RASCUNHO",
}


def publicar_termos(token: str, hid: str, nome: str) -> list[str]:
    ids = []
    for tipo, titulo, texto in [
        (
            "REGULAMENTO",
            f"Regulamento — {nome}",
            "1. Participação gratuita.\n2. Equipes de 3 a 5 pessoas.\n"
            "3. As propostas são avaliadas pelo Comitê Científico com a rubrica publicada.",
        ),
        (
            "TERMO_CONSENTIMENTO",
            "Termo de consentimento",
            "Autorizo o uso dos meus dados para a organização do evento, conforme a LGPD.",
        ),
    ]:
        rascunho = api(
            "POST",
            f"/admin/hackathons/{hid}/termos",
            token,
            json={"tipo": tipo, "versao": "1.0", "titulo": titulo, "conteudo": texto},
        )
        api("POST", f"/admin/hackathons/{hid}/termos/{rascunho['id']}/publicar", token)
        ids.append(rascunho["id"])
    return ids


def preparar_hackathon(org: dict, dados: dict, cenario: str) -> dict:
    token = org["token"]
    # Criado sem datas: a rubrica precisa ser publicada antes do início das inscrições
    h = api(
        "POST",
        "/admin/hackathons",
        token,
        json={
            **dados,
            "status": "INSCRICOES",
            "min_integrantes": 3,
            "max_integrantes": 5,
            "exige_autodeclaracao": False,
        },
    )
    hid = h["id"]
    info = {"id": hid, "nome": dados["nome"], "cenario": cenario, "temas": [], "termos": []}
    if cenario != "rascunho":
        info["termos"] = publicar_termos(token, hid, dados["nome"])
        for titulo, descricao, ods in TEMAS.get(dados["nome"], []):
            tema = api(
                "POST",
                f"/hackathons/{hid}/temas",
                token,
                json={"titulo": titulo, "descricao": descricao, "ods": ods},
            )
            info["temas"].append(tema["id"])
        api(
            "PUT",
            f"/hackathons/{hid}/rubrica",
            token,
            json={
                "criterios": [
                    {"nome": n, "descricao": d, "peso": p, "escala_min": 0, "escala_max": 10}
                    for n, d, p in CRITERIOS
                ]
            },
        )
        api("POST", f"/hackathons/{hid}/rubrica/publicar", token)
        for pergunta, resposta in FAQ:
            api(
                "POST",
                f"/admin/hackathons/{hid}/faq",
                token,
                json={"pergunta": pergunta, "resposta": resposta, "publicado": True},
            )
        for nome, categoria in APOIADORES:
            api(
                "POST",
                f"/admin/hackathons/{hid}/apoiadores",
                token,
                json={
                    "nome": nome,
                    "categoria": categoria,
                    "site_url": f"https://{slug(nome.split()[0])}.{DOMINIO}",
                    "publicado": True,
                },
            )
        if cenario in ("completo", "inscricoes", "em_breve"):
            api(
                "POST",
                f"/admin/hackathons/{hid}/cronograma",
                token,
                json={
                    "nome": "Oficina de ideação",
                    "descricao": "Encontro on-line para formar equipes.",
                    "inicio": iso(2),
                    "fim": iso(2.1),
                    "publicado": True,
                },
            )
    api(
        "PATCH",
        f"/admin/hackathons/{hid}",
        token,
        json={**datas(cenario), "status": STATUS[cenario]},
    )
    return info


participantes: list[dict] = []


def criar_participantes(token_gestor: str, quantidade: int) -> None:
    for nome in NOMES[:quantidade]:
        email = f"{slug(nome.replace(' ', '.'))}@{DOMINIO}"
        api(
            "POST",
            "/admin/usuarios",
            token_gestor,
            json={
                "nome": nome,
                "email": email,
                "papel": "PARTICIPANTE",
                "senha": SENHA,
                "instituicao": random.choice(INSTITUICOES),
                "curso": random.choice(CURSOS),
                "periodo": random.randint(2, 8),
            },
        )
        participantes.append({"nome": nome, "email": email, "token": login(email)})
        contas.append(("Participante", nome, email))


def montar_equipe(
    org: dict, h: dict, nome: str, membros: list[dict], concluir: bool, proposta: bool
):
    lider, *outros = membros
    # Comprovante de cada pessoa neste hackathon, aprovado pela organização
    for p in membros:
        c = api(
            "POST",
            "/comprovantes",
            p["token"],
            json={
                "hackathon_id": h["id"],
                "arquivo_url": f"https://res.cloudinary.com/demo/{slug(p['nome'])}.pdf",
            },
        )
        api("POST", f"/admin/comprovantes/{c['id']}/aprovar", org["token"])
    api(
        "POST",
        f"/hackathons/{h['id']}/termos/aceites",
        lider["token"],
        json={"termos_ids": h["termos"]},
    )
    equipe = api(
        "POST",
        "/equipes",
        lider["token"],
        json={
            "hackathon_id": h["id"],
            "nome": nome,
            "categoria": "ESTUDANTES",
            "tipo_lider": "ESTUDANTE",
            "integrantes": [
                {"nome": p["nome"], "email": p["email"], "tipo_integrante": "ESTUDANTE"}
                for p in outros
            ],
        },
    )
    for p in outros if concluir else outros[:-1]:  # em formação: um convite fica sem resposta
        convite = next(
            c for c in api("GET", "/convites/meus", p["token"]) if c["equipe_id"] == equipe["id"]
        )
        api(
            "POST",
            f"/convites/{convite['id']}/aceitar",
            p["token"],
            json={"termos_ids": h["termos"]},
        )
    if not concluir:
        return
    api("POST", f"/equipes/{equipe['id']}/inscricao/concluir", lider["token"])
    if proposta:
        tema = random.choice(h["temas"])
        api(
            "POST",
            f"/equipes/{equipe['id']}/proposta/rascunho",
            lider["token"],
            json={
                "tema_id": tema,
                "titulo": f"{nome}: solução para o desafio",
                "descricao": "Aplicativo leve, que funciona sem internet e sincroniza "
                "quando há sinal, pensado para o dia a dia das comunidades.",
                "ods": [9, 11],
                "bases_dados": "IBGE e dados abertos estaduais",
            },
        )
        api("POST", f"/equipes/{equipe['id']}/proposta/enviar", lider["token"])


async def ativar_mentores(emails: list[str]) -> None:
    """Pela API a ativação exige o link do e-mail; aqui o mentor já sai pronto para entrar."""
    senha_hash = gerar_hash(SENHA)
    async with async_engine.begin() as conexao:
        await conexao.execute(
            text(
                "UPDATE usuarios SET ativo = true, situacao_conta = 'ATIVA', senha_hash = :s,"
                " mentor_ativado_em = now() AT TIME ZONE 'utc',"
                " mentor_perfil_concluido_em = now() AT TIME ZONE 'utc'"
                " WHERE email = ANY(:e)"
            ),
            {"s": senha_hash, "e": emails},
        )


def main() -> None:
    if (
        os.getenv("CARGA_DEMO_LOCAL") != "1"
        or settings.POSTGRES_HOST not in {"db", "localhost", "127.0.0.1", "::1"}
        or settings.EMAIL_PROVIDER != "console"
    ):
        raise SystemExit("Use somente o Compose local com CARGA_DEMO_LOCAL=1 e e-mail console.")
    if ja_populado():
        raise SystemExit("O banco já tem os dados de exemplo (Hack Ribeirinho 2026). Nada feito.")

    print("Organizações...")
    orgs = [criar_organizacao(o) for o in ORGANIZACOES]

    print("Hackathons, termos, temas, rubricas, FAQ e apoiadores...")
    for indice, dados, cenario in HACKATHONS:
        orgs[indice]["hackathons"].append(preparar_hackathon(orgs[indice], dados, cenario))

    print("Mentores...")
    emails_mentores = []
    for org in orgs:
        if not org["dados"]["mentor"] or not org["hackathons"]:
            continue
        nome, empresa, area = org["dados"]["mentor"]
        email = f"{slug(nome.split()[0])}.mentor@{DOMINIO}"
        api(
            "POST",
            "/admin/mentores",
            org["token"],
            json={
                "nome": nome,
                "email": email,
                "empresa_parceira": empresa,
                "area_atuacao": area,
                "max_equipes": 3,
                "hackathon_id": org["hackathons"][0]["id"],
            },
        )
        emails_mentores.append(email)
        contas.append(("Mentor", f"{nome} ({org['dados']['nome']})", email))
    asyncio.run(ativar_mentores(emails_mentores))

    print("Participantes...")
    criar_participantes(orgs[0]["token"], 26)

    print("Equipes e propostas...")
    ribeirinho = orgs[0]["hackathons"][0]
    acai = orgs[1]["hackathons"][0]
    fila = iter(participantes)
    pegar = lambda n: [next(fila) for _ in range(n)]  # noqa: E731
    montar_equipe(orgs[0], ribeirinho, NOMES_EQUIPES[0], pegar(4), concluir=True, proposta=True)
    montar_equipe(orgs[0], ribeirinho, NOMES_EQUIPES[1], pegar(3), concluir=True, proposta=True)
    montar_equipe(orgs[0], ribeirinho, NOMES_EQUIPES[2], pegar(5), concluir=True, proposta=False)
    montar_equipe(orgs[0], ribeirinho, NOMES_EQUIPES[3], pegar(3), concluir=False, proposta=False)
    montar_equipe(orgs[1], acai, NOMES_EQUIPES[4], pegar(4), concluir=True, proposta=False)
    montar_equipe(orgs[1], acai, NOMES_EQUIPES[5], pegar(3), concluir=True, proposta=False)
    montar_equipe(orgs[1], acai, NOMES_EQUIPES[6], pegar(3), concluir=False, proposta=False)
    # Quem sobrou fica sem equipe, com comprovante pendente no Desafio Açaí Tech
    for p in fila:
        api(
            "POST",
            "/comprovantes",
            p["token"],
            json={
                "hackathon_id": acai["id"],
                "arquivo_url": f"https://res.cloudinary.com/demo/{slug(p['nome'])}.pdf",
            },
        )

    linhas = [f"Senha de todas as contas: {SENHA}", ""]
    linhas += [f"{perfil:<18} {nome:<55} {email}" for perfil, nome, email in contas]
    with open("/tmp/contas_de_exemplo.txt", "w") as arquivo:
        arquivo.write("\n".join(linhas) + "\n")
    print("\nPronto.\n")
    print("\n".join(linhas))


if __name__ == "__main__":
    main()
