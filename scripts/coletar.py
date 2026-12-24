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


def extrair_sorteios_do_texto(texto: str) -> list[dict]:
    """
    Procura blocos de horários do Rio (PPT, PTM, PT, PTV, PTN, Coruja/Corujinha, Federal)
    e captura as primeiras 5 milhares válidas (4 dígitos) após cada cabeçalho.
    """
    padrao_bloco = re.compile(
        r"\b(PPT|PTM|PTV|PTN|CORUJINHA|CORUJA|FEDERAL|PT)\b",
        flags=re.I,
    )
    matches = list(padrao_bloco.finditer(texto))
    encontrados: dict[str, dict] = {}

    for idx, match in enumerate(matches):
        sigla_raw = match.group(1).upper()
        sigla = "CORUJA" if sigla_raw in ("CORUJA", "CORUJINHA") else sigla_raw
        if sigla in encontrados:
            continue

        inicio = match.end()
        fim = matches[idx + 1].start() if idx + 1 < len(matches) else min(len(texto), inicio + 500)
        trecho = texto[inicio:fim]

        # Captura milhares no formato "1º 1234", "1º - 1234" ou números isolados de 4 dígitos
        milhares = re.findall(r"(?:\b\d{1,2}\s*[º°o]\s*[-:]?\s*)?(\b\d{4}\b)", trecho)
        # Filtra anos comuns (ex: 2025, 2026) que podem aparecer em datas no cabeçalho
        milhares = [m for m in milhares if m not in ("2024", "2025", "2026", "2027")]

        if len(milhares) >= 5:
            encontrados[sigla] = {
                "horario": sigla,
                "nome": NOMES_SORTEIOS.get(sigla, sigla),
                "premios": montar_premios(milhares[:5]),
            }

    ordem = ["PPT", "PTM", "PT", "PTV", "PTN", "FEDERAL", "CORUJA"]
    return [encontrados[s] for s in ordem if s in encontrados]


def coletar_bichocerto() -> list[dict]:
    url = "https://bichocerto.com/resultados/rj/para-todos/"
    html = baixar_html(url)
    texto = limpar_texto(html)
    return extrair_sorteios_do_texto(texto)


def coletar_portalbrasil() -> list[dict]:
    url = "https://portalbrasil.net/jogodobicho/resultado-do-jogo-do-bicho/"
    html = baixar_html(url)
    texto = limpar_texto(html)
    return extrair_sorteios_do_texto(texto)


def main():
    fuso_br = timezone(timedelta(hours=-3))
    agora = datetime.now(fuso_br)
    caminho = Path("resultados.json")

    fontes = [
        ("bichocerto", coletar_bichocerto),
        ("portalbrasil", coletar_portalbrasil),
    ]

    for nome_fonte, func in fontes:
        try:
            print(f"Tentando fonte: {nome_fonte}...")
            sorteios = func()
            if sorteios:
                saida = {
                    "banca": "RJ",
                    "data": agora.strftime("%Y-%m-%d"),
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
