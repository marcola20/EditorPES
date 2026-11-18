# -*- coding: utf-8 -*-
"""Elencos e transferências no save (data.dat). Formatos em CONTEXTO.md.

Elenco (284 bytes): time u32 + 40 ids u32 + 40 camisas u16 + 40 marcações (1 = colocado pelo editor).
Tática (628 bytes, mesma ordem dos elencos):
  +484..+523  ordem da escalação: índice da vaga em cada posição (11 titulares na ordem da formação, depois
              reservas). As n primeiras posições são SEMPRE uma permutação de 0..n-1 (conferido nos 736 times);
              depois vem n, n+1…39 (a maioria) ou 255.
  +524..+533  10 referências a vagas (capitão, batedores de pênalti/falta/escanteio): < n ou 255.
Regras: time com poucos jogadores (9) faz o jogo recusar o save; 12+ funciona. Máximo 40.
"""
import struct

from .formato import INICIO_ELENCOS, INICIO_TATICAS, TAM_ELENCO, TAM_TATICA

ORDEM, REFS = 484, 524
MINIMO, MAXIMO = 12, 40


class ErroElenco(Exception):
    pass


class Elenco:
    def __init__(self, data, tid, off, off_tatica):
        if struct.unpack_from("<I", data, off)[0] != tid or struct.unpack_from("<I", data, off_tatica)[0] != tid:
            raise ErroElenco(f"elenco/tática do time {tid} fora do lugar esperado")
        self.tid, self.off, self.off_tatica = tid, off, off_tatica
        ids = struct.unpack_from("<40I", data, off + 4)
        nums = struct.unpack_from("<40H", data, off + 164)
        flags = data[off + 244:off + 284]
        n = sum(1 for x in ids if x)
        if any(ids[n:]) or not all(ids[:n]):
            raise ErroElenco(f"time {tid}: lista de jogadores com buraco")
        self.vagas = [[ids[i], nums[i], flags[i]] for i in range(n)]
        ordem = list(data[off_tatica + ORDEM:off_tatica + ORDEM + 40])
        if sorted(ordem[:n]) != list(range(n)):
            raise ErroElenco(f"time {tid}: ordem da escalação inesperada")
        self.escalacao = ordem[:n]                      # posição -> vaga
        self.sequencia = ordem[n:] == list(range(n, 40))  # convenção depois do elenco
        self.refs = list(data[off_tatica + REFS:off_tatica + REFS + 10])

    @property
    def ids(self):
        return [v[0] for v in self.vagas]

    def _camisa_livre(self):
        usadas = {v[1] for v in self.vagas}
        return next(n for n in list(range(2, 100)) + [1] if n not in usadas)

    def definir_camisas(self, desejado):
        """desejado = {pid: camisa}. Quem está no elenco recebe a camisa pedida; quem não veio no pedido e ficou
        com um número repetido ganha um livre. Devolve [(pid, de, para)] do que mudou."""
        desejado = {p: n for p, n in desejado.items() if p in self.ids and 1 <= n <= 99}
        if len(set(desejado.values())) != len(desejado):
            raise ErroElenco(f"time {self.tid}: camisa repetida no pedido")
        antes = {v[0]: v[1] for v in self.vagas}
        for v in self.vagas:
            if v[0] in desejado:
                v[1] = desejado[v[0]]
        usados = set(desejado.values())
        for v in self.vagas:
            if v[0] in desejado:
                continue
            if v[1] in usados or not 1 <= v[1] <= 99:
                v[1] = next(n for n in list(range(2, 100)) + [1]
                            if n not in usados and n not in {x[1] for x in self.vagas if x[0] not in desejado})
            usados.add(v[1])
        return [(v[0], antes[v[0]], v[1]) for v in self.vagas if antes[v[0]] != v[1]]

    def substituir(self, sai, entra):
        """O que entra ocupa a vaga (e a camisa, e o lugar na escalação) de quem sai."""
        k = self.ids.index(sai)
        self.vagas[k][0] = entra
        self.vagas[k][2] = 1
        self.refs = [255 if r == k else r for r in self.refs]   # capitão/batedor era quem saiu: fica automático

    def adicionar(self, entra):
        if len(self.vagas) >= MAXIMO:
            raise ErroElenco(f"time {self.tid} já tem {MAXIMO} jogadores")
        self.vagas.append([entra, self._camisa_livre(), 1])
        self.escalacao.append(len(self.vagas) - 1)      # entra no fim da lista de reservas

    def remover(self, sai, posicao_de):
        """Tira o jogador. A última vaga passa para o lugar dele (só um índice muda). Se era titular, o primeiro
        reserva da mesma posição (ou o primeiro reserva) assume o lugar na formação."""
        k = self.ids.index(sai)
        ultima = len(self.vagas) - 1
        j = self.escalacao.index(k)
        esc = list(self.escalacao)
        if j < 11 and len(esc) > 11:
            reservas = esc[11:]
            pos_sai = posicao_de(sai)
            substituto = next((v for v in reservas if posicao_de(self.vagas[v][0]) == pos_sai), reservas[0])
            esc[j] = substituto                  # o reserva assume o lugar na formação…
            del esc[esc.index(substituto, 11)]   # …e sai da lista de reservas
        else:
            del esc[j]
        refs = [255 if r == k else r for r in self.refs]
        if k != ultima:
            self.vagas[k] = self.vagas[ultima]
            esc = [k if v == ultima else v for v in esc]
            refs = [k if r == ultima else r for r in refs]
        self.vagas.pop()
        self.escalacao, self.refs = esc, refs

    def validar(self):
        n = len(self.vagas)
        if n < MINIMO:
            raise ErroElenco(f"time {self.tid} ficaria com {n} jogadores (mínimo {MINIMO}; com 9 o jogo recusa o save)")
        if sorted(self.escalacao) != list(range(n)):
            raise ErroElenco(f"time {self.tid}: escalação inconsistente")
        if any(r != 255 and r >= n for r in self.refs):
            raise ErroElenco(f"time {self.tid}: capitão/batedor aponta para vaga inexistente")
        if len(set(self.ids)) != n:
            raise ErroElenco(f"time {self.tid}: jogador repetido")
        nums = [v[1] for v in self.vagas]
        if len(set(nums)) != n:
            raise ErroElenco(f"time {self.tid}: camisa repetida")

    def gravar(self, data):
        self.validar()
        n = len(self.vagas)
        ids = [v[0] for v in self.vagas] + [0] * (40 - n)
        nums = [v[1] for v in self.vagas] + [0] * (40 - n)
        flags = [v[2] for v in self.vagas] + [0] * (40 - n)
        struct.pack_into("<40I", data, self.off + 4, *ids)
        struct.pack_into("<40H", data, self.off + 164, *nums)
        data[self.off + 244:self.off + 284] = bytes(flags)
        resto = list(range(n, 40)) if self.sequencia else [255] * (40 - n)
        data[self.off_tatica + ORDEM:self.off_tatica + ORDEM + 40] = bytes(self.escalacao + resto)
        data[self.off_tatica + REFS:self.off_tatica + REFS + 10] = bytes(self.refs)


