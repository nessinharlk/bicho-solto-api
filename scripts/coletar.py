import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

# Tabela oficial dos 25 grupos do Jogo do Bicho
GRUPOS = {
    1: "Avestruz", 2: "Águia", 3: "Burro", 4: "Borboleta", 5: "Cachorro",
    6: "Cabra", 7: "Carneiro", 8: "Camelo", 9: "Cobra", 10: "Coelho",
    11: "Cavalo", 12: "Elefante", 13: "Galo", 14: "Gato", 15: "Jacaré",
    16: "Leão", 17: "Macaco", 18: "Porco", 19: "Pavão", 20: "Peru",
    21: "Touro", 22: "Tigre", 23: "Urso", 24: "Veado", 25: "Vaca",
}

NOMES_SORTEIOS = {
    "PPT": "Para Todos (09h)",
    "PTM": "Para Todos Manhã",
    "PT": "Para Todos",
    "PTV": "Para Todos Vespertino",
    "PTN": "Para Todos Noite",
    "CORUJA": "Corujinha",
    "COR": "Corujinha",
    "FEDERAL": "Loteria Federal",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
}


def milhar_para_grupo_e_bicho(milhar: str) -> tuple[str, str]:
    dezena = int(milhar[-2:])
    grupo = 25 if dezena == 0 else (dezena - 1) // 4 + 1
    return f"{grupo:02d}", GRUPOS[grupo]


def baixar_html(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def limpar_texto(html: str) -> str:
    texto = re.sub(r"<script.*?</script>", " ", html, flags=re.S | re.I)
    texto = re.sub(r"<style.*?</style>", " ", texto, flags=re.S | re.I)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = unescape(texto)
    return re.sub(r"\s+", " ", texto).strip()


def montar_premios(milhares: list[str]) -> list[dict]:
    premios = []
    for i, m in enumerate(milhares[:5]):
        grupo, bicho = milhar_para_grupo_e_bicho(m)
        premios.append({
            "posicao": i + 1,
            "milhar": m,
            "grupo": grupo,
            "bicho": bicho,
        })
    return premios


def extrair_sorteios_do_texto(texto: str) -> dict[str, list[dict]]:
    """
    Lê os blocos "Resultado PT-RJ 14:30 24/12/2026 ... 1º 3700 25 Vaca ...".
    Usa a data escrita em cada bloco, nunca a do relógio, e devolve os sorteios de cada dia: {data: [sorteios]}.
    Um prêmio só vale se o grupo publicado ao lado bater com o número.
    """
    cabecalho = re.compile(
        r"Resultado\s+(PPT|PTM|PTV|PTN|PT|CORUJINHA|CORUJA|FEDERAL)\b\D*?(?:\d{1,2}[:h]\d{0,2}\s+)?(\d{2})/(\d{2})/(\d{4})",
        flags=re.I,
    )
    matches = list(cabecalho.finditer(texto))
    por_dia: dict[str, dict[str, dict]] = {}

    for idx, match in enumerate(matches):
        sigla = match.group(1).upper()
        sigla = "CORUJA" if sigla == "CORUJINHA" else sigla
        data = f"{match.group(4)}-{match.group(3)}-{match.group(2)}"
        fim = matches[idx + 1].start() if idx + 1 < len(matches) else len(texto)
        trecho = texto[match.end():fim]

        milhares = []
        for posicao in range(1, 6):
            achado = re.search(rf"(?<!\d){posicao}\s*º\D*?(\d{{4}})\s+(\d{{1,2}})(?!\d)", trecho)
            if not achado or int(milhar_para_grupo_e_bicho(achado.group(1))[0]) != int(achado.group(2)):
                break
            milhares.append(achado.group(1))

        if len(milhares) == 5:
            por_dia.setdefault(data, {}).setdefault(sigla, {
                "horario": sigla,
                "nome": NOMES_SORTEIOS.get(sigla, sigla),
                "premios": montar_premios(milhares),
            })

    return {data: em_ordem(sorteios.values()) for data, sorteios in por_dia.items()}


ORDEM = ["PPT", "PTM", "PT", "PTV", "PTN", "FEDERAL", "CORUJA"]
DIAS_NO_HISTORICO = 100
# a partir de que hora cada sorteio já deveria ter saído
HORAS = {"PPT": "09:30", "PTM": "11:30", "PT": "14:30", "PTV": "16:30", "PTN": "18:30", "FEDERAL": "20:00", "CORUJA": "21:30"}


def em_ordem(sorteios) -> list[dict]:
    return sorted(sorteios, key=lambda s: ORDEM.index(s["horario"]))


def juntar(antigos: list[dict], novos: list[dict]) -> list[dict]:
    """O número novo corrige o antigo; o que já estava salvo não some."""
    return em_ordem({s["horario"]: s for s in antigos + novos}.values())


def faltando(agora: datetime, salvos: list[dict]) -> list[str]:
    """Sorteios de hoje que já deveriam ter saído e ainda não estão salvos."""
    if agora.weekday() == 6:
        esperados = ["PT", "PTV"]
    elif agora.weekday() == 2:
        esperados = ["PPT", "PTM", "PT", "PTV", "FEDERAL", "CORUJA"]
    else:
        esperados = ["PPT", "PTM", "PT", "PTV", "PTN", "CORUJA"]
    tem = {s["horario"] for s in salvos}
    return [s for s in esperados if HORAS[s] <= agora.strftime("%H:%M") and s not in tem]


def ler_json(caminho: Path, vazio: dict) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else vazio


def gravar(caminho: Path, dados: dict, recuo=None) -> None:
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=recuo), encoding="utf-8")


