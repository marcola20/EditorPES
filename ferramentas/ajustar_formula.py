# -*- coding: utf-8 -*-
"""Recalcula a fórmula de overall com os dados do pesdb (dados/pesdb/jogadores.jsonl) e compara com a atual.

    python ferramentas\\ajustar_formula.py            (só relatório)
    python ferramentas\\ajustar_formula.py gravar     (grava referencia/formula_pes21.json; a antiga vira backup)

Modelo (versão 2), por posição EXATA, só com jogadores registrados na posição:
    s       = soma(w1 · [25 atributos, pé fraco])                   (soma ponderada)
    overall = soma(w2 · [25 atributos, pé fraco, degraus de s])      (a soma passa por uma curva)
Degraus de s = max(0, s - t) para t = 50, 55, ..., 95. Pé fraco = uso e precisão (2, 3, 4; 1 é a base).
Linear puro estaciona em ~56% de acerto exato no pesdb; a curva + pé fraco chega a ~66% (e ~72% no jogo do Marcos).

Dados do SEU jogo entram no ajuste com peso 10 (validação cruzada: 75% -> 80% de acerto exato no jogo):
  - jogadores dos 18 times da Série A, que o Marcos conferiu 100% no jogo: overall do jogo = overall do site;
  - todas as observações registradas (histórico de "vi no jogo").
Validação: 20% do pesdb fica de fora e serve de teste.
"""
import datetime
import json
import math
import os
import random
import shutil
import sys
import tempfile
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor.config import PASTA, Config  # noqa: E402
from editor.formato import POSICOES  # noqa: E402
from editor.overall import Formula, historico  # noqa: E402

DADOS = os.path.join(PASTA, "dados", "pesdb", "jogadores.jsonl")
NOS = list(range(50, 96, 5))
PESO_JOGO = 10


def resolver(A, b):
    """Gauss com pivô parcial (A n×n)."""
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-12:
            continue
        for r in range(n):
            if r != c and M[r][c]:
                f = M[r][c] / M[c][c]
                M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] if abs(M[i][i]) > 1e-12 else 0.0 for i in range(n)]


def minimos_quadrados(X, y, ridge=1e-3):
    """Pesos (a última coluna é a constante); colunas sem variação ficam 0."""
    usadas = [i for i in range(len(X[0])) if len({x[i] for x in X}) > 1 or i == len(X[0]) - 1]
    k = len(usadas)
    A = [[0.0] * k for _ in range(k)]
    b = [0.0] * k
    for x, t in zip(X, y):
        xs = [x[i] for i in usadas]
        for r in range(k):
            xr = xs[r]
            if xr:
                b[r] += xr * t
                Ar = A[r]
                for c in range(k):
                    Ar[c] += xr * xs[c]
    for r in range(k - 1):
        A[r][r] += ridge * len(X)
    w = resolver(A, b)
    out = [0.0] * len(X[0])
    for j, i in enumerate(usadas):
        out[i] = round(w[j], 6)
    return out


def pe_vetor(uso, prec):
    return [1.0 if uso == k else 0.0 for k in (2, 3, 4)] + [1.0 if prec == k else 0.0 for k in (2, 3, 4)]


def pe_de(l):
    if "pe" in l:
        return tuple(l["pe"])
    return l["extra"].get("weak_foot_usage", 2), l["extra"].get("weak_foot_accuracy", 2)


def ajustar_posicao(linhas):
    """Mínimos quadrados ponderados (linha com peso p entra multiplicada por raiz de p)."""
    raiz = [math.sqrt(l.get("peso", 1.0)) for l in linhas]
    X = [[v * r for v in l["a"] + pe_vetor(*pe_de(l)) + [1.0]] for l, r in zip(linhas, raiz)]
    y = [l["overall"] * r for l, r in zip(linhas, raiz)]
    w1 = minimos_quadrados(X, y)
    X2 = []
    for x, r in zip(X, raiz):
        s = sum(a * b for a, b in zip(w1, x)) / r
        X2.append(x[:-1] + [max(0.0, s - t) * r for t in NOS] + [x[-1]])
    return {"w1": w1, "w2": minimos_quadrados(X2, y)}


def montar(linhas):
    pe_comum = Counter(pe_de(l) for l in linhas).most_common(1)[0][0]
    return {"versao": 2, "modelo": "curva+pe_fraco", "nos": NOS, "pe_padrao": list(pe_comum),
            "posicoes": {nome: ajustar_posicao([l for l in linhas if l["pos"] == pos])
                         for pos, nome in enumerate(POSICOES)}}


def carregar_formula(dados):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(dados, f)
    try:
        return Formula(f.name)
    finally:
        os.remove(f.name)


