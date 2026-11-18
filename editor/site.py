# -*- coding: utf-8 -*-
"""Overall-alvo vindo do site Fc25_Draft.

Duas fontes, a mais nova vence:
  - ao vivo: lista baixada do site (dados/site_cache.json) + ligações confirmadas (dados/ligacoes.json);
  - reserva: instantâneo da Série A em referencia/site_rosters.tsv.
O overall do site é só o ALVO: não serve para ajustar a fórmula (quem ajusta é o overall visto no jogo).
"""
import json
import os
from dataclasses import dataclass


@dataclass
class AlvoSite:
    pid: int          # id do PES (já corrigido)
    nome: str         # nome no site
    overall: int
    posicao: str      # posição no site (texto)
    time: str         # nome do time no site
    tid: int | None   # id do time no PES
    site_id: int | None = None


def _mapa(caminho_times):
    mapa = {"times": {}, "correcoes_id": {}}
    if os.path.exists(caminho_times):
        with open(caminho_times, encoding="utf-8") as f:
            mapa.update(json.load(f))
    mapa["correcoes_id"] = {int(k): int(v) for k, v in mapa["correcoes_id"].items()}
    return mapa


def _linhas_tsv(caminho_tsv, mapa):
    """(site_id, nome, overall, posição, pes corrigido, time) de cada linha válida."""
    if not os.path.exists(caminho_tsv):
        return
    with open(caminho_tsv, encoding="utf-8") as f:
        for linha in f:
            c = linha.rstrip("\n").split("\t")
            if len(c) != 6 or not c[0].isdigit() or not c[2].isdigit() or not c[4].isdigit():
                continue
            yield int(c[0]), c[1], int(c[2]), c[3], mapa["correcoes_id"].get(int(c[4]), int(c[4])), c[5]


def carregar_site(caminho_tsv, caminho_times):
    """pid -> AlvoSite do instantâneo TSV."""
    mapa = _mapa(caminho_times)
    return {pes: AlvoSite(pes, nome, ov, pos, time, mapa["times"].get(time), sid)
            for sid, nome, ov, pos, pes, time in _linhas_tsv(caminho_tsv, mapa)}


def conferidos_tsv(caminho_tsv, caminho_times):
    """id do site -> id do PES, conferidos à mão no TSV."""
    mapa = _mapa(caminho_times)
    return {sid: pes for sid, _, _, _, pes, _ in _linhas_tsv(caminho_tsv, mapa)}


def alvos(caminho_tsv, caminho_times, ligacoes):
    """TSV como base; por cima, o overall ao vivo de quem tem ligação confirmada."""
    mapa = _mapa(caminho_times)
    out = carregar_site(caminho_tsv, caminho_times)
    site = ligacoes.site
    for pes, sid in ligacoes.site_do_pes().items():
        j = site.get(sid)
        if j is None:
            continue
        time = j.get("teamName") or ""
        out[pes] = AlvoSite(pes, j["name"], j["overall"], j.get("positionName") or "", time,
                            mapa["times"].get(time), sid)
    return out
