import json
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


def extrair_sorteios_do_texto(texto: str) -> tuple[str, list[dict]]:
    """
    Lê os blocos "Resultado PT-RJ 14:30 24/12/2026 ... 1º 3700 25 Vaca ...".
    Usa a data escrita em cada bloco, nunca a do relógio, e devolve só o dia mais novo: (data, sorteios).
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

    if not por_dia:
        return "", []
    data = max(por_dia)
    ordem = ["PPT", "PTM", "PT", "PTV", "PTN", "FEDERAL", "CORUJA"]
    return data, [por_dia[data][s] for s in ordem if s in por_dia[data]]


def coletar_bichocerto() -> tuple[str, list[dict]]:
    url = "https://bichocerto.com/resultados/rj/para-todos/"
    html = baixar_html(url)
    texto = limpar_texto(html)
    return extrair_sorteios_do_texto(texto)


def main():
    fuso_br = timezone(timedelta(hours=-3))
    agora = datetime.now(fuso_br)
    caminho = Path("resultados.json")

    fontes = [
        ("bichocerto", coletar_bichocerto),
    ]

    for nome_fonte, func in fontes:
        try:
            print(f"Tentando fonte: {nome_fonte}...")
            data, sorteios = func()
            if sorteios and data <= agora.strftime("%Y-%m-%d"):
                saida = {
                    "banca": "RJ",
                    "data": data,
                    "atualizado_em": agora.isoformat(timespec="seconds"),
                    "fonte": nome_fonte,
                    "status": "online",
                    "sorteios": sorteios,
                }
                caminho.write_text(
                    json.dumps(saida, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                print(f"Sucesso com {nome_fonte}! {len(sorteios)} sorteio(s) salvo(s).")
                return
            print(f"Fonte {nome_fonte} não retornou sorteios válidos.")
        except Exception as e:
            print(f"Erro na fonte {nome_fonte}: {e}")

    print("Nenhuma fonte funcionou desta vez. Mantendo o último resultados.json válido.")


if __name__ == "__main__":
    main()