def medir(pares):
    """pares = [(estimado, real)] -> (erro médio, % exato arredondando, % dentro de ±1)."""
    if not pares:
        return float("nan"), float("nan"), float("nan")
    err = [abs(e - r) for e, r in pares]
    exato = sum(math.floor(e + 0.5) == r for e, r in pares) / len(pares)
    um = sum(abs(math.floor(e + 0.5) - r) <= 1 for e, r in pares) / len(pares)
    return sum(err) / len(err), exato, um


def dados_do_jogo():
    """Exemplos do jogo do Marcos, no formato do pesdb e com peso PESO_JOGO (ver docstring do módulo)."""
    from editor.sessao import Sessao
    s = Sessao(Config())
    s.carregar()
    vistos = {}
    for chave, o in s.observacoes.items():
        pid = int(chave)
        if pid in s.jogadores:
            for h in historico(o):
                vistos[(pid, tuple(h["atributos"]), h["pos"])] = h["visto"]
    # todos os jogadores do site estão conferidos no jogo (29/09): overall do jogo = overall do site
    for j in s.lista_site():
        alvo = s.alvo_site(j.id)
        if alvo is not None:
            vistos.setdefault((j.id, tuple(j.atributos), j.pos), alvo)
    return [{"a": list(a), "pos": pos, "overall": v, "pe": s.jogadores[pid].pe, "peso": PESO_JOGO}
            for (pid, a, pos), v in vistos.items()]


def observacoes_do_jogo():
    """(pos, atributos, pé fraco, visto) de todas as vezes que o overall foi visto no jogo."""
    from editor.sessao import Sessao
    s = Sessao(Config())
    s.carregar()
    pontos = []
    for chave, o in s.observacoes.items():
        pid = int(chave)
        if pid not in s.jogadores:
            continue
        for h in historico(o):
            pontos.append((h["pos"], h["atributos"], s.jogadores[pid].pe, h["visto"]))
    return pontos


def main():
    linhas = [json.loads(l) for l in open(DADOS, encoding="utf-8") if l.strip()]
    linhas = list({l["url"]: l for l in linhas}.values())
    rnd = random.Random(7)
    rnd.shuffle(linhas)
    corte = int(len(linhas) * 0.8)
    treino, teste = linhas[:corte], linhas[corte:]
    atual = Formula(Config().formula)
    nova = carregar_formula(montar(treino))

    print(f"{len(linhas)} jogadores do pesdb ({len(treino)} treino / {len(teste)} teste)\n")
    print(f"{'pos':4} {'n':>5} | {'ATUAL erro':>10} {'exato':>6} {'±1':>5} | {'NOVA erro':>9} {'exato':>6} {'±1':>5}")
    tot_a, tot_n = [], []
    for pos, nome in enumerate(POSICOES):
        te = [l for l in teste if l["pos"] == pos]
        pa = [(atual.conta(l["a"], pos, pe_de(l)), l["overall"]) for l in te]
        pn = [(nova.conta(l["a"], pos, pe_de(l)), l["overall"]) for l in te]
        tot_a += pa
        tot_n += pn
        ea, xa, ua = medir(pa)
        en, xn, un = medir(pn)
        print(f"{nome:4} {len([l for l in linhas if l['pos'] == pos]):5} | {ea:10.2f} {xa:6.0%} {ua:5.0%} | "
              f"{en:9.2f} {xn:6.0%} {un:5.0%}")
    ea, xa, ua = medir(tot_a)
    en, xn, un = medir(tot_n)
    print(f"{'tudo':4} {len(teste):5} | {ea:10.2f} {xa:6.0%} {ua:5.0%} | {en:9.2f} {xn:6.0%} {un:5.0%}   (só teste)")

    obs = observacoes_do_jogo()
    if obs:
        pa = [(atual.conta(a, pos, pe), v) for pos, a, pe, v in obs]
        pn = [(nova.conta(a, pos, pe), v) for pos, a, pe, v in obs]
        ea, xa, _ = medir(pa)
        en, xn, _ = medir(pn)
        print(f"\nno SEU jogo ({len(obs)} overalls vistos): atual erro {ea:.2f}, exato {xa:.0%} | "
              f"nova erro {en:.2f}, exato {xn:.0%}")

    jogo = dados_do_jogo()
    print(f"\nexemplos do seu jogo que entram no ajuste final (peso {PESO_JOGO}): {len(jogo)}")
    if len(sys.argv) > 1 and sys.argv[1] == "gravar":
        final = montar(linhas + jogo)   # ajuste final: pesdb + seu jogo
        destino = Config().formula
        agora = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        shutil.copy2(destino, destino.replace(".json", f"_antes_{agora}.json"))
        with open(destino, "w", encoding="utf-8") as f:
            json.dump(final, f, indent=1)
        print(f"\nfórmula gravada em {destino} (backup da anterior ao lado)")


if __name__ == "__main__":
    main()
