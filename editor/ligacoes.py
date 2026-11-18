# -*- coding: utf-8 -*-
"""Ligação jogador do site <-> ID do PES.

dados/ligacoes.json guarda, por id do site: {"pes": id ou null, "status": ..., "como": texto}
  status "confirmado" = conferido por você (nunca é sobrescrito automaticamente)
         "sugerido"   = regra automática (a mesma do site, BasePesService.PreencherFaltantesAsync)
         "sem"        = a regra não achou; ou você marcou que não tem no PES
dados/site_cache.json guarda a última lista baixada do site (id, nome, posição, idade, overall, time).
"""
import datetime
import json
import os
import unicodedata
from collections import defaultdict

# posição PES (0 = GK ... 12 = CF) -> PositionType do site
POS_SITE = [1, 2, 3, 4, 5, 6, 8, 10, 7, 9, 11, 13, 12]
APELIDOS_TIMES = {"inter": "internacional", "ec juventude": "juventude"}


def norm(texto):
    """Igual a NomesPes.Normalizar do site: sem acento, minúsculo, sem apóstrofo, pontuação vira espaço."""
    if not texto:
        return ""
    out = []
    for c in unicodedata.normalize("NFD", texto):
        if unicodedata.category(c) == "Mn" or c in "'’‘`´":
            continue
        out.append(c.lower() if c.isalnum() else " ")
    return " ".join("".join(out).split())


def _time_combina(time_pes, time_site):
    if not time_site:
        return False
    a, b = norm(time_pes), norm(time_site)
    return APELIDOS_TIMES.get(a, a) == APELIDOS_TIMES.get(b, b) or f" {b} " in f" {a} "


def _desempatar(cands, filtro):
    f = [c for c in cands if filtro(c)]
    return f if f else cands


class Regra:
    """A regra automática do site, sobre os jogadores do save/banco."""

    def __init__(self, sessao):
        self.s = sessao
        self.por_nome = defaultdict(list)
        for p in sessao.jogadores.values():
            self.por_nome[norm(p.nome)].append(p.id)

    def _pos(self, pid):
        pos = self.s.jogadores[pid].pos
        return POS_SITE[pos] if pos < len(POS_SITE) else 0

    def _times(self, pid):
        return [self.s.times.get(t, "") for t in self.s.times_do.get(pid, [])]

    def ligar(self, j):
        """(pid ou None, homônimos no PES, como decidiu)."""
        chave = norm(j["name"])
        apelido = " " not in chave
        cands = list(self.por_nome.get(chave, []))
        iniciais = list(cands)

        def mesmo_time(p):
            return any(_time_combina(t, j.get("teamName")) for t in self._times(p))

        def mesma_idade(p):
            return j.get("age") is not None and j["age"] - self.s.jogadores[p].idade in (0, 1)

        if not cands:
            return None, iniciais, "nenhum jogador do PES com esse nome"
        if len(cands) == 1:
            if apelido and self._pos(cands[0]) != j["positionId"]:
                return None, iniciais, "apelido com posição diferente"
            return cands[0], iniciais, "nome único"
        cands = _desempatar(cands, lambda p: self._pos(p) == j["positionId"])
        idade = [p for p in cands if mesma_idade(p)]
        if len(idade) == 1:
            return idade[0], iniciais, "homônimos: desempate por posição/idade"
        if apelido:
            cands = [p for p in cands if mesmo_time(p)]
        else:
            cands = _desempatar(cands, mesmo_time)
            cands = _desempatar(cands, lambda p: bool(self._times(p)))
        if len(cands) != 1:
            return None, iniciais, f"ambíguo ({len(iniciais)} com esse nome)"
        return cands[0], iniciais, "homônimos: desempate por time"


class Ligacoes:
    def __init__(self, caminho, caminho_cache):
        self.caminho, self.caminho_cache = caminho, caminho_cache
        self.dados = self._ler(caminho, {})
        self.cache = self._ler(caminho_cache, {"baixado_em": None, "jogadores": []})

    @staticmethod
    def _ler(caminho, padrao):
        try:
            with open(caminho, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return padrao

    @staticmethod
    def _gravar_json(caminho, obj):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        os.replace(tmp, caminho)

    def gravar(self):
        self._gravar_json(self.caminho, self.dados)

    # ------------------------------------------------------------ site

    @property
    def site(self):
        """id do site -> jogador do site (da última lista baixada)."""
        return {j["playerId"]: j for j in self.cache.get("jogadores", [])}

    def guardar_lista(self, lista):
        self.cache = {"baixado_em": datetime.datetime.now().isoformat(timespec="seconds"), "jogadores": lista}
        self._gravar_json(self.caminho_cache, self.cache)

    # ------------------------------------------------------------ ligações

    def pes_de(self, site_id):
        l = self.dados.get(str(site_id))
        return l.get("pes") if l else None

    def definir(self, site_id, pes, status="confirmado", como="conferido por você"):
        self.dados[str(site_id)] = {"pes": pes, "status": status, "como": como}

    def sugerir(self, sessao, conferidos=None):
        """Roda a regra do site para quem não está confirmado. `conferidos` = {site_id: pes} já conferidos
        (lista da Série A); entram como confirmados. Devolve quantos mudaram."""
        regra = Regra(sessao)
        mudou = 0
        for sid, pes in (conferidos or {}).items():
            atual = self.dados.get(str(sid))
            if not atual or atual.get("status") != "confirmado":
                self.definir(sid, pes, "confirmado", "lista conferida da Série A")
                mudou += 1
        for sid, j in self.site.items():
            atual = self.dados.get(str(sid))
            if atual and atual.get("status") == "confirmado":
                continue
            pid, _, como = regra.ligar(j)
            novo = {"pes": pid, "status": "sugerido" if pid else "sem", "como": como}
            if atual != novo:
                self.dados[str(sid)] = novo
                mudou += 1
        return mudou

    def homonimos(self, sessao, site_id):
        j = self.site.get(site_id)
        return Regra(sessao).ligar(j)[1] if j else []

    def colisoes(self):
        """pes -> [site_ids] quando o mesmo ID do PES está em mais de um jogador do site."""
        por_pes = defaultdict(list)
        for sid, l in self.dados.items():
            if l.get("pes") and int(sid) in self.site:
                por_pes[l["pes"]].append(int(sid))
        return {p: v for p, v in por_pes.items() if len(v) > 1}

    def site_do_pes(self):
        """pes -> id do site, só ligações confirmadas de jogadores que ainda existem no site (última lista baixada)."""
        existentes = self.site
        return {l["pes"]: int(sid) for sid, l in self.dados.items()
                if l.get("pes") and l.get("status") == "confirmado" and (not existentes or int(sid) in existentes)}
