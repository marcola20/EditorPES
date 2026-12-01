# -*- coding: utf-8 -*-
"""Escalação do site no jogo: formação, quem joga em cada lugar e a ordem do banco.

Onde fica no save (descoberto em 01/12/2026, conferido nos 18 times da Série A do site):
  - Tática (628 bytes): os 3 conjuntos de 33 bytes em +4, +37 e +70 são a formação EM USO (os outros 6, em
    +164… e +324…, são outras formações guardadas do time e o jogo não usa na partida).
    Conjunto = 11 papéis (posição do PES, 0 = GK … 12 = CF) + 11 pares (profundidade, lado). Profundidade 3 =
    goleiro, ~43 = centroavante; lado 52 = meio, maior = direita. Os lugares vêm agrupados por papel.
  - +484..: ordem da escalação (lugar k da formação -> vaga do elenco); depois dos 11 vem o banco, na ordem.
  - Capitão e batedores (+524) apontam para VAGAS, que não mudam aqui: continuam valendo.

Biblioteca de formações (dados/formacoes_jogo.json): formação do site -> os 99 bytes dos 3 conjuntos e em qual
lugar da formação fica cada lugar do site (slotCode). Ela é APRENDIDA do próprio save: time do site com os mesmos
11 titulares no jogo e no site ensina a formação que está usando. Formação nova no site = montar uma vez no jogo,
em um time que use essa escalação no site, e rodar de novo.

Regra para não estragar ajuste feito à mão no jogo: se o time já joga com os mesmos papéis da formação do site
(e as coordenadas dele não são as de OUTRA formação da biblioteca), ficam as coordenadas dele; só a ordem dos
jogadores muda.
"""
import datetime
import json
import os

from .elencos import abrir_elencos
from .formato import POSICOES

CONJUNTOS = (4, 37, 70)
TAM_CONJUNTO = 33
INICIO, FIM = 4, 103      # os 3 conjuntos da formação em uso, juntos


def conjuntos(data, e):
    return bytes(data[e.off_tatica + INICIO:e.off_tatica + FIM])


def papeis(conj):
    return list(conj[:11])


def nomes_papeis(conj):
    return " ".join(POSICOES[x] if x < len(POSICOES) else "?" for x in conj[:11])


class Biblioteca:
    def __init__(self, caminho):
        self.caminho = caminho
        try:
            with open(caminho, encoding="utf-8") as f:
                self.formacoes = json.load(f)
        except (OSError, ValueError):
            self.formacoes = {}

    def get(self, nome):
        f = self.formacoes.get(nome)
        return (bytes.fromhex(f["conjuntos"]), f["lugares"]) if f else None

    def guardar(self, nome, conj, lugares, origem):
        self.formacoes[nome] = {"conjuntos": conj.hex(), "papeis": nomes_papeis(conj), "lugares": lugares,
                                "origem": origem, "aprendida_em": datetime.date.today().isoformat()}

    def de_outra(self, nome, conj):
        """True se `conj` é exatamente o de outra formação da biblioteca."""
        return any(k != nome and f["conjuntos"] == conj.hex() for k, f in self.formacoes.items())

    def gravar(self):
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.formacoes, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.caminho)


def ativas(escalacoes):
    """SÓ a escalação ATIVA de cada time (/api/admin/lineups traz todas as salvas). Time com mais de uma ativa
    (não deveria acontecer) não entra; quem chama avisa (ver avisos_ativas)."""
    por_time = {}
    for x in escalacoes:
        if x.get("isActive"):
            por_time.setdefault(x["teamName"], []).append(x)
    return [v[0] for v in por_time.values() if len(v) == 1]


def avisos_ativas(escalacoes):
    ativos, todos = {}, set()
    for x in escalacoes:
        todos.add(x["teamName"])
        if x.get("isActive"):
            ativos[x["teamName"]] = ativos.get(x["teamName"], 0) + 1
    return ([f"{t}: nenhuma escalação ATIVA no site — fica a do jogo." for t in sorted(todos - set(ativos))] +
            [f"{t}: {n} escalações marcadas como ativas no site — não mexi (deixe só uma ativa)."
             for t, n in sorted(ativos.items()) if n > 1])


