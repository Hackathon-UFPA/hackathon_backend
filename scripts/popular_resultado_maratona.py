"""Completa a "Maratona de Dados Abertos 2025" (dados de exemplo) com resultado divulgado.

Roda DEPOIS de popular_banco.py, a partir da pasta scripts, com o Compose local e e-mail console:
    docker compose exec -T -e CARGA_DEMO_LOCAL=1 app python - < popular_resultado_maratona.py

Leva a edição pelo ciclo inteiro, pela API: reabre as datas por um momento, cria os temas, um
segundo avaliador do Comitê Científico, 3 equipes com proposta enviada, distribui as propostas,
avalia com os 2 avaliadores, homologa o resultado (2 aprovadas, 1 reprovada) e devolve a edição
para FINALIZADO com as datas originais. Se o resultado já estiver homologado, não faz nada.
"""

import os
from datetime import UTC, datetime, timedelta

import httpx

from app.const.config import settings

API = "http://localhost:8000"
SENHA = "Exemplo2026"
DOMINIO = "exemplo.com.br"
ORGANIZADOR = f"marina.organizador@faculdade.{DOMINIO}"
COMITE = [f"comite@faculdade.{DOMINIO}", f"comite2@faculdade.{DOMINIO}"]
NOME = "Maratona de Dados Abertos 2025"
agora = datetime.now(UTC)
cliente = httpx.Client(base_url=API, timeout=60, trust_env=False)


def iso(delta_dias: float) -> str:
    return (agora + timedelta(days=delta_dias)).isoformat()


