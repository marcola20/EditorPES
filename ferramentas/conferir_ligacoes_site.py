# -*- coding: utf-8 -*-
"""Prevê a ligação jogador do site <-> ID do PES que o site faz sozinho (BasePesService.PreencherFaltantesAsync)
e aponta os casos arriscados. Só leitura (API pública do site + save/banco).

    python ferramentas\\conferir_ligacoes_site.py          (baixa o site de novo)
    python ferramentas\\conferir_ligacoes_site.py --cache  (usa dados\\site_cache.json)

Gera dados\\ligacoes_site.txt.
"""
import datetime
import json
import os
import sys
import unicodedata
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor.config import PASTA, Config  # noqa: E402
from editor.sessao import Sessao  # noqa: E402
from editor.site_api import Site  # noqa: E402

CACHE = os.path.join(PASTA, "dados", "site_cache.json")
SAIDA = os.path.join(PASTA, "dados", "ligacoes_site.txt")
# posição PES (0 = GK ... 12 = CF) -> PositionType do site (BasePesService.PosicaoDoPes)
POS_SITE = [1, 2, 3, 4, 5, 6, 8, 10, 7, 9, 11, 13, 12]
APELIDOS_TIMES = {"inter": "internacional", "ec juventude": "juventude"}


def norm(texto):
    """Igual a NomesPes.Normalizar: sem acento, minúsculo, sem apóstrofo, pontuação vira espaço."""
    if not texto:
        return ""
    out = []
    for c in unicodedata.normalize("NFD", texto):
        if unicodedata.category(c) == "Mn" or c in "'’‘`´":
            continue
        out.append(c.lower() if c.isalnum() else " ")
    return " ".join("".join(out).split())


def time_combina(time_pes, time_site):
    if not time_site:
        return False
    a, b = norm(time_pes), norm(time_site)
    if APELIDOS_TIMES.get(a, a) == APELIDOS_TIMES.get(b, b):
        return True
    return f" {b} " in f" {a} "


def desempatar(cands, filtro):
    f = [c for c in cands if filtro(c)]
    return f if f else cands


def ligar(j, por_nome, pos_site, times_de, idade_de):
    """(pid ou None, candidatos iniciais, como decidiu) — mesma regra do site."""
    chave = norm(j["name"])
    apelido = " " not in chave
    cands = list(por_nome.get(chave, []))
    iniciais = list(cands)

    def mesmo_time(p):
        return any(time_combina(t, j.get("teamName")) for t in times_de(p))

    def mesma_idade(p):
        return j.get("age") is not None and j["age"] - idade_de(p) in (0, 1)

    if not cands:
        return None, iniciais, "nenhum jogador do PES com esse nome"
    if len(cands) == 1:
        if apelido and pos_site(cands[0]) != j["positionId"]:
            return None, iniciais, "apelido com posição diferente"
        return cands[0], iniciais, "nome único"
    cands = desempatar(cands, lambda p: pos_site(p) == j["positionId"])
    idade = [p for p in cands if mesma_idade(p)]
    if len(idade) == 1:
        return idade[0], iniciais, "desempate por posição/idade"
    if apelido:
        cands = [p for p in cands if mesmo_time(p)]
        como = "desempate por time"
    else:
        cands = desempatar(cands, mesmo_time)
        cands = desempatar(cands, lambda p: bool(times_de(p)))
        como = "desempate por time / estar num elenco"
    if len(cands) != 1:
        return None, iniciais, f"ambíguo ({len(iniciais)} com esse nome)"
    return cands[0], iniciais, como


def baixar():
    site = Site()
    print("baixando lista do site…")
    lista = site.jogadores()
    dados = {"baixado_em": datetime.datetime.now().isoformat(timespec="seconds"), "jogadores": lista}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)
    return dados