def _pid(slot, pes_de):
    j = slot.get("player") or {}
    return pes_de(j["playerId"]) if j.get("playerId") is not None else None


def lado(conj, k):
    """(lado, profundidade) do lugar k: lado maior = mais à direita."""
    return conj[11 + 2 * k + 1], conj[11 + 2 * k]


def por_lado(conj, lugares, ordem_site):
    """Lugares do site com o MESMO papel no jogo (os dois zagueiros, os dois meias…) vão da esquerda para a
    direita na ordem do site (LCB antes de RCB, "Esquerdo" antes de "Direito"), não na ordem em que o time do
    jogo, por acaso, estava montado."""
    out = dict(lugares)
    grupos = {}
    for slot in ordem_site:
        grupos.setdefault(conj[lugares[slot]], []).append(slot)
    for slots in grupos.values():
        if len(slots) > 1:
            ks = sorted((lugares[s] for s in slots), key=lambda k: lado(conj, k))
            out.update(zip(slots, ks))
    return out


def lado_do_site(slot):
    """-1 esquerda, 1 direita, 0 sem lado, pelo nome do lugar no site ("Zagueiro (E)", "Ponta Direita (PD)")."""
    nome = (slot.get("displayName") or "").lower()
    if "(e)" in nome or "esquerd" in nome:
        return -1
    if "(d)" in nome or "direit" in nome:
        return 1
    return 0


def lado_no_jogo(conj, k):
    x = lado(conj, k)[0]
    return -1 if x < 45 else 1 if x > 59 else 0


def espelhar(conj, lugares, lados_site):
    """Quando dois lugares do site estão do lado contrário ao que o nome diz (a ponta esquerda do site na ponta
    direita do jogo e vice-versa), troca os dois."""
    out = dict(lugares)
    trocou = True
    while trocou:
        trocou = False
        errados = [s for s in out if lados_site.get(s) and lado_no_jogo(conj, out[s]) == -lados_site[s]]
        for a in errados:
            par = next((b for b in errados if b != a and lados_site[b] == -lados_site[a]
                        and abs(lado(conj, out[b])[1] - lado(conj, out[a])[1]) <= 6), None)
            if par:
                out[a], out[par] = out[par], out[a]
                trocou = True
                break
    return out


def aprender(data, offs, escalacoes, tid_do_time, pes_de, biblioteca, refazer=False):
    """Guarda na biblioteca a formação dos times que já estão no jogo igual ao site (mesmos 11 titulares).
    Devolve [(formação, time)] do que aprendeu."""
    elencos = abrir_elencos(data, offs)
    novas = []
    for x in ativas(escalacoes):
        nome = x["formation"]
        if nome in biblioteca.formacoes and not refazer:
            continue
        tid = tid_do_time(x["teamName"])
        if tid not in elencos:
            continue
        e = elencos[tid]
        lugar_do_pid = {e.vagas[v][0]: k for k, v in enumerate(e.escalacao[:11])}
        lugares = {}
        for s in x["starters"]:
            k = lugar_do_pid.get(_pid(s, pes_de))
            if k is None:
                break
            lugares[s["slotCode"]] = k
        if len(lugares) != 11 or len(set(lugares.values())) != 11:
            continue
        conj = conjuntos(data, e)
        if any(conj[o - INICIO:o - INICIO + TAM_CONJUNTO] != conj[:TAM_CONJUNTO] for o in CONJUNTOS):
            continue   # os 3 conjuntos diferentes: não sei qual vale, não aprendo deste time
        ordem_site = [s["slotCode"] for s in sorted(x["starters"], key=lambda s: s.get("order", 0))]
        lados_site = {s["slotCode"]: lado_do_site(s) for s in x["starters"]}
        lugares = espelhar(conj, por_lado(conj, lugares, ordem_site), lados_site)
        biblioteca.guardar(nome, conj, lugares, x["teamName"])
        novas.append((nome, x["teamName"]))
    return novas


