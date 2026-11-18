# -*- coding: utf-8 -*-
"""Transferências em lote no save (elencos + escalação/capitão/batedores).

    python ferramentas\\transferir.py plano.json [--gravar] [--esperar]

plano.json = [[id_pes, "Time destino"], ...]   ("Time destino" = nome como aparece no editor)
Sem --gravar só mostra o que faria (e ensaia numa cópia do save). --esperar grava quando o PES fechar.
"""
import dataclasses
import json
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor.config import Config  # noqa: E402
from editor.gravacao import processos_abertos  # noqa: E402
from editor.sessao import Sessao  # noqa: E402


def resolver_time(s, nome):
    achados = [t for t, n in s.times.items() if n == nome and t in s.elencos]
    if len(achados) != 1:
        raise SystemExit(f"time '{nome}': {len(achados)} encontrados")
    return achados[0]


def descrever(s, antes, info):
    linhas = []
    for tid, (saem, entram) in sorted(info.items(), key=lambda kv: s.times.get(kv[0], "")):
        n_antes = len(antes.get(tid, []))
        n_depois = n_antes - len(saem) + len(entram)
        partes = []
        if entram:
            partes.append("entram " + ", ".join(s.jogadores[p].nome for p in entram))
        if saem:
            partes.append("saem " + ", ".join(s.jogadores[p].nome for p in saem))
        linhas.append(f"  {s.times.get(tid, tid):24} {n_antes:2} -> {n_depois:2}: " + "; ".join(partes))
    return linhas


def ensaiar(cfg, plano):
    """Aplica numa cópia do save, relê e confere (escalação, capitão/batedores, tamanhos)."""
    tmp = tempfile.mkdtemp(prefix="transf_")
    try:
        os.makedirs(os.path.join(tmp, "pesdb"))
        shutil.copy2(cfg.save, os.path.join(tmp, "EDIT00000000"))
        for n in ("Player.bin", "Team.bin"):
            shutil.copy2(os.path.join(cfg.pasta_banco, n), os.path.join(tmp, "pesdb", n))
        c2 = dataclasses.replace(cfg, save=os.path.join(tmp, "EDIT00000000"),
                                 banco=os.path.join(tmp, "pesdb", "Player.bin"),
                                 backups=os.path.join(tmp, "bk"), processos_proibidos=())
        s = Sessao(c2)
        s.carregar()
        for pid, tid in plano:
            s.transferir(pid, tid)
        s.gravar()
        s2 = Sessao(c2)
        s2.carregar()
        for pid, tid in plano:
            assert pid in [p for p, _ in s2.elencos[tid]], f"{pid} não está no destino"
            clubes = [t for t in s2.times_do.get(pid, []) if t not in s2.selecoes]
            assert clubes == [tid], f"{s2.jogadores[pid].nome} ainda em {clubes}"
        from editor.elencos import abrir_elencos
        abrir_elencos(bytearray(s2.data), s2.offs_elencos)   # relê e confere a ordem de todos os times
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    args = sys.argv[1:]
    cfg = Config()
    s = Sessao(cfg)
    s.carregar()
    plano = []
    for pid, destino in json.load(open(args[0], encoding="utf-8")):
        plano.append((int(pid), resolver_time(s, destino)))
    antes = {t: list(v) for t, v in s.elencos.items()}
    for pid, tid in plano:
        s.transferir(pid, tid)
    s.montar_novos()   # calcula e valida (sem gravar)
    print("PLANO:")
    print("\n".join(descrever(s, antes, s.mudancas_elencos)))
    ensaiar(cfg, plano)
    print("\nensaio numa cópia do save: OK (relido e conferido)")
    if "--gravar" not in args:
        return
    if "--esperar" in args:
        while processos_abertos(cfg):
            time.sleep(10)
        time.sleep(15)
    s = Sessao(cfg)
    s.carregar()
    for pid, tid in plano:
        s.transferir(pid, tid)
    info = s.gravar()
    print(f"\nGRAVADO. Backup: {os.path.basename(info['save'])}")


if __name__ == "__main__":
    main()
