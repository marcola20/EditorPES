# -*- coding: utf-8 -*-
"""Põe no jogo a idade que está no site, para todos os jogadores com ligação confirmada.

    python ferramentas\\atualizar_idades.py                 (ensaio: só conta)
    python ferramentas\\atualizar_idades.py --gravar [--esperar] [--sem-serie-a]

A idade não entra no overall. Grava na ficha do save e na do banco (quando existem). Com backup.
Por pedido do Marcos (29/09) inclui os 18 times da Série A; --sem-serie-a deixa eles de fora.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor.config import Config  # noqa: E402
from editor.gravacao import processos_abertos  # noqa: E402
from editor.sessao import Sessao  # noqa: E402


def planejar(s, sem_serie_a):
    alvo = {}
    for pes, sid in s.ligacoes.site_do_pes().items():
        j = s.ligacoes.site.get(sid)
        if not j or pes not in s.jogadores or j.get("age") is None:
            continue
        if sem_serie_a and s.em_time_intocavel(pes):
            continue
        if s.jogadores[pes].idade != j["age"]:
            alvo[pes] = j["age"]
    return alvo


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
    alvo = planejar(s, "--sem-serie-a" in args)
    serie_a = sum(1 for p in alvo if s.em_time_intocavel(p))
    print(f"idades a atualizar: {len(alvo)} (dos 18 times da Série A: {serie_a})", flush=True)
    if not gravar or not alvo:
        return
    antes = {p: list(s.jogadores[p].atributos) for p in alvo}
    for pid, idade in alvo.items():
        s.definir_campo(pid, "idade", idade)
    info = s.gravar()
    s2 = Sessao(cfg)
    s2.carregar()
    certos = sum(s2.jogadores[p].idade == v for p, v in alvo.items())
    intactos = all(s2.jogadores[p].atributos == antes[p] for p in alvo)
    print(f"GRAVADO. Backup: {os.path.basename(info['save'])} / {os.path.basename(info['banco'])}")
    print(f"conferência: idade certa em {certos} de {len(alvo)} · atributos intactos: {intactos}")


if __name__ == "__main__":
    main()