def abrir_elencos(data, offs):
    """tid -> Elenco (offs = tid -> offset do bloco de elenco, na ordem do save)."""
    out = {}
    for k, tid in enumerate(offs):
        out[tid] = Elenco(data, tid, offs[tid], INICIO_TATICAS + k * TAM_TATICA)
    return out


def aplicar_transferencias(data, offs, transferencias, times_do, selecoes, posicao_de):
    """transferencias = [(pid, tid_destino)]. Tira dos clubes (não das seleções), põe no destino.
    Destino None = só sai dos clubes (aposentadoria).
    Em cada time, quem entra ocupa a vaga de quem sai (mesma posição primeiro). Devolve {tid: (saem, entram)}."""
    elencos = abrir_elencos(data, offs)
    saem, entram = {}, {}
    for pid, destino in transferencias:
        if destino is not None and destino not in elencos:
            raise ErroElenco(f"time {destino} não tem elenco no save")
        for tid in times_do.get(pid, []):
            if tid != destino and tid not in selecoes:
                saem.setdefault(tid, []).append(pid)
        if destino is not None and pid not in elencos[destino].ids:
            entram.setdefault(destino, []).append(pid)
    mudou = {}
    for tid in set(saem) | set(entram):
        e = elencos[tid]
        s_, n_ = list(saem.get(tid, [])), list(entram.get(tid, []))
        mudou[tid] = (list(s_), list(n_))
        for novo in list(n_):     # pares: mesma posição primeiro, depois qualquer
            par = next((x for x in s_ if posicao_de(x) == posicao_de(novo)), None)
            if par is not None:
                e.substituir(par, novo)
                s_.remove(par)
                n_.remove(novo)
        for novo, velho in list(zip(n_, s_)):
            e.substituir(velho, novo)
        pares = min(len(n_), len(s_))
        n_, s_ = n_[pares:], s_[pares:]
        for velho in s_:
            e.remover(velho, posicao_de)
        for novo in n_:
            e.adicionar(novo)
        e.gravar(data)
    return mudou


def fim_taticas(offs):
    return INICIO_TATICAS + len(offs) * TAM_TATICA


def fim_elencos(offs):
    return INICIO_ELENCOS + len(offs) * TAM_ELENCO
