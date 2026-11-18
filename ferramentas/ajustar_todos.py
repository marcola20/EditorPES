# -*- coding: utf-8 -*-
"""Acerta no save os jogadores do site SEM TIME NO SITE, pela fórmula, do maior overall para o menor.

    python ferramentas\\ajustar_todos.py            (ensaio: mostra o que faria, não grava)
    python ferramentas\\ajustar_todos.py --gravar [--esperar]

Nunca mexe (regra do Marcos, 29/09):
  - em jogador que está em algum dos 18 times da Série A do site (Sessao.times_intocaveis);
  - em jogador que já tem time no site;
  - em jogador sem ligação CONFIRMADA com o site.
Quem precisa descer abaixo dos atributos originais desce (o objetivo é ficar igual ao site).
"Esperado no jogo" = overall visto (histórico) quando existe; senão, a fórmula. Não cria observações.
Relatório em dados/ajustar_todos.log.
"""
import datetime
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor.config import PASTA, Config  # noqa: E402
from editor.gravacao import processos_abertos  # noqa: E402
from editor.overall import arredondar  # noqa: E402
from editor.sessao import Sessao  # noqa: E402

LOG = os.path.join(PASTA, "dados", "ajustar_todos.log")


def planejar(s):
    """Define os pendentes na sessão e devolve (linhas do relatório, contagens)."""
    site = s.ligacoes.site
    cont = {"com time no site": 0, "em time da Série A": 0, "já certos": 0, "ajustados": 0, "sem como": 0,
            "sem ligação confirmada": 0}
    confirmados = s.ligacoes.site_do_pes()   # pes -> id do site
    for sid, j in site.items():
        if not j.get("teamName") and not s.ligacoes.pes_de(sid):
            cont["sem ligação confirmada"] += 1
        elif not j.get("teamName") and (s.ligacoes.dados.get(str(sid)) or {}).get("status") != "confirmado":
            cont["sem ligação confirmada"] += 1
    linhas = []
    candidatos = []
    for pes, sid in confirmados.items():
        j = site.get(sid)
        if j is None or pes not in s.jogadores:
            continue
        if j.get("teamName"):
            cont["com time no site"] += 1
            continue
        if s.em_time_intocavel(pes):
            cont["em time da Série A"] += 1
            continue
        candidatos.append((j["overall"], pes, j))
    for alvo, pes, j in sorted(candidatos, key=lambda x: (-x[0], s.jogadores[x[1]].nome)):
        jog = s.jogadores[pes]
        cal = s.overall_calibrado(pes)
        esperado = arredondar(cal if cal is not None else s.overall(pes))
        origem = "visto" if cal is not None else "fórmula"
        clube = s.clube(pes) or "sem clube"
        if esperado == alvo:
            cont["já certos"] += 1
            continue
        r = s.ajustar(pes, esperado, alvo, True, registrar=False)
        mud = r.mudancas(jog.atributos)
        if not mud or not r.alcancou:
            s.descartar(pes)
            cont["sem como"] += 1
            linhas.append(f"  SEM COMO  site {alvo:2} | {jog.nome:26} ({clube}) jogo ~{esperado} ({origem}): "
                          + " ".join(r.avisos))
            continue
        cont["ajustados"] += 1
        linhas.append(f"  site {alvo:2} | {jog.nome:26} {jog.pos_pt:4} ({clube}) jogo ~{esperado} ({origem}) -> {alvo}: "
                      + ", ".join(f"{k} {v:+d}" for k, v in mud.items()))
    return linhas, cont


def main():
    args = sys.argv[1:]
    cfg = Config()
    gravar = "--gravar" in args
    if gravar and "--esperar" in args:
        while processos_abertos(cfg):
            time.sleep(10)
        time.sleep(15)
    elif gravar and processos_abertos(cfg):
        sys.exit("Feche o PES antes (ou use --esperar).")
    s = Sessao(cfg)
    s.carregar()
    linhas, cont = planejar(s)
    s.montar_novos()   # valida tudo antes de gravar
    for pid in s.pendentes:   # conferência final da regra, por código
        assert not s.em_time_intocavel(pid), f"{s.jogadores[pid].nome} está em time da Série A"
    rel = [f"Ajustar os sem time no site — {datetime.datetime.now():%Y-%m-%d %H:%M} — "
           f"{'GRAVADO' if gravar else 'ENSAIO (nada gravado)'}",
           " · ".join(f"{k}: {v}" for k, v in cont.items()), ""]
    if gravar and s.pendentes:
        info = s.gravar()
        rel.append(f"Backups: {os.path.basename(info['save'])} / {os.path.basename(info['banco'])}\n")
    rel += linhas
    with open(LOG, "w", encoding="utf-8") as f:
        f.write("\n".join(rel) + "\n")
    print("\n".join(rel[:2]), flush=True)


if __name__ == "__main__":
    main()