def api(metodo, caminho, token=None, esperado=(200, 201, 204), **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    resposta = cliente.request(metodo, caminho, headers=headers, **kw)
    if resposta.status_code not in esperado:
        raise SystemExit(f"{metodo} {caminho} -> {resposta.status_code}: {resposta.text[:600]}")
    return resposta.json() if resposta.content else None


def login(email):
    return api("POST", "/auth/login", json={"email": email, "senha": SENHA})["access_token"]


TEMAS = [
    ("Mobilidade urbana", "Ônibus, ciclovias e trânsito a partir de dados abertos.", [9, 11]),
    (
        "Transparência dos gastos públicos",
        "Visualizar e fiscalizar o orçamento da cidade.",
        [16, 17],
    ),
]
EQUIPES = [
    # (nome, integrantes, título, aprovada?, faixa de notas)
    (
        "Dados no Ponto",
        ["ana.clara.souza", "bruno.farias", "camila.rocha"],
        "Ônibus na Hora: previsão de chegada com GPS aberto",
        True,
        (8.5, 9.8),
    ),
    (
        "Lupa Cidadã",
        ["davi.nogueira", "eduarda.lima", "felipe.cardoso"],
        "Gasto Claro: painel do orçamento por bairro",
        True,
        (7.6, 8.9),
    ),
    (
        "Mapa Vivo",
        ["gabriela.pinheiro", "heitor.barros", "isabela.moura"],
        "Rotas Seguras: mapa colaborativo de ciclovias",
        False,
        (5.0, 6.6),
    ),
]
PARECERES = {
    True: "Proposta clara, bem fundamentada nos dados abertos "
    "e com impacto direto para a população.",
    False: "Ideia relevante, mas a proposta ainda não mostra "
    "como os dados serão obtidos e mantidos.",
}


def main():
    if (
        os.getenv("CARGA_DEMO_LOCAL") != "1"
        or settings.POSTGRES_HOST not in {"db", "localhost", "127.0.0.1", "::1"}
        or settings.EMAIL_PROVIDER != "console"
    ):
        raise SystemExit("Use somente o Compose local com CARGA_DEMO_LOCAL=1 e e-mail console.")
    org = login(ORGANIZADOR)
    h = next((x for x in api("GET", "/admin/hackathons", org) if x["nome"] == NOME), None)
    if h is None:
        raise SystemExit(f'"{NOME}" não encontrado: rode antes scripts/popular_banco.py.')
    hid = h["id"]
    resultado = api("GET", f"/admin/hackathons/{hid}/resultado", org)
    if resultado.get("homologado") or resultado.get("homologado_em"):
        raise SystemExit("O resultado da Maratona já está homologado. Nada feito.")
    campos_de_data = [
        "inscricoes_inicio",
        "inscricoes_fim",
        "homologacao_fim",
        "propostas_inicio",
        "propostas_fim",
        "data_inicio",
        "data_fim",
    ]
    originais = {k: h[k] for k in campos_de_data}

    print("Reabrindo a edição por um momento...")
    api(
        "PATCH",
        f"/admin/hackathons/{hid}",
        org,
        json={
            "status": "INSCRICOES",
            "inscricoes_inicio": iso(-10),
            "inscricoes_fim": iso(5),
            "homologacao_fim": iso(6),
            "propostas_inicio": iso(-5),
            "propostas_fim": iso(10),
            "data_inicio": iso(12),
            "data_fim": iso(13),
        },
    )

    print("Temas e segundo avaliador...")
    temas = [
        api("POST", f"/hackathons/{hid}/temas", org, json={"titulo": t, "descricao": d, "ods": o})[
            "id"
        ]
        for t, d, o in TEMAS
    ]
    api(
        "POST",
        "/admin/usuarios",
        org,
        esperado=(201, 409),
        json={
            "nome": "Profa. Helena Cordeiro",
            "email": COMITE[1],
            "papel": "COMITE_CIENTIFICO",
            "senha": SENHA,
        },
    )
    termos = [t["id"] for t in api("GET", f"/hackathons/{hid}/termos/vigentes")]

    print("Equipes e propostas...")
    propostas = {}
    for i, (nome, pessoas, titulo, aprovada, faixa) in enumerate(EQUIPES):
        tokens = {p: login(f"{p}@{DOMINIO}") for p in pessoas}
        for p, tok in tokens.items():
            c = api(
                "POST",
                "/comprovantes",
                tok,
                json={
                    "hackathon_id": hid,
                    "arquivo_url": f"https://res.cloudinary.com/demo/{p}-maratona.pdf",
                },
            )
            api("POST", f"/admin/comprovantes/{c['id']}/aprovar", org)
        lider, *outros = pessoas
        api("POST", f"/hackathons/{hid}/termos/aceites", tokens[lider], json={"termos_ids": termos})
        equipe = api(
            "POST",
            "/equipes",
            tokens[lider],
            json={
                "hackathon_id": hid,
                "nome": nome,
                "categoria": "ESTUDANTES",
                "tipo_lider": "ESTUDANTE",
                "integrantes": [
                    {
                        "nome": p.replace(".", " ").title(),
                        "email": f"{p}@{DOMINIO}",
                        "tipo_integrante": "ESTUDANTE",
                    }
                    for p in outros
                ],
            },
        )
        for p in outros:
            convite = next(
                c for c in api("GET", "/convites/meus", tokens[p]) if c["equipe_id"] == equipe["id"]
            )
            api(
                "POST", f"/convites/{convite['id']}/aceitar", tokens[p], json={"termos_ids": termos}
            )
        api("POST", f"/equipes/{equipe['id']}/inscricao/concluir", tokens[lider])
        api(
            "POST",
            f"/equipes/{equipe['id']}/proposta/rascunho",
            tokens[lider],
            json={
                "tema_id": temas[i % len(temas)],
                "titulo": titulo,
                "descricao": "Aplicativo e painel web construídos sobre o portal de dados "
                "abertos da prefeitura, com atualização diária e acesso gratuito.",
                "ods": [11, 16],
                "bases_dados": "Portal de Dados Abertos municipal e IBGE",
            },
        )
        enviada = api("POST", f"/equipes/{equipe['id']}/proposta/enviar", tokens[lider])
        propostas[enviada["id"]] = (aprovada, faixa)

    print("Distribuição e avaliação...")
    api(
        "PATCH",
        f"/admin/hackathons/{hid}/avaliacao/configuracao",
        org,
        json={"avaliadores_por_proposta": 2},
    )
    api("POST", f"/admin/hackathons/{hid}/avaliacoes/distribuir", org)
    criterios = api("GET", f"/hackathons/{hid}/rubrica")["criterios"]
    passo = 0
    for email in COMITE:
        avaliador = login(email)
        for proposta in api("GET", "/avaliador/propostas", avaliador):
            if proposta["id"] not in propostas:
                continue
            aprovada, (minima, maxima) = propostas[proposta["id"]]
            notas = []
            for c in criterios:
                passo += 1
                nota = minima + (maxima - minima) * ((passo * 37) % 10) / 9
                notas.append({"criterio_id": c["id"], "nota": f"{min(nota, c['escala_max']):.1f}"})
            api(
                "POST",
                f"/avaliador/propostas/{proposta['id']}/avaliacao/enviar",
                avaliador,
                json={
                    "notas": notas,
                    "parecer": PARECERES[aprovada],
                    "recomendacao": "APROVACAO" if aprovada else "REPROVACAO",
                },
            )

    print("Encerrando o prazo de propostas e homologando o resultado...")
    api("PATCH", f"/admin/hackathons/{hid}", org, json={**originais, "status": "EM_AVALIACAO"})
    aprovadas = [pid for pid, (aprovada, _) in propostas.items() if aprovada]
    api(
        "POST",
        f"/admin/hackathons/{hid}/resultado/homologar",
        org,
        json={"propostas_aprovadas": aprovadas},
    )
    api("PATCH", f"/admin/hackathons/{hid}", org, json={"status": "FINALIZADO"})

    publicas = api("GET", f"/hackathons/{hid}/propostas-aprovadas")
    print("\nPronto. Propostas aprovadas publicadas:")
    for item in publicas.get("propostas", publicas) if isinstance(publicas, dict) else publicas:
        print(" -", item.get("equipe_nome") or item.get("equipe"), "|", item.get("titulo"))


if __name__ == "__main__":
    main()