def coletar_bichocerto() -> dict[str, list[dict]]:
    url = "https://bichocerto.com/resultados/rj/para-todos/"
    html = baixar_html(url)
    texto = limpar_texto(html)
    return extrair_sorteios_do_texto(texto)


def main(agora=None, coletar=coletar_bichocerto, pasta=Path(".")):
    agora = agora or datetime.now(timezone(timedelta(hours=-3)))
    hoje = agora.strftime("%Y-%m-%d")
    arquivo, arquivo_historico = pasta / "resultados.json", pasta / "historico.json"
    atual = ler_json(arquivo, {"data": "", "sorteios": []})
    historico = ler_json(arquivo_historico, {"banca": "RJ", "dias": []})
    dias = {d["data"]: d["sorteios"] for d in historico["dias"]}
    if atual["data"]:
        dias[atual["data"]] = juntar(dias.get(atual["data"], []), atual["sorteios"])

    # nas tentativas automáticas, só acessa o site se ainda faltar algum sorteio
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not faltando(agora, dias.get(hoje, [])):
        print("Nada faltando agora. Não acessei o site.")
        return

    try:
        achados = {d: s for d, s in coletar().items() if d <= hoje}
    except Exception as e:
        print(f"Erro na busca: {e}")
        achados = {}
    if not achados:
        print("Nenhum sorteio válido desta vez. Mantendo o que já estava salvo.")
        return

    for data, sorteios in achados.items():
        dias[data] = juntar(dias.get(data, []), sorteios)
    data = max(dias)
    corte = (datetime.strptime(data, "%Y-%m-%d") - timedelta(days=DIAS_NO_HISTORICO)).strftime("%Y-%m-%d")
    lista = [{"data": d, "sorteios": dias[d]} for d in sorted(dias, reverse=True) if d >= corte]
    momento = agora.isoformat(timespec="seconds")

    # só grava quando muda algum número
    if (atual["data"], atual["sorteios"]) != (data, dias[data]):
        gravar(arquivo, {"banca": "RJ", "data": data, "atualizado_em": momento, "fonte": "bichocerto", "status": "online", "sorteios": dias[data]}, 2)
    if historico["dias"] != lista:
        gravar(arquivo_historico, {"banca": "RJ", "atualizado_em": momento, "dias": lista})
    print(f"{data}: {len(dias[data])} sorteio(s). Histórico: {len(lista)} dia(s).")


if __name__ == "__main__":
    main()
