import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
import urllib.request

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
    "FEDERAL": "Loteria Federal",
}

def milhar_para_grupo_e_bicho(milhar: str) -> tuple[str, str]:
    dezena = int(milhar[-2:])
    if dezena == 0:
        grupo = 25
    else:
        grupo = (dezena - 1) // 4 + 1
    return f"{grupo:02d}", GRUPOS[grupo]

def carregar_json_atual(caminho: Path) -> dict:
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))
    return {
        "banca": "RJ",
        "data": "",
        "atualizado_em": "",
        "status": "pendente",
        "sorteios": [],
    }

def coletar_de_fonte_html(url: str) -> list[dict]:
    """
    Faz a leitura do HTML da fonte e extrai blocos de sorteio.
    Adapte as regex/seletores conforme o site que você escolher como fonte.
    """
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; BichoSoltoBot/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="ignore")

    # Exemplo genérico: captura milhares de 4 dígitos em tabelas
    # ATENÇÃO: ajuste o seletor/regex para a estrutura real da sua fonte.
    milhares = re.findall(r"\b(\d{4})\b", html)
    if len(milhares) < 5:
        return []

    return [
        {
            "horario": "PT",
            "nome": NOMES_SORTEIOS["PT"],
            "premios": [
                {
                    "posicao": i + 1,
                    "milhar": m,
                    "grupo": milhar_para_grupo_e_bicho(m)[0],
                    "bicho": milhar_para_grupo_e_bicho(m)[1],
                }
                for i, m in enumerate(milhares[:5])
            ],
        }
    ]

def main():
    fuso_br = timezone(timedelta(hours=-3))
    agora = datetime.now(fuso_br)
    caminho = Path("resultados.json")
    atual = carregar_json_atual(caminho)

    # Coloque aqui a URL da fonte que você deseja consultar
    FONTE_URL = ""  # Ex: "https://site-de-resultados.com.br/rj"

    if not FONTE_URL:
        print("Nenhuma FONTE_URL configurada. Mantendo o arquivo atual.")
        return

    try:
        novos_sorteios = coletar_de_fonte_html(FONTE_URL)
        if not novos_sorteios:
            print("Nenhum sorteio válido encontrado. Mantendo o arquivo anterior.")
            return

        saida = {
            "banca": "RJ",
            "data": agora.strftime("%Y-%m-%d"),
            "atualizado_em": agora.isoformat(timespec="seconds"),
            "status": "online",
            "sorteios": novos_sorteios,
        }
        caminho.write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
        print("resultados.json atualizado com sucesso!")
    except Exception as e:
        print(f"Falha na coleta ({e}). Mantendo o último arquivo válido.")

if __name__ == "__main__":
    main()
