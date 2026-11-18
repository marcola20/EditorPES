# -*- coding: utf-8 -*-
"""Remove do SITE os jogadores sem time com overall <= 80. Quem roda é o Marcos (apagar é permanente).

    python ferramentas\\remover_do_site.py              (só monta a lista: dados\\remover_do_site.csv)
    python ferramentas\\remover_do_site.py --apagar     (pede para digitar a confirmação e apaga)

Usa DELETE /api/admin/players/{id} com o token de dados/site.json. O próprio site recusa apagar quem está ligado
a draft, escalação, mercado, histórico ou proposta de troca — esses aparecem como "bloqueado" no relatório.
Antes de apagar, confere de novo no site que o jogador continua sem time e com overall <= 80.
Relatório em dados/remocoes_site.log. Não mexe no jogo.
"""
import csv
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor.config import PASTA, Config  # noqa: E402
from editor.site_api import ErroSite, Site  # noqa: E402

LIMITE = 80
CSV = os.path.join(PASTA, "dados", "remover_do_site.csv")
LOG = os.path.join(PASTA, "dados", "remocoes_site.log")


def candidatos(site):
    return sorted([j for j in site.jogadores() if not j.get("teamName") and j["overall"] <= LIMITE],
                  key=lambda j: (-j["overall"], j["name"]))


def main():
    cfg = Config()
    site = Site.de_config(cfg)
    lista = candidatos(site)
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["ID site", "Nome", "Overall", "Posição", "Idade"])
        for j in lista:
            w.writerow([j["playerId"], j["name"], j["overall"], j.get("positionName"), j.get("age")])
    print(f"{len(lista)} jogadores sem time com overall <= {LIMITE} -> {CSV}")
    if "--apagar" not in sys.argv:
        print("Nada foi apagado. Para apagar: python ferramentas\\remover_do_site.py --apagar")
        return
    frase = f"APAGAR {len(lista)}"
    if input(f'Isso apaga {len(lista)} jogadores do site PARA SEMPRE. Digite "{frase}" para confirmar: ').strip() != frase:
        print("Cancelado. Nada foi apagado.")
        return
    apagados, bloqueados, erros = [], [], []
    for k, j in enumerate(lista, 1):
        pid = j["playerId"]
        try:
            atual = site.detalhe(pid)
            if atual is None:
                continue
            if atual.get("teamName") or atual["overall"] > LIMITE:
                bloqueados.append(f"{j['name']} (#{pid}): mudou no site (time/overall) — mantido")
                continue
            site._pedir("DELETE", f"/api/admin/players/{pid}")
            apagados.append(f"{j['name']} (#{pid}, {j['overall']})")
        except ErroSite as e:
            (bloqueados if "HTTP 400" in str(e) else erros).append(f"{j['name']} (#{pid}): {e}")
        if k % 25 == 0:
            print(f"  {k}/{len(lista)}", flush=True)
    rel = [f"Remoção do site — {datetime.datetime.now():%Y-%m-%d %H:%M}",
           f"apagados {len(apagados)} · bloqueados/mantidos {len(bloqueados)} · erros {len(erros)}", "",
           "== APAGADOS =="] + apagados + ["", "== BLOQUEADOS / MANTIDOS =="] + bloqueados + ["", "== ERROS =="] + erros
    with open(LOG, "w", encoding="utf-8") as f:
        f.write("\n".join(rel) + "\n")
    print("\n".join(rel[:2]), f"\nrelatório: {LOG}")


if __name__ == "__main__":
    main()