def planejar(data, offs, escalacoes, tid_do_time, pes_de, biblioteca, nome_do_pid=str):
    """O que muda em cada time para ficar igual ao site. Não grava nada.
    Devolve (mudancas, avisos, iguais); mudanca = {tid, time, formacao, conjuntos, escalacao, troca_formacao,
    entram, saem}."""
    elencos = abrir_elencos(data, offs)
    mudancas, avisos, iguais = [], avisos_ativas(escalacoes), []
    for x in ativas(escalacoes):
        time, nome = x["teamName"], x["formation"]
        tid = tid_do_time(time)
        if tid is None or tid not in elencos:
            avisos.append(f"{time}: não achei o time no jogo.")
            continue
        e = elencos[tid]
        modelo = biblioteca.get(nome)
        if modelo is None:
            avisos.append(f"{time}: a formação '{nome}' ainda não está na biblioteca. Monte uma vez no jogo, "
                          f"igual ao site, em um time que use essa escalação, e rode de novo — o editor aprende.")
            continue
        conj_modelo, lugares = modelo
        vaga_do_pid = {v[0]: k for k, v in enumerate(e.vagas)}

        titulares, faltam = [None] * 11, []
        for s in x["starters"]:
            pid = _pid(s, pes_de)
            k = lugares.get(s["slotCode"])
            if k is None:
                faltam.append(f"lugar {s['slotCode']} não existe na formação aprendida")
            elif pid is None:
                nome_j = (s.get("player") or {}).get("name") or "vazio"
                faltam.append(f"{s['slotCode']} ({nome_j}) sem ID do PES")
            elif pid not in vaga_do_pid:
                faltam.append(f"{nome_do_pid(pid)} não está no elenco do jogo")
            else:
                titulares[k] = vaga_do_pid[pid]
        if faltam or None in titulares or len(set(titulares)) != 11:
            avisos.append(f"{time}: não mexi — " + ("; ".join(faltam) or "titulares incompletos no site") + ".")
            continue

        banco = []
        for s in x.get("bench") or []:
            pid = _pid(s, pes_de)
            v = vaga_do_pid.get(pid)
            if v is not None and v not in titulares and v not in banco:
                banco.append(v)
        resto = [v for v in e.escalacao if v not in titulares and v not in banco]
        nova_escalacao = titulares + banco + resto

        atual = conjuntos(data, e)
        mantem = papeis(atual) == papeis(conj_modelo) and not biblioteca.de_outra(nome, atual)
        novo_conj = atual if mantem else conj_modelo
        if nova_escalacao == e.escalacao and novo_conj == atual:
            iguais.append(time)
            continue
        antes = {e.vagas[v][0] for v in e.escalacao[:11]}
        depois = {e.vagas[v][0] for v in titulares}
        mudancas.append({"tid": tid, "time": time, "formacao": nome, "conjuntos": novo_conj,
                         "escalacao": nova_escalacao, "troca_formacao": novo_conj != atual,
                         "papeis_antes": nomes_papeis(atual), "papeis_depois": nomes_papeis(novo_conj),
                         "entram": [nome_do_pid(p) for p in depois - antes],
                         "saem": [nome_do_pid(p) for p in antes - depois]})
    return mudancas, avisos, iguais


def aplicar(data, offs, mudancas):
    """Escreve no `data` (bytearray) a formação e a ordem de cada mudança."""
    elencos = abrir_elencos(data, offs)
    for m in mudancas:
        e = elencos[m["tid"]]
        e.escalacao = list(m["escalacao"])
        e.gravar(data)
        data[e.off_tatica + INICIO:e.off_tatica + FIM] = m["conjuntos"]
