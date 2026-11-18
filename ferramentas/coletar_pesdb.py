# -*- coding: utf-8 -*-
"""Coleta jogadores do PES 2021 no pesdb.net (atributos + overall real do jogo) para recalcular a fórmula.

    python ferramentas\\coletar_pesdb.py [por_posicao]      (padrão: 450 por posição)

Educado com o site: 1 página por segundo, uma conexão, retoma de onde parou (dados/pesdb/).
O robots.txt do pesdb.net permite; o overall do pesdb é o do PES 2021 original, e a fórmula é a mesma do motor.
"""
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request

PASTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dados", "pesdb")
SAIDA = os.path.join(PASTA, "jogadores.jsonl")
URLS = os.path.join(PASTA, "urls.json")
BASE = "https://pesdb.net"
UA = "EditorPES/1.0 (uso pessoal; formula de overall)"
INTERVALO = 3.0     # o pesdb respondeu 429 (muitas requisições) a 1 por segundo
CHAVES = ["offensive_awareness", "ball_control", "dribbling", "tight_possession", "low_pass", "lofted_pass",
          "finishing", "heading", "place_kicking", "curl", "speed", "acceleration", "kicking_power", "jump",
          "physical_contact", "balance", "stamina", "defensive_awareness", "ball_winning", "aggression",
          "gk_awareness", "gk_catching", "gk_clearing", "gk_reflexes", "gk_reach"]   # ordem da fórmula do editor

_ultimo = [0.0]


def baixar(url):
    espera = INTERVALO - (time.time() - _ultimo[0])
    if espera > 0:
        time.sleep(espera)
    pausa = 60
    for tentativa in range(8):
        try:
            _ultimo[0] = time.time()
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                # o site pediu para ir mais devagar: respeita o Retry-After, senão espera cada vez mais
                pedido = e.headers.get("Retry-After")
                espera = int(pedido) if pedido and pedido.isdigit() else pausa
                print(f"  429 (muitas requisições): esperando {espera}s", flush=True)
                time.sleep(espera)
                pausa = min(pausa * 2, 1200)
                continue
            print(f"  erro {e} em {url}", flush=True)
            if e.code == 404:
                return None
            time.sleep(10 * (tentativa + 1))
        except Exception as e:  # noqa: BLE001
            print(f"  erro {e} em {url}; tentando de novo", flush=True)
            time.sleep(10 * (tentativa + 1))
    sys.exit(f"desisti em {url}: o site continua recusando; rode de novo mais tarde (retoma de onde parou)")


def juntar_urls(por_posicao):
    """URLs espalhadas pela faixa de overall de cada posição (lista ordenada por overall)."""
    if os.path.exists(URLS):
        with open(URLS, encoding="utf-8") as f:
            return json.load(f)
    urls = {}
    for pos in range(13):
        h = baixar(f"{BASE}/pes2021/players/?pos={pos}")
        n = int(re.search(r"Page 1 of ([\d,]+)", h).group(1).replace(",", "")) if h else 1
        paginas = max(1, min(n, round(por_posicao / 24)))
        escolhidas = sorted({1 + round(k * (n - 1) / max(1, paginas - 1)) for k in range(paginas)})
        lista = []
        for p in escolhidas:
            hp = h if p == 1 else baixar(f"{BASE}/pes2021/players/?pos={pos}&page={p}")
            lista += re.findall(r'href="(/pes2021/players/[a-z0-9-]+-\d+)"', hp or "")
        urls[str(pos)] = list(dict.fromkeys(lista))
        print(f"posição {pos}: {len(urls[str(pos)])} jogadores de {n} páginas", flush=True)
    with open(URLS, "w", encoding="utf-8") as f:
        json.dump(urls, f)
    return urls


def ler_jogador(h):
    m = re.search(r'"stats":\{([^}]*)\}', h)
    ov = re.search(r'"overall":(\d+),"position":(\d+)', h)
    if not m or not ov:
        return None
    stats = {k: int(v) for k, v in re.findall(r'"(\w+)":(\d+)', m.group(1))}
    if not all(k in stats for k in CHAVES):
        return None
    pid = re.search(r'"playerId":"(\d+)"', h)
    idade = re.search(r"<dt>Age</dt><dd>(\d+)", h)
    altura = re.search(r"<dt>Height</dt><dd>(\d+)", h)
    estilo = re.search(r"playing_style=(\d+)", h)
    return {"id": int(pid.group(1)) if pid else None, "overall": int(ov.group(1)), "pos": int(ov.group(2)),
            "a": [stats[k] for k in CHAVES], "idade": int(idade.group(1)) if idade else None,
            "altura": int(altura.group(1)) if altura else None, "estilo": int(estilo.group(1)) if estilo else None,
            "extra": {k: v for k, v in stats.items() if k not in CHAVES}}


def main():
    por_posicao = int(sys.argv[1]) if len(sys.argv) > 1 else 450
    os.makedirs(PASTA, exist_ok=True)
    urls = juntar_urls(por_posicao)
    feitos = set()
    if os.path.exists(SAIDA):
        with open(SAIDA, encoding="utf-8") as f:
            for l in f:
                try:
                    feitos.add(json.loads(l)["url"])
                except ValueError:
                    pass  # linha cortada (ex.: PC desligado no meio da gravação)
    todas = [u for pos in sorted(urls, key=int) for u in urls[pos]]
    # embaralha (semente fixa) para que uma coleta interrompida já tenha todas as posições e faixas
    random.Random(2021).shuffle(todas)
    fila = [u for u in todas if u not in feitos]
    print(f"{len(feitos)} já coletados; faltam {len(fila)} (~{len(fila) * INTERVALO / 60:.0f} min)", flush=True)
    with open(SAIDA, "a", encoding="utf-8") as f:
        for k, u in enumerate(fila, 1):
            h = baixar(BASE + u)
            j = ler_jogador(h) if h else None
            if j:
                j["url"] = u
                f.write(json.dumps(j) + "\n")
                f.flush()
            if k % 100 == 0:
                print(f"{len(feitos) + k}/{len(feitos) + len(fila)}", flush=True)
    print("fim", flush=True)


if __name__ == "__main__":
    main()