def main():
    if "--cache" in sys.argv and os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            dados = json.load(f)
    else:
        dados = baixar()
    cfg = Config()
    s = Sessao(cfg)
    s.carregar()
    # IDs conferidos à mão (Série A): id do site -> id do PES (1ª e 5ª colunas do TSV, com as correções)
    with open(cfg.site_times, encoding="utf-8") as f:
        correcoes = {int(k): v for k, v in json.load(f).get("correcoes_id", {}).items()}
    curado = {}
    with open(cfg.site_rosters, encoding="utf-8") as f:
        for linha in f:
            c = linha.rstrip("\n").split("\t")
            if len(c) == 6 and c[0].isdigit() and c[4].isdigit():
                curado[int(c[0])] = correcoes.get(int(c[4]), int(c[4]))

    por_nome = defaultdict(list)
    for p in s.jogadores.values():
        por_nome[norm(p.nome)].append(p.id)

    def pos_site(pid):
        return POS_SITE[s.jogadores[pid].pos] if s.jogadores[pid].pos < 13 else 0

    def times_de(pid):
        return [s.times.get(t, "") for t in s.times_do.get(pid, [])]

    def idade_de(pid):
        return s.jogadores[pid].idade

    def desc(pid):
        p = s.jogadores[pid]
        return f"PES {pid} {p.nome} ({p.pos_pt}, {p.idade}a, {s.clube(pid) or 'sem time'})"

    seguros, desempates, sem, errados = [], [], [], []
    ligado = defaultdict(list)
    for j in dados["jogadores"]:
        pid, iniciais, como = ligar(j, por_nome, pos_site, times_de, idade_de)
        certo = curado.get(j["playerId"])
        if pid is None:
            sem.append((j, iniciais, como))
            continue
        ligado[pid].append(j)
        if certo and certo != pid:
            errados.append((j, pid, certo))
        elif como == "nome único":
            seguros.append(j)
        else:
            desempates.append((j, pid, [c for c in iniciais if c != pid], como))

    colisoes = {pid: v for pid, v in ligado.items() if len(v) > 1}

    def site_txt(j):
        return f"site #{j['playerId']} {j['name']} ({j.get('positionName')}, {j.get('age')}a, ovr {j['overall']}, " \
               f"{j.get('teamName') or 'sem time'})"

    L = [f"Ligação site <-> PES prevista pela regra do site — site baixado em {dados['baixado_em']}",
         f"{len(dados['jogadores'])} jogadores: {len(seguros)} seguros · {len(desempates)} por desempate · "
         f"{len(errados)} ERRADOS (conferidos) · {len(colisoes)} colisões · {len(sem)} sem ligação", ""]
    L.append(f"== ERRADOS: diferente do ID conferido em site_rosters.tsv ({len(errados)}) ==")
    for j, pid, certo in errados:
        L.append(f"  {site_txt(j)}\n      site ligaria a {desc(pid)}\n      certo é      {desc(certo)}")
    L.append(f"\n== COLISÕES: dois jogadores do site no mesmo ID do PES ({len(colisoes)}) ==")
    for pid, v in colisoes.items():
        L.append(f"  {desc(pid)} <- " + " | ".join(site_txt(j) for j in v))
    L.append(f"\n== POR DESEMPATE (havia homônimos no PES; conferir) ({len(desempates)}) ==")
    for j, pid, outros, como in sorted(desempates, key=lambda x: x[0]["name"]):
        L.append(f"  {site_txt(j)} -> {desc(pid)} [{como}]")
        for o in outros[:4]:
            L.append(f"      outro: {desc(o)}")
    L.append(f"\n== SEM LIGAÇÃO (fica para a busca manual) ({len(sem)}) ==")
    for j, iniciais, como in sorted(sem, key=lambda x: x[0]["name"]):
        L.append(f"  {site_txt(j)}: {como}")
        for o in iniciais[:4]:
            L.append(f"      candidato: {desc(o)}")
    with open(SAIDA, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(L[1])
    print("->", SAIDA)


if __name__ == "__main__":
    main()
