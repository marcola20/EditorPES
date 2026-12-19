# -*- coding: utf-8 -*-
"""Estado do editor: dados carregados, alterações pendentes e observações de overall."""
import datetime
import json
import os
import re
import struct
import unicodedata

from . import gravacao
from . import escalacoes as esc
from . import liga_base as lb
from .formato import (atributos_originais, descomprimir_pesdb, escrever_atributos, indice_banco, indice_save,
                      ler_elencos, ler_times, montar_jogadores)
from .overall import Formula, ajustar, calibrado, diferenca_jogo, historico
from .elencos import MAXIMO, ErroElenco, abrir_elencos, aplicar_transferencias, fim_elencos, fim_taticas
from .formato import INICIO_ELENCOS, INICIO_TATICAS, ATRIBUTOS, MAX_ATRIB, MIN_ATRIB, escrever_campo
from .ligacoes import Ligacoes
from .site import alvos, conferidos_tsv


def normalizar(texto):
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))



def _time_no_jogo(j):
    """Time onde o jogador do site joga agora: o clube dele ou, no sobe e desce das academias, onde foi cedido
    (o time da base para quem desceu, o clube do sócio para quem subiu)."""
    return j.get("cedidoPara") or j.get("teamName")

class Sessao:
    def __init__(self, cfg):
        self.cfg = cfg
        self.formula = Formula(cfg.formula)
        self.observacoes = self._ler_observacoes()
        self.a_conferir = self._ler_json(cfg.a_conferir)   # pid -> {nome, quando, motivo}
        self._originais = None
        self.pendentes = {}   # pid -> 25 valores novos (só quem difere do gravado)
        self.campos_pendentes = {}   # pid -> {campo: valor} (idade etc.); zera a cada carregar()
        # Evoluções do site (venda rápida) já somadas nos pendentes: id -> {pid, site_id, nome, motivo, de, para}
        self.evolucoes = {}
        # Já gravadas no save, esperando o site confirmar: {"gravadas": {id: pid}, "enviar": {pid: site_id}}
        self.evo_local = self._ler_json(cfg.evolucoes)
        # Quantos anos somar à idade do jogo para um jogador novo entrar no site com a idade da liga
        # (o jogo está em 2008); vem do site ao abrir. None = ainda não sei.
        self.idade_da_liga = None

    # ------------------------------------------------------------ carga

    def carregar(self):
        cfg = self.cfg
        self.save_raw, self.data, self.banco_raw, self.banco = gravacao.ler_tudo(cfg)
        self.idx_save, self.idx_banco = indice_save(self.data), indice_banco(self.banco)
        self.jogadores = montar_jogadores(self.data, self.banco, self.idx_save, self.idx_banco)
        self.campos_pendentes = {}   # pid -> {campo: valor} (idade etc.)
        with open(cfg.team_bin, "rb") as f:
            self.times = ler_times(descomprimir_pesdb(f.read()))
        self.elencos, self.offs_elencos = ler_elencos(self.data)
        self.transferencias = []   # [(pid, tid destino)] pendentes
        self.camisas = {}          # tid -> {pid: camisa} pedidas pelo site (aba Camisas), pendentes
        self.base_plano = None     # sorteio da liga de base pendente (escalação/formação ao gravar)
        self.base_rodada = None    # rodízio da base pendente: (rodada, plano da rodada); o sorteio não muda
        self.escalacoes_site = None  # escalações do site pendentes: ({lineups, ligacoes}), refeitas ao montar
        self._pids_escalacoes = set()
        self._pids_base = set()    # quem tem transferência pendente por causa dele
        self._modelos_base = None
        self.selecoes = set(range(1, 100)) | set(range(1000, 1100)) | {1550, 1551}
        if os.path.exists(cfg.selecoes):
            with open(cfg.selecoes, encoding="utf-8") as f:
                self.selecoes |= set(json.load(f))
        self.times_do = {}
        for tid, lista in self.elencos.items():
            for pid, _ in lista:
                self.times_do.setdefault(pid, []).append(tid)
        self._busca = {pid: normalizar(j.nome) for pid, j in self.jogadores.items()}
        self.ligacoes = Ligacoes(cfg.ligacoes, cfg.site_cache)
        if not self.ligacoes.dados:  # primeira vez: a lista conferida da Série A entra como confirmada
            self.ligacoes.sugerir(self, conferidos_tsv(cfg.site_rosters, cfg.site_times))
            self.ligacoes.gravar()
        self.atualizar_alvos()
        self.pendentes = {}
        self.evolucoes = {}

    def _carregar_originais(self):
        if self._originais is None:
            data0 = pl0 = b""
            if os.path.exists(self.cfg.save_original):
                with open(self.cfg.save_original, "rb") as f:
                    data0 = f.read()
            if os.path.exists(self.cfg.banco_original):
                with open(self.cfg.banco_original, "rb") as f:
                    pl0 = descomprimir_pesdb(f.read())
            self._originais = (data0, indice_save(data0) if data0 else {}, pl0, indice_banco(pl0) if pl0 else {})
        return self._originais

    # ------------------------------------------------------------ consultas

    def clube(self, pid):
        """Nome do clube (ou da seleção, se só estiver nela)."""
        tids = self.times_do.get(pid, [])
        clubes = [t for t in tids if t not in self.selecoes] or tids
        return self.times.get(clubes[0], f"Time {clubes[0]}") if clubes else ""

    def times_ordenados(self):
        """(tid, nome) dos times que têm elenco no save, clubes primeiro."""
        return sorted(((t, self.times.get(t, f"Time {t}")) for t in self.elencos),
                      key=lambda x: (x[0] in self.selecoes, normalizar(x[1])))

    def buscar(self, texto, limite=300):
        """Por ID exato (só dígitos) ou por pedaços do nome, sem acento/maiúscula. Devolve (lista, total)."""
        texto = texto.strip()
        if not texto:
            return [], 0
        if texto.isdigit():
            j = self.jogadores.get(int(texto))
            achados = [j] if j else []
            achados += [self.jogadores[p] for p, n in self._busca.items() if texto in n and p != int(texto)]
        else:
            partes = normalizar(texto).split()
            achados = [self.jogadores[p] for p, n in self._busca.items() if all(x in n for x in partes)]
            # nome exatamente igual ao buscado primeiro (mesmo sem clube), depois quem está em algum time
            alvo = " ".join(partes)
            achados.sort(key=lambda j: (self._busca[j.id] != alvo, j.id not in self.times_do, self._busca[j.id]))
            if not achados and len(partes) > 1:
                # Nome do site mais completo que o do PES ("André Balada" x "André"): quem tem alguma das
                # palavras inteira no nome, mais palavras em comum primeiro.
                self.busca_parcial = True
                pontos = {p: len(set(partes) & set(n.split())) for p, n in self._busca.items()}
                achados = [self.jogadores[p] for p, k in pontos.items() if k]
                digitadas = set(partes)
                achados.sort(key=lambda j: (-pontos[j.id], not set(self._busca[j.id].split()) <= digitadas,
                                            j.id not in self.times_do, self._busca[j.id]))
                return achados[:limite], len(achados)
        self.busca_parcial = False
        return achados[:limite], len(achados)

    def elenco(self, tid):
        """[(Jogador, camisa)] na ordem do save."""
        return [(self.jogadores[p], n) for p, n in self.elencos.get(tid, []) if p in self.jogadores]

    def valores(self, pid):
        return self.pendentes.get(pid, self.jogadores[pid].atributos)

    def overall(self, pid, pos=None):
        j = self.jogadores[pid]
        return self.formula.conta(self.valores(pid), j.pos if pos is None else pos, j.pe)

    def overall_calibrado(self, pid):
        j = self.jogadores[pid]
        return calibrado(self.formula, self.observacoes.get(str(pid)), self.valores(pid), j.pos, j.pe)

    def atualizar_alvos(self):
        self.site = alvos(self.cfg.site_rosters, self.cfg.site_times, self.ligacoes)

    def baixar_site(self):
        """Baixa a lista do site, roda a regra automática para quem não está confirmado e refaz os alvos."""
        from .site_api import Site
        self.ligacoes.guardar_lista(Site(self.cfg.site_url).jogadores())
        mudou = self.ligacoes.sugerir(self, conferidos_tsv(self.cfg.site_rosters, self.cfg.site_times))
        self.ligacoes.gravar()
        self.atualizar_alvos()
        return mudou

    def times_intocaveis(self):
        """Times que ajuste em massa NUNCA mexe: os 18 da Série A do site (site_times.json), que o Marcos já
        deixou 100% certos no jogo. Só esses (os da Série B do jogo podem ser ajustados) — regra de 29/09."""
        if getattr(self, "_intocaveis", None) is None:
            try:
                with open(self.cfg.site_times, encoding="utf-8") as f:
                    self._intocaveis = set(json.load(f).get("times", {}).values())
            except (OSError, ValueError):
                self._intocaveis = set()
        return self._intocaveis

    def em_time_intocavel(self, pid):
        return any(t in self.times_intocaveis() for t in self.times_do.get(pid, []))

    def protegido(self, pid):
        """Times da Série A (site_times.json) já foram conferidos no jogo à mão: sem overall visto registrado,
        não se mexe neles pela estimativa da fórmula (em 28/09 isso estragou 41 que estavam certos)."""
        if str(pid) in self.observacoes:
            return False
        serie_a = getattr(self, "_serie_a", None)
        if serie_a is None:
            try:
                with open(self.cfg.site_times, encoding="utf-8") as f:
                    serie_a = self._serie_a = set(json.load(f).get("times", {}).values())
            except (OSError, ValueError):
                serie_a = self._serie_a = set()
        return any(t in serie_a for t in self.times_do.get(pid, []))

    POSICOES_SITE = {1: "Goleiro", 2: "Zagueiro", 3: "Lateral Esquerdo", 4: "Lateral Direito", 5: "Volante",
                     6: "Meia de Ligação", 7: "Meia Atacante", 8: "Meia Esquerda", 9: "Ponta Esquerda",
                     10: "Meia Direita", 11: "Ponta Direita", 12: "Centroavante", 13: "Segundo Atacante"}

    def no_site(self, pid):
        """id do jogador no site (ligação confirmada) ou None."""
        return self.ligacoes.site_do_pes().get(pid)

    def esperado(self, pid):
        """Overall que o jogo deve mostrar: observação quando existe, senão a fórmula."""
        cal = self.overall_calibrado(pid)
        return cal if cal is not None else self.overall(pid)

    def visto_errado(self, pid):
        """Precisa conferir no jogo: nunca foi visto, OU da última vez estava diferente do site, OU os atributos
        mudaram depois da última vez que foi visto (o valor visto não vale mais)."""
        o, alvo = self.observacoes.get(str(pid)), self.alvo_site(pid)
        if not o:
            return True
        j = self.jogadores.get(pid)
        return (alvo is not None and o["visto"] != alvo) or (j is not None and o["atributos"] != j.atributos)

    def lista_site(self, pos=None, ovr_min=None, ovr_max=None, idade_max=None, so_sem_time=False,
                   so_vistos_errados=False):
        """Jogadores do jogo ligados ao site (filtros pelo overall do site), maior overall do site primeiro."""
        site = self.ligacoes.site
        out = []
        for pes, sid in self.ligacoes.site_do_pes().items():
            j = site.get(sid)
            if j is None or pes not in self.jogadores:
                continue
            p = self.jogadores[pes]
            if so_sem_time and j.get("teamName"):
                continue
            if so_vistos_errados and not self.visto_errado(pes):
                continue
            if pos is not None and p.pos != pos:
                continue
            if (ovr_min is not None and j["overall"] < ovr_min) or (ovr_max is not None and j["overall"] > ovr_max):
                continue
            if idade_max is not None and p.idade > idade_max:
                continue
            out.append((j["overall"], p))
        return [p for _, p in sorted(out, key=lambda x: (-x[0], x[1].nome))]

    def lista_fora_do_site(self, pos=None, ovr_min=None, ovr_max=None, idade_max=None, com_clube=True):
        """Jogadores do jogo que NÃO estão no site (sem fichas de enchimento), maior overall esperado primeiro."""
        from .formato import ficha_real
        no_site = self.ligacoes.site_do_pes()
        out = []
        for p in self.jogadores.values():
            if p.id in no_site or not ficha_real(p.atributos):
                continue
            if com_clube and not self.clube(p.id):
                continue
            if pos is not None and p.pos != pos:
                continue
            if idade_max is not None and p.idade > idade_max:
                continue
            ov = self.esperado(p.id)
            if (ovr_min is not None and ov < ovr_min - 0.5) or (ovr_max is not None and ov >= ovr_max + 0.5):
                continue
            out.append((ov, p))
        return [p for _, p in sorted(out, key=lambda x: (-x[0], x[1].nome))]

    def colocar_no_site(self, pid, nome, idade, overall, posicao_site):
        """Cria o jogador no site e confirma a ligação no editor. Tenta ligar também no site (quando a parte do PES
        já estiver publicada). Devolve (id no site, ligação enviada ao site?)."""
        from .site_api import ErroSite, Site
        if self.no_site(pid):
            raise ValueError("Esse jogador já está no site.")
        site = Site.de_config(self.cfg)
        sid = site.criar_jogador(nome, idade, overall, posicao_site)
        # A mesma idade vai para o jogo (fica pendente; o site manda na idade)
        if idade != self.jogadores[pid].idade and self.IDADE_MIN <= idade <= self.IDADE_MAX:
            self.definir_campo(pid, "idade", idade)
        self.ligacoes.definir(sid, pid, "confirmado", "adicionado ao site pelo editor")
        self.ligacoes.cache.setdefault("jogadores", []).append({
            "playerId": sid, "name": nome, "positionId": posicao_site,
            "positionName": self.POSICOES_SITE.get(posicao_site, ""), "overall": overall, "age": idade,
            "status": "Disponível", "teamName": None})
        self.ligacoes._gravar_json(self.ligacoes.caminho_cache, self.ligacoes.cache)
        self.ligacoes.gravar()
        try:
            site.definir_ligacoes([{"playerId": sid, "pesId": pid}])
            enviada = True
        except ErroSite:
            enviada = False   # parte do PES ainda não publicada: vai no "Enviar ligações confirmadas ao site"
        # Ao ligar, o site copia os atributos da base embutida nele (uma foto antiga do jogo). Manda já os do save,
        # para o site ficar com o mesmo overall do jogo; se falhar, fica na fila e vai no próximo "Gravar".
        if enviada:
            self.evo_local.setdefault("enviar", {})[str(pid)] = sid
            self._gravar_json(self.cfg.evolucoes, self.evo_local)
            try:
                self.sincronizar_site()
            except ErroSite:
                pass
        self.atualizar_alvos()
        return sid, enviada

    def alvo_site(self, pid):
        a = self.site.get(pid)
        return a.overall if a else None

    def site_fora_do_elenco(self, tid):
        """Jogadores que o site põe neste time mas que não estão no elenco do jogo."""
        no_jogo = {p for p, _ in self.elencos.get(tid, [])}
        return [a for a in self.site.values() if a.tid == tid and a.pid not in no_jogo]

    def erro_formula(self, pids=None):
        """[(pid, visto, fórmula)] das observações (na posição em que foram feitas)."""
        out = []
        for chave, obs in self.observacoes.items():
            pid = int(chave)
            if pids is not None and pid not in pids:
                continue
            pe = self.jogadores[pid].pe if pid in self.jogadores else None
            out.append((pid, obs["visto"], self.formula.conta(obs["atributos"], obs["pos"], pe)))
        return out

    def original(self, pid):
        data0, is0, pl0, ib0 = self._carregar_originais()
        return atributos_originais(data0, is0, pl0, ib0, pid)

    # ------------------------------------------------------------ edição

    def definir(self, pid, valores):
        valores = list(valores)
        if valores == self.jogadores[pid].atributos:
            self.pendentes.pop(pid, None)
        else:
            self.pendentes[pid] = valores

    def descartar(self, pid):
        self.pendentes.pop(pid, None)

    def registrar_observacao(self, pid, visto):
        """Guarda o overall visto no jogo junto com os atributos gravados (os que o jogo usou). Mantém o
        histórico (as últimas 10): várias observações apertam a fração escondida do overall."""
        j = self.jogadores[pid]
        nova = {"visto": int(visto), "pos": j.pos, "atributos": list(j.atributos),
                "data": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")}
        hist = [h for h in historico(self.observacoes.get(str(pid)))
                if not (h["atributos"] == nova["atributos"] and h["pos"] == nova["pos"])]  # mesma ficha: vale a última
        self.observacoes[str(pid)] = {"nome": j.nome, **nova, "historico": (hist + [nova])[-10:]}
        self._gravar_observacoes()
        alvo = self.alvo_site(pid)
        if str(pid) in self.a_conferir and (alvo is None or alvo == int(visto)):
            self.marcar_conferido(pid)   # visto no jogo e igual ao site: sai da lista

    # ------------------------------------------------------------ lista "a conferir"

    def marcar_a_conferir(self, pids, motivo):
        agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        for pid in pids:
            nome = self.jogadores[pid].nome if pid in self.jogadores else str(pid)
            self.a_conferir[str(pid)] = {"nome": nome, "quando": agora, "motivo": motivo}
        self._gravar_json(self.cfg.a_conferir, self.a_conferir)

    def marcar_conferido(self, pid):
        if self.a_conferir.pop(str(pid), None) is not None:
            self._gravar_json(self.cfg.a_conferir, self.a_conferir)

    def lista_a_conferir(self):
        """[pid] na ordem: maior overall do site primeiro."""
        pids = [int(k) for k in self.a_conferir if int(k) in self.jogadores]
        return sorted(pids, key=lambda p: (-(self.alvo_site(p) or 0), self.jogadores[p].nome))

    def diferenca_jogo(self, pid):
        """(diferenca, margem, escala): jogo ≈ escala·fórmula + diferenca para este jogador, ou None."""
        j = self.jogadores[pid]
        return diferenca_jogo(self.formula, self.observacoes.get(str(pid)), j.pos, j.pe)

    def ajustar(self, pid, visto, alvo, permitir_abaixo_original=False, registrar=True, pela_formula=False):
        """Deixa pendentes os atributos que levam de `visto` a `alvo`. `registrar` = `visto` foi mesmo visto no
        jogo (vira observação); False quando é só a estimativa da fórmula.
        `pela_formula`: o alvo é o overall da FÓRMULA (o que o site usa), sem olhar o que já foi visto no jogo."""
        j = self.jogadores[pid]
        if pela_formula:
            r = ajustar(self.formula, j.atributos, self.original(pid), j.pos, j.estilo, visto, alvo,
                        permitir_abaixo_original, diferenca=0.0, escala=1.0, pe=j.pe)
            self.definir(pid, r.novo)
            return r
        if registrar:
            self.registrar_observacao(pid, visto)
        colchete = self._colchete(pid, alvo)
        if colchete:
            return self._ajustar_no_meio(pid, alvo, colchete, permitir_abaixo_original)
        d = self.diferenca_jogo(pid)
        if d is None and not registrar:
            d = (0.0, 0.5, 1.0)   # sem nada visto no jogo: vale a fórmula exata (não o valor arredondado)
        r = ajustar(self.formula, j.atributos, self.original(pid), j.pos, j.estilo, visto, alvo,
                    permitir_abaixo_original, diferenca=d[0] if d else None, escala=d[2] if d else 1.0,
                    pe=j.pe)
        self.definir(pid, r.novo)
        return r

    def _colchete(self, pid, alvo):
        """(L, H): a observação com maior fórmula que deu ABAIXO do alvo e a com menor fórmula que deu ACIMA,
        quando L < H. Alguns jogadores pulam um número no jogo (84 -> 86 com +0,4 na fórmula); aí o ajuste
        certo é ir para o meio desses dois estados, não dar outro passo inteiro."""
        j = self.jogadores[pid]
        hist = [h for h in historico(self.observacoes.get(str(pid))) if h.get("pos") == j.pos]

        def f(h):
            return self.formula.conta(h["atributos"], j.pos, j.pe)

        baixo = [h for h in hist if h["visto"] < alvo]
        cima = [h for h in hist if h["visto"] > alvo]
        if not baixo or not cima:
            return None
        L, H = max(baixo, key=f), min(cima, key=f)
        return (L, H) if f(L) < f(H) else None

    def _ajustar_no_meio(self, pid, alvo, colchete, permitir_abaixo_original):
        """Parte do estado L (que deu abaixo do alvo) e sobe até o meio do caminho para H (que deu acima)."""
        j = self.jogadores[pid]
        L, H = colchete
        fL = self.formula.conta(L["atributos"], j.pos, j.pe)
        fH = self.formula.conta(H["atributos"], j.pos, j.pe)
        meio = (fL + fH) / 2
        r = ajustar(self.formula, list(L["atributos"]), self.original(pid), j.pos, j.estilo, alvo, alvo,
                    permitir_abaixo_original, diferenca=alvo - meio, escala=1.0, pe=j.pe)
        nota = (f"Esse jogador pula no jogo: com fórmula {fL:.2f} deu {L['visto']} e com {fH:.2f} deu {H['visto']}. "
                f"Fui para o meio ({meio:.2f}); confira de novo.")
        if fH - fL < 0.08:
            r.avisos.append(f"Entre {L['visto']} e {H['visto']} não sobra meio-termo (fórmula {fL:.2f} a {fH:.2f}): "
                            f"parece que o jogo não mostra {alvo} para esse jogador.")
        r.avisos.insert(0, nota)
        r.alcancou = fH - fL >= 0.08
        self.definir(pid, r.novo)
        return r

    # ------------------------------------------------------------ gravação

    def transferir(self, pid, tid):
        """Deixa pendente a transferência (tira dos clubes, mantém nas seleções, põe em `tid`)."""
        self.transferencias = [t for t in self.transferencias if t[0] != pid] + [(pid, tid)]

    def definir_campo(self, pid, campo, valor):
        self.campos_pendentes.setdefault(pid, {})[campo] = valor

    def total_pendentes(self):
        """Jogadores com alguma coisa esperando gravar (atributos, campos como a idade ou saída de clube)."""
        transferidos = {pid for pid, _ in getattr(self, "transferencias", [])}
        rodada = getattr(self, "base_rodada", None)
        base = {j["pid"] for plano in (getattr(self, "base_plano", None), rodada and rodada[1])
                for t in (plano or {}).get("times", []) for j in t["titulares"] + t["reservas"]}
        return len(set(self.pendentes) | set(self.campos_pendentes) | transferidos | set(self.pids_camisas())
                   | base | getattr(self, "_pids_escalacoes", set()))

    def pids_camisas(self):
        """Quem muda de camisa pelo site (só quem já está no clube no jogo com outro número ou chega nele)."""
        out = []
        for tid, pedido in getattr(self, "camisas", {}).items():
            atual = dict(self.elencos.get(tid, []))
            out += [p for p, n in pedido.items() if atual.get(p) != n]
        return out

    # ------------------------------------------------------------ aposentados do site

    def buscar_aposentados(self):
        """Lista do site dos aposentados (rede: rodar fora da tela)."""
        from .site_api import Site
        return Site.de_config(self.cfg).aposentados() or []

    def aplicar_aposentados(self, lista):
        """Quem se aposentou no site e ainda está em algum clube no jogo sai dos clubes (fica nas seleções). Fica
        pendente como uma transferência sem destino e vai para o save ao gravar. Devolve (saidas [(nome, [times])], avisos)."""
        saidas, avisos = [], []
        ja = {pid for pid, _ in self.transferencias}
        for a in lista:
            pid = a.get("pesId")
            if pid is None or pid not in self.jogadores:
                avisos.append(f"{a.get('nome')}: sem ID do PES ligado no site.")
                continue
            clubes = [t for t in self.times_do.get(pid, []) if t not in self.selecoes]
            if not clubes or pid in ja:
                continue
            self.transferir(pid, None)
            saidas.append((self.jogadores[pid].nome, [self.times.get(t, str(t)) for t in clubes]))
        return saidas, avisos

    # ------------------------------------------------------------ escalações do site (formação e titulares)

    def buscar_escalacoes(self):
        """A escalação ATIVA de cada time do site + jogadores com ID do PES (rede: rodar fora da tela).
        -> {escalacoes, ligacoes}"""
        from .site_api import ErroSite, Site
        escalacoes = Site.de_config(self.cfg).escalacoes()
        if escalacoes is None:
            raise ErroSite("O site ainda não tem /api/admin/pes/escalacoes — publique o site.")
        return {"escalacoes": escalacoes, "ligacoes": self.buscar_elencos_do_site()}

    def _planejar_escalacoes(self, data, dados):
        correcoes = self._correcoes_id()

        def pes_de(item):   # lugar/reserva do site: o ID do PES que o site tem, senão a ligação do editor
            pid = item.get("pesId")
            if pid is None:
                pid = self.ligacoes.pes_de(item.get("playerId"))
            return correcoes.get(pid, pid)

        clubes = self._clubes_dos_times_do_site(dados["ligacoes"])
        nome = lambda pid: self.jogadores[pid].nome if pid in self.jogadores else f"PES {pid}"  # noqa: E731
        return esc.planejar(data, self.offs_elencos, dados["escalacoes"], clubes.get, pes_de, nome)

    def conferir_escalacoes(self, dados):
        """Diz o que mudaria (sobre o save + o que já está pendente). Não deixa nada pendente.
        -> (mudancas, avisos, iguais)"""
        data, _ = self.montar_novos() if self.total_pendentes() else (self.data, None)
        return self._planejar_escalacoes(data, dados)

    @staticmethod
    def escalacoes_vistas(dados, times):
        """[{teamName, atualizadaEmUtc}] das escalações de `times` (nomes do site) como vieram do site."""
        times = set(times)
        return [{"teamName": x["teamName"], "atualizadaEmUtc": x["atualizadaEmUtc"]}
                for x in (dados or {}).get("escalacoes", []) if x.get("teamName") in times]

    def marcar_escalacoes_vistas(self, itens):
        """Avisa o site que essas escalações estão no jogo ("Marcar como visto" em /admin/escalacoes). Rede: rodar
        fora da tela. Vale também no modo restrito: é a única coisa que outro PC manda ao site (quem aplicou a
        escalação no jogo foi ele). -> resposta do site ou None."""
        if not itens:
            return None
        from .site_api import Site
        return Site.de_config(self.cfg).marcar_escalacoes_vistas(itens)

    def pedir_escalacoes(self, dados):
        """Deixa as escalações do site pendentes (vão para o save em "Gravar alterações")."""
        mudancas, _, _ = self._planejar_escalacoes(self.data, dados)
        self.escalacoes_site = dados
        elencos = abrir_elencos(self.data, self.offs_elencos)
        # os titulares dos times que mudam contam como pendentes (o botão "Gravar" depende disso)
        self._pids_escalacoes = {elencos[m["tid"]].vagas[v][0] for m in mudancas for v in m["escalacao"][:11]}
        return mudancas

    # ------------------------------------------------------------ transferências do site (janela de transferências)

    def buscar_elencos_do_site(self):
        """Todos os jogadores do site com o time e o ID do PES (rede: rodar fora da tela)."""
        from .site_api import ErroSite, Site
        lista = Site.de_config(self.cfg).ligacoes()
        if lista is None:
            raise ErroSite("O site não tem a lista de jogadores com ID do PES (/api/admin/pes/ligacoes).")
        return lista

    # ------------------------------------------------------------ camisas (aba Camisas do site)

    def _clubes_dos_times_do_site(self, lista):
        """nome do time no site -> tid do clube no jogo. Vale o referencia/site_times.json; time que não está lá
        usa o clube do jogo onde está a maioria dos jogadores dele (pelo menos metade)."""
        try:
            with open(self.cfg.site_times, encoding="utf-8") as f:
                mapa = dict(json.load(f).get("times", {}))
        except (OSError, ValueError):
            mapa = {}
        contagem, total = {}, {}
        for j in lista:
            time, pid = j.get("teamName"), j.get("pesId")
            if not time or time in mapa:
                continue
            total[time] = total.get(time, 0) + 1
            for t in self.times_do.get(pid, []):
                if t not in self.selecoes:
                    contagem.setdefault(time, {}).setdefault(t, 0)
                    contagem[time][t] += 1
        for time, c in contagem.items():
            tid, n = max(c.items(), key=lambda x: x[1])
            if n * 2 >= total[time]:
                mapa[time] = tid
        # Times da Liga de Base (academias): o time no site tem o nome do jogo; os jogadores são sem clube no site.
        for tid in self.times_base():
            nome = self.times.get(tid)
            if nome and nome not in mapa:
                mapa[nome] = tid
        return mapa

    def camisas_do_jogo(self, lista):
        """Para "Enviar camisas ao site": [{playerId, numero}] de quem está no clube do jogo do time dele no site.
        lista = /api/admin/pes/ligacoes. Devolve (itens, quantos ficaram de fora por estar em outro clube no jogo)."""
        clubes = self._clubes_dos_times_do_site(lista)
        itens, fora = [], 0
        for j in lista:
            tid = clubes.get(j.get("teamName"))
            pid = j.get("pesId")
            if tid is None or pid is None:
                continue
            numero = dict(self.elencos.get(tid, [])).get(pid)
            if numero and 1 <= numero <= 99:
                itens.append({"playerId": j["playerId"], "numero": numero})
            else:
                fora += 1
        return itens, fora

    def enviar_camisas_ao_site(self):
        """Baixa a lista do site e manda as camisas que estão no save (o site só preenche quem não tem número)."""
        from .site_api import Site
        lista = self.buscar_elencos_do_site()
        itens, fora = self.camisas_do_jogo(lista)
        r = Site.de_config(self.cfg).enviar_camisas(itens) or {}
        r["outroClube"] = fora
        return r

    def aplicar_camisas_do_site(self, lista):
        """Os números que os técnicos escolheram no site vão para os elencos do jogo (fica pendente, vai ao gravar).
        Só nos times do site ligados a um clube do jogo e só para quem está nesse clube no jogo (ou chegando nele
        por transferência pendente). Devolve (mudancas [(time, nome, de, para)], avisos)."""
        clubes = self._clubes_dos_times_do_site(lista)
        destino = dict(self.transferencias)
        pedidos, avisos = {}, []
        for j in lista:
            tid, pid, numero = clubes.get(j.get("teamName")), j.get("pesId"), j.get("numeroCamisa")
            if tid is None or pid is None or not numero:
                continue
            fica = tid in self.times_do.get(pid, []) and destino.get(pid, tid) == tid
            if not fica and destino.get(pid) != tid:
                continue   # ainda em outro clube no jogo: vai quando a transferência for feita
            pedidos.setdefault(tid, {})[pid] = numero
        self.camisas, mudancas = {}, []
        for tid, pedido in pedidos.items():
            atual = dict(self.elencos.get(tid, []))
            if all(atual.get(p) == n for p, n in pedido.items()):
                continue
            self.camisas[tid] = pedido
            nome = self.times.get(tid, str(tid))
            for p, n in pedido.items():
                if atual.get(p) != n and p in self.jogadores:
                    mudancas.append((nome, self.jogadores[p].nome, atual.get(p), n))
        if self.camisas:   # confere numa cópia: número repetido ou elenco estranho não pode estragar o save
            try:
                self.montar_novos()
            except ErroElenco as e:
                self.camisas = {}
                avisos.append(f"Não apliquei as camisas: {e}")
                mudancas = []
        return mudancas, avisos

    def conferir_transferencias(self, lista):
        """Compara os elencos dos times do site (referencia/site_times.json) com os do jogo: cada um desses times
        tem que ter no jogo exatamente quem está nele no site. Só lê; nada fica pendente.
        Devolve (movimentos, avisos). Movimento = {pid, nome, tipo, de, para, destino}:
          tipo "troca"     — saiu de um time do site para outro;
          tipo "chegada"   — entrou num time do site vindo de fora (outro clube do jogo ou sem clube);
          tipo "dispensa"  — está num time do site no jogo, mas no site ficou sem time: vai para um time da Série B
                             do jogo (jogador sem clube às vezes some do jogo). Escolhe o que tem menos gente na
                             posição dele (depois o menor elenco), deixando por último os quase cheios; sem Série B,
                             sai do clube (destino None)."""
        QUASE_CHEIO = MAXIMO - 4
        with open(self.cfg.site_times, encoding="utf-8") as f:
            mapa = json.load(f)
        times = mapa.get("times", {})
        correcoes = {int(k): int(v) for k, v in mapa.get("correcoes_id", {}).items()}
        nome_site = {tid: nome for nome, tid in times.items()}
        avisos, desconhecidos = [], {}
        quer, sem_time, quem = {}, set(), {}   # pid -> tid no site; pids sem time no site; pid -> nome no site
        na_base = set()   # desceram do clube para a base (sobe e desce): quem põe no time da base é a "Liga de base…"
        for j in lista:
            if j.get("cedidoBase"):
                if j.get("pesId") is not None:
                    na_base.add(correcoes.get(j["pesId"], j["pesId"]))
                continue
            time, pid = _time_no_jogo(j), j.get("pesId")
            if time and time not in times:
                desconhecidos[time] = desconhecidos.get(time, 0) + 1
                continue
            if pid is None:
                if time:
                    avisos.append(f"{j.get('name')} ({time}): sem ID do PES no site — ligue em “Ligações com o "
                                  f"site…” ou coloque no jogo à mão.")
                continue
            pid = correcoes.get(pid, pid)
            if pid not in self.jogadores:
                if time:
                    avisos.append(f"{j.get('name')} ({time}): o ID do PES {pid} não existe no jogo.")
                continue
            if not time:
                sem_time.add(pid)
                continue
            if pid in quer and quer[pid] != times[time]:
                avisos.append(f"{j.get('name')}: o ID do PES {pid} está em dois jogadores do site "
                              f"({nome_site[quer[pid]]} e {time}) — deixei como está.")
                quer[pid] = None
                continue
            quer[pid], quem[pid] = times[time], j.get("name")
        for time, n in sorted(desconhecidos.items()):
            avisos.append(f"Time “{time}” do site ({n} jogadores) não está ligado a um time do jogo "
                          f"(referencia/site_times.json) — ficou de fora.")

        def nome_time(tid):
            return nome_site.get(tid) or self.times.get(tid, f"Time {tid}")

        ja = dict(self.transferencias)
        movimentos = []
        tamanho = {tid: len(v) for tid, v in self.elencos.items()}   # elencos depois dos movimentos já decididos
        for pid, destino in ja.items():
            self._contar_ida(tamanho, pid, destino)
        for pid, tid in quer.items():
            if tid is None or ja.get(pid, -1) == tid:
                continue
            clubes = [t for t in self.times_do.get(pid, []) if t not in self.selecoes]
            if clubes == [tid]:
                continue
            de = [t for t in clubes if t != tid]
            self._contar_ida(tamanho, pid, tid)
            movimentos.append({"pid": pid, "nome": self.jogadores[pid].nome, "destino": tid,
                               "tipo": "troca" if any(t in nome_site for t in de) else "chegada",
                               "de": ", ".join(nome_time(t) for t in de) or "sem clube", "para": nome_time(tid)})
        serie_b = self.times_serie_b()
        if not serie_b and any(p in sem_time for tid in times.values() for p, _ in self.elencos.get(tid, [])):
            avisos.append("Não achei os times da Série B (CompetitionEntry.bin do patch): dispensado fica sem clube.")
        na_posicao = {}   # (time, posição) -> quantos
        for tid in serie_b:
            for p, _ in self.elencos.get(tid, []):
                if p in self.jogadores:
                    chave = (tid, self.jogadores[p].pos)
                    na_posicao[chave] = na_posicao.get(chave, 0) + 1
        for tid in times.values():
            for pid, _ in self.elencos.get(tid, []):
                if pid in quer or pid in na_base:
                    continue
                if pid in sem_time:
                    if pid in ja:
                        continue
                    pos = self.jogadores[pid].pos
                    livres = [t for t in serie_b if tamanho.get(t, 0) < MAXIMO]
                    destino = min(livres, key=lambda t: (tamanho[t] >= QUASE_CHEIO, na_posicao.get((t, pos), 0),
                                                         tamanho[t],
                                                         normalizar(self.times.get(t, ""))), default=None)
                    if destino is not None:
                        self._contar_ida(tamanho, pid, destino)
                        na_posicao[(destino, pos)] = na_posicao.get((destino, pos), 0) + 1
                    movimentos.append({"pid": pid, "nome": self.jogadores[pid].nome, "destino": destino,
                                       "tipo": "dispensa", "de": nome_time(tid),
                                       "para": nome_time(destino) if destino else "sem clube"})
                elif pid in self.jogadores:
                    avisos.append(f"{self.jogadores[pid].nome} (PES {pid}) está no {nome_time(tid)} no jogo, mas "
                                  f"não está no site — deixei como está.")
        ordem = {"troca": 0, "chegada": 1, "dispensa": 2}
        movimentos.sort(key=lambda m: (ordem[m["tipo"]], normalizar(m["de"] if m["tipo"] == "dispensa" else m["para"]),
                                       normalizar(m["nome"])))
        return movimentos, avisos

    def _contar_ida(self, tamanho, pid, destino):
        for t in self.times_do.get(pid, []):
            if t != destino and t not in self.selecoes:
                tamanho[t] -= 1
        if destino is not None and destino not in self.times_do.get(pid, []):
            tamanho[destino] = tamanho.get(destino, 0) + 1

    def times_serie_b(self):
        """Times da Série B do jogo que recebem os dispensados (sem clube do site): os da lista da liga NO SAVE
        depois dos 10 da liga de base. (O CompetitionEntry.bin do patch não serve: a Série B que o jogo mostra
        é a do save, com Atlético MG/PR e Goiás no lugar de Corinthians/Juventude/Paraná.)"""
        if getattr(self, "_serie_b", None) is None:
            fora = self.times_intocaveis()
            self._serie_b = [t for t in self.times_veteranos() if t in self.elencos and t not in fora]
        return self._serie_b

    # ------------------------------------------------------------ liga de base (Série B do jogo)

    def ligas_do_save(self):
        """{"serie_b", "chile", "colombia"} -> tids na ordem da tela de seleção (lista de ligas do save)."""
        return {k: lb.times_da_liga(self.data, off) for k, off in lb.OFF_LIGAS.items()}

    def times_base(self):
        return self.ligas_do_save()["serie_b"][:lb.TIMES_NA_BASE]

    def times_veteranos(self):
        return self.ligas_do_save()["serie_b"][lb.TIMES_NA_BASE:]

    def buscar_dados_base(self):
        """(lista do site com ID do PES, aposentados) — rede: rodar fora da tela."""
        from .site_api import ErroSite, Site
        site = Site.de_config(self.cfg)
        lista = site.ligacoes()
        if lista is None:
            raise ErroSite("O site não tem a lista de jogadores com ID do PES (/api/admin/pes/ligacoes).")
        return lista, site.aposentados() or [], site.academias_elencos()

    def _correcoes_id(self):
        try:
            with open(self.cfg.site_times, encoding="utf-8") as f:
                return {int(k): int(v) for k, v in json.load(f).get("correcoes_id", {}).items()}
        except (OSError, ValueError):
            return {}

    def modelos_formacao(self):
        """formação -> time do jogo que já joga nela (de onde a formação é copiada)."""
        if self._modelos_base is None:
            ligas = self.ligas_do_save()
            excluir = set(self.selecoes) | self.times_intocaveis() | set(ligas["serie_b"])
            self._modelos_base = lb.achar_modelos(self.data, self.offs_elencos, excluir)
        faltam = [f for f in lb.FORMACOES if f not in self._modelos_base]
        if faltam:
            raise ErroElenco("Não achei no jogo um time que use " + ", ".join(faltam) + " para copiar a formação.")
        return self._modelos_base

    def sortear_liga_base(self, lista, aposentados, semente=None):
        """Sorteia os 10 times e planeja as transferências. Não deixa nada pendente.
        Devolve (plano, movimentos, avisos)."""
        self.modelos_formacao()   # falha cedo se faltar formação
        correcoes = self._correcoes_id()
        pool, avisos = lb.candidatos(lista, aposentados, self.jogadores, correcoes)
        times = [(tid, self.times.get(tid, f"Time {tid}")) for tid in self.times_base()]
        if len(times) < lb.TIMES_NA_BASE:
            raise ErroElenco(f"A Série B do jogo tem só {len(times)} times na lista do save.")
        plano, av = lb.sortear(pool, times, semente)
        movimentos, av2 = self._movimentos_base(plano, lista, aposentados, correcoes)
        return plano, movimentos, avisos + av + av2

    def liga_base_das_academias(self, lista, aposentados, academias, semente=None):
        """Monta os 10 times da base com o elenco das academias do site e planeja as transferências. Não deixa nada
        pendente. Devolve (plano, movimentos, avisos)."""
        self.modelos_formacao()   # falha cedo se faltar formação
        correcoes = self._correcoes_id()
        times = [(tid, self.times.get(tid, f"Time {tid}")) for tid in self.times_base()]
        plano, avisos = lb.montar_das_academias(academias, times, self.jogadores, correcoes, semente)
        movimentos, av = self._movimentos_base(plano, lista, aposentados, correcoes)
        return plano, movimentos, avisos + av

    def _movimentos_base(self, plano, lista, aposentados, correcoes):
        aposentados_ids = {a.get("playerId") for a in aposentados}
        clubes = self._clubes_dos_times_do_site(lista)
        sem_clube, clube_site = set(), {}
        for j in lista:
            pid = correcoes.get(j.get("pesId"), j.get("pesId"))
            if pid is None:
                continue
            time = _time_no_jogo(j)
            if not time and j.get("playerId") not in aposentados_ids:
                sem_clube.add(pid)
            elif time and not j.get("cedidoBase") and clubes.get(time) is not None:
                clube_site[pid] = clubes[time]
        ligas = self.ligas_do_save()
        pids_site = {correcoes.get(j.get("pesId"), j.get("pesId")) for j in lista if j.get("pesId") is not None}
        return lb.planejar_movimentos(plano, self.elencos, self.times_do, self.selecoes,
                                      self.times_veteranos(), ligas["colombia"], ligas["chile"], sem_clube, pids_site,
                                      clube_site)

    def aplicar_liga_base(self, plano, movimentos):
        """Deixa pendente (vai para o save em "Gravar alterações"). Antes monta numa cópia em memória e confere
        elencos, escalações e formações; se algo não fechar, desfaz e levanta ErroElenco."""
        antes, plano_antes = list(self.transferencias), self.base_plano
        anteriores = getattr(self, "_pids_base", set())   # sorteio anterior ainda pendente: sai por inteiro
        self.transferencias = [t for t in self.transferencias if t[0] not in anteriores]
        self._pids_base = {m["pid"] for m in movimentos}
        for m in movimentos:
            self.transferir(m["pid"], m["destino"])
        self.base_plano = plano
        try:
            data, _ = self.montar_novos()
            abrir_elencos(data, self.offs_elencos)
        except ErroElenco as e:
            self.transferencias, self.base_plano, self._pids_base = antes, plano_antes, anteriores
            raise ErroElenco(re.sub(r"time (\d+)", lambda m: self.times.get(int(m[1]), m[0]), str(e))) from e

    def plano_base_gravado(self):
        """O último sorteio gravado no save (dados/liga_base.json) ou None."""
        return self._ler_json(self.cfg.liga_base) or None

    def enviar_liga_base_ao_site(self, plano=None):
        """Manda ao site o sorteio gravado: times (nome do jogo), formação e elenco (ids do SITE). Rede: rodar
        fora da tela. Devolve a resposta do site."""
        from .site_api import ErroSite, Site
        plano = plano or self.plano_base_gravado()
        if not plano:
            raise ErroSite("Nenhuma liga de base gravada ainda (dados/liga_base.json).")
        times = []
        for t in plano["times"]:
            jogadores = [{"playerId": j["site_id"], "papel": j["papel"], "titular": True, "ordem": k}
                         for k, j in enumerate(t["titulares"])]
            jogadores += [{"playerId": j["site_id"], "papel": "RES", "titular": False, "ordem": 11 + k}
                          for k, j in enumerate(t["reservas"])]
            times.append({"nome": t["nome"], "formacao": t.get("formacao_site") or t["formacao"],
                          "jogadores": jogadores})
        return Site.de_config(self.cfg).enviar_liga_base(times)

    def historico_rodizio(self):
        """{"N": {"tid": [pids dos 11]}}: o que o rodízio gravou no save em cada rodada da base."""
        return self._ler_json(self.cfg.rodizio_base).get("rodadas", {})

    def rodizio_da_rodada(self, rodada, pular=()):
        """(plano da rodada, trocas, já está no save?) — não deixa nada pendente. `pular` = nomes dos times da base
        que têm escalação no site (os donos da academia escalaram): esses não entram no rodízio."""
        plano = self.plano_base_gravado()
        if not plano:
            raise ErroElenco("Nenhuma liga de base gravada ainda (dados/liga_base.json).")
        pular = set(pular or ())
        if pular:
            plano = dict(plano, times=[t for t in plano["times"] if t.get("nome") not in pular])
        dados = self._ler_json(self.cfg.rodizio_base)
        escolhidas = dados.get("escolhidas", {}).get(str(rodada))   # trocas escolhidas à mão para a rodada
        da_rodada, trocas = lb.rodizio(plano, dados.get("rodadas", {}), rodada, escolhidas=escolhidas)
        modelos = self.modelos_formacao()
        da_rodada = lb.ajustar_formacoes(da_rodada, self.data, self.offs_elencos, modelos)
        no_save = abrir_elencos(self.data, self.offs_elencos)
        igual = all(t["tid"] in no_save and no_save[t["tid"]].ids == ordem
                    and esc.conjuntos(self.data, no_save[t["tid"]]) == lb.formacao_esperada(self.data, no_save,
                                                                                           modelos, t)
                    for t in da_rodada["times"] for ordem in [lb.ordem_no_jogo({"times": [t]})[t["tid"]]])
        return da_rodada, trocas, igual

    def pedir_rodizio(self, rodada, da_rodada):
        """Deixa o rodízio pendente; confere numa cópia em memória (levanta ErroElenco se não fechar)."""
        self.base_rodada = (rodada, da_rodada)
        try:
            data, _ = self.montar_novos()
            abrir_elencos(data, self.offs_elencos)
        except ErroElenco:
            self.base_rodada = None
            raise

    def _registrar_rodizio(self, rodada, da_rodada):
        dados = self._ler_json(self.cfg.rodizio_base)
        dados.setdefault("rodadas", {})[str(rodada)] = {
            str(t["tid"]): [j["pid"] for j in t["titulares"]] for t in da_rodada["times"]}
        dados["gravado_em"] = datetime.datetime.now().isoformat(timespec="seconds")
        self._gravar_json(self.cfg.rodizio_base, dados)

    def _gravar_plano_base(self):
        plano = dict(self.base_plano, gravado_em=datetime.datetime.now().isoformat(timespec="seconds"))
        plano["times"] = [{k: v for k, v in t.items() if k != "soma"} for t in plano["times"]]
        self._arquivar_rodizio_se_liga_nova(self.plano_base_gravado(), plano)
        self._gravar_json(self.cfg.liga_base, plano)

    def _arquivar_rodizio_se_liga_nova(self, antigo, novo):
        """Liga de base nova (2ª edição, elencos das academias): o rodízio da anterior não vale mais. Se menos da
        metade dos jogadores continua, guarda dados/rodizio_base.json com a data no nome e começa do zero."""
        if not antigo or not os.path.exists(self.cfg.rodizio_base):
            return
        def pids(p):
            return {j["pid"] for t in p["times"] for j in t.get("titulares", []) + t.get("reservas", [])}
        velhos, novos = pids(antigo), pids(novo)
        if novos and len(velhos & novos) * 2 >= len(novos):
            return   # mesma liga, só trocas de elenco
        base, ext = os.path.splitext(self.cfg.rodizio_base)
        os.replace(self.cfg.rodizio_base, f"{base}_{datetime.datetime.now():%Y%m%d_%H%M%S}{ext}")

    def aplicar_transferencias_do_site(self, movimentos):
        """Deixa os movimentos pendentes (vão para o save ao gravar). Antes confere numa cópia em memória que todos
        os elencos e escalações continuam válidos; se não, desfaz e levanta ErroElenco (ex.: time com menos de 12)."""
        antes = list(self.transferencias)
        for m in movimentos:
            self.transferir(m["pid"], m["destino"])
        try:
            data, _ = self.montar_novos()
            abrir_elencos(data, self.offs_elencos)   # relê e confere a ordem de todos os times
        except ErroElenco as e:
            self.transferencias = antes
            raise ErroElenco(re.sub(r"time (\d+)", lambda m: self.times.get(int(m[1]), m[0]), str(e))) from e

    # ------------------------------------------------------------ idades do site

    # O banco do patch guarda a idade em 5 bits a partir de 15 (15 a 46); o save, em 6 bits.
    IDADE_MIN, IDADE_MAX = 15, 46

    def buscar_idade_da_liga(self):
        """Pergunta ao site quantos anos somar à idade do jogo (rede: rodar fora da tela). Guarda e devolve o dict."""
        from .site_api import Site
        r = Site.de_config(self.cfg).idade_da_liga()
        if r and "anosASomar" in r:
            self.idade_da_liga = r
        return self.idade_da_liga

    def aplicar_idades_do_site(self):
        """Copia a idade do site (última lista baixada) para os jogadores ligados cuja idade no jogo é diferente.
        O site manda na idade: uma vez por temporada ele faz todos envelhecerem. É espelho — rodar de novo não soma
        nada. Fica pendente como os outros campos e vai para o save (e o banco do patch) ao gravar.
        Devolve (mudancas [(pid, nome, idade no jogo, idade do site)], avisos)."""
        site = self.ligacoes.site
        mudancas, avisos = [], []
        for pes, sid in self.ligacoes.site_do_pes().items():
            j = self.jogadores.get(pes)
            idade = (site.get(sid) or {}).get("age")
            if j is None or idade is None:
                continue
            if idade == self.campos_pendentes.get(pes, {}).get("idade", j.idade):
                continue
            if not self.IDADE_MIN <= idade <= self.IDADE_MAX:
                avisos.append(f"{j.nome}: idade {idade} no site não cabe no jogo ({self.IDADE_MIN}–{self.IDADE_MAX}).")
                continue
            self.definir_campo(pes, "idade", idade)
            mudancas.append((pes, j.nome, j.idade, idade))
        return mudancas, avisos

    def montar_novos(self):
        data, banco = bytearray(self.data), bytearray(self.banco)
        for pid, valores in self.pendentes.items():
            escrever_atributos(data, banco, self.jogadores[pid], valores)
        for pid, campos in self.campos_pendentes.items():
            for campo, valor in campos.items():
                escrever_campo(data, banco, self.idx_save, self.idx_banco, pid, campo, valor)
        self.mudancas_elencos = {}
        if self.transferencias:
            self.mudancas_elencos = aplicar_transferencias(
                data, self.offs_elencos, self.transferencias, self.times_do, self.selecoes,
                lambda pid: self.jogadores[pid].pos if pid in self.jogadores else -1)
        self.mudancas_camisas = []
        if self.camisas:   # depois das transferências: quem chegou também recebe a camisa do site
            elencos = abrir_elencos(data, self.offs_elencos)
            for tid, pedido in self.camisas.items():
                if tid in elencos:
                    self.mudancas_camisas += elencos[tid].definir_camisas(pedido)
                    elencos[tid].gravar(data)
        if self.base_plano:   # liga de base: titulares na ordem da formação, camisas e formação do modelo
            lb.aplicar_escalacoes(data, self.offs_elencos, self.base_plano, self.modelos_formacao())
        elif self.base_rodada:   # rodízio: os 11 da rodada, cada um com a camisa do sorteio
            lb.aplicar_escalacoes(data, self.offs_elencos, self.base_rodada[1], self.modelos_formacao(),
                                  camisas=lb.camisas_do_plano(self.plano_base_gravado()))
        self.mudancas_escalacoes, self.iguais_escalacoes = [], []
        if self.escalacoes_site:   # por último: vale sobre o elenco já com as transferências
            self.mudancas_escalacoes, _, self.iguais_escalacoes = self._planejar_escalacoes(data, self.escalacoes_site)
            esc.aplicar(data, self.offs_elencos, self.mudancas_escalacoes)
        return data, banco

    def gravar(self):
        data, banco = self.montar_novos()
        extra = []
        if self.transferencias or self.camisas or self.base_plano or self.base_rodada or self.escalacoes_site:
            extra = [(INICIO_ELENCOS, fim_elencos(self.offs_elencos)),
                     (INICIO_TATICAS, fim_taticas(self.offs_elencos))]
        info = gravacao.gravar(self.cfg, self.save_raw, self.data, data, self.banco_raw, self.banco, banco,
                               regioes_extra=extra)
        if self.base_plano:
            self._gravar_plano_base()
            info["liga_base"] = len(self.base_plano["times"])
        if self.base_rodada:
            self._registrar_rodizio(*self.base_rodada)
            info["rodizio_base"] = self.base_rodada[0]
        info["elencos"] = self.mudancas_elencos
        info["idades"] = sum("idade" in c for c in self.campos_pendentes.values())
        info["camisas"] = len(self.mudancas_camisas)
        info["escalacoes"] = self.mudancas_escalacoes
        # o que agora está no jogo igual ao site: o site pode dar baixa no aviso de mudanças desses times
        info["escalacoes_vistas"] = self.escalacoes_vistas(
            self.escalacoes_site, [m["time"] for m in self.mudancas_escalacoes] + list(self.iguais_escalacoes))
        # o que foi para o save e o site precisa saber (confirmado em sincronizar_site)
        gravadas = self.evo_local.setdefault("gravadas", {})
        for eid, e in self.evolucoes.items():
            if e["pid"] in self.pendentes:
                gravadas[str(eid)] = e["pid"]
        enviar = self.evo_local.setdefault("enviar", {})
        for pid in self.pendentes:
            sid = self.no_site(pid)
            if sid:
                enviar[str(pid)] = sid
        self._gravar_json(self.cfg.evolucoes, self.evo_local)
        info["evolucoes"] = [e for e in self.evolucoes.values() if e["pid"] in self.pendentes]
        # tudo o que foi gravado vai para a lista "a conferir" no jogo
        if self.pendentes:
            self.marcar_a_conferir(list(self.pendentes), "atributos alterados")
        if self.transferencias:
            self.marcar_a_conferir([pid for pid, _ in self.transferencias], "transferido")
        self.carregar()
        return info

    def gravar_reaplicando(self):
        """Grava; se o arquivo mudou no disco (o jogo gravou ao fechar), relê e reaplica as alterações de quem
        o jogo não mexeu. Devolve (info ou None, [pids que o jogo mudou e ficaram de fora])."""
        try:
            return self.gravar(), []
        except gravacao.ArquivoMudou:
            pass
        pendentes = dict(self.pendentes)
        evolucoes = dict(self.evolucoes)
        transferencias = list(self.transferencias)   # elencos: refeitos sobre o que o jogo gravou
        tinha_idades = any("idade" in c for c in self.campos_pendentes.values())
        camisas = dict(self.camisas)   # espelho do site: vale de novo sobre o que o jogo gravou
        escalacoes_site = self.escalacoes_site   # idem: refeitas sobre o que o jogo gravou
        base_plano = self.base_plano   # a escalação confere o elenco de novo ao montar
        base_rodada = self.base_rodada
        antes = {pid: list(self.jogadores[pid].atributos) for pid in pendentes}
        self.carregar()
        self.base_plano = base_plano
        self.base_rodada = base_rodada
        conflitos = []
        for pid, valores in pendentes.items():
            if pid in self.jogadores and self.jogadores[pid].atributos == antes[pid]:
                self.definir(pid, valores)
            else:
                conflitos.append(pid)
        self.evolucoes = {k: e for k, e in evolucoes.items() if e["pid"] in self.pendentes}
        if tinha_idades:  # espelho do site: é só copiar de novo sobre o que o jogo gravou
            self.aplicar_idades_do_site()
        self.transferencias = transferencias
        self.camisas = camisas
        if escalacoes_site:
            self.pedir_escalacoes(escalacoes_site)
        return (self.gravar() if self.total_pendentes() else None), conflitos

    # ------------------------------------------------------------ evoluções do site (venda rápida)

    def sincronizar_site(self):
        """Conta ao site o que já está no save: evoluções gravadas e os atributos dos jogadores do site que foram
        gravados (o site passa a ter os atributos do jogo e recalcula o overall). Sem pendências, não faz nada.
        Devolve o resultado do site ou None. Erro de rede/site sobe (ErroSite): fica para a próxima vez."""
        from .site_api import Site
        gravadas = self.evo_local.get("gravadas", {})
        enviar = self.evo_local.get("enviar", {})
        if not gravadas and not enviar:
            return None
        atributos = []
        for pid_txt, sid in enviar.items():
            j = self.jogadores.get(int(pid_txt))
            if j is not None:
                atributos.append({"playerId": sid, "atributos": list(j.atributos), "posicaoPes": j.pos,
                                  "peFracoUso": j.pe_uso, "peFracoPrecisao": j.pe_prec})
        r = Site.de_config(self.cfg).sincronizar([int(k) for k in gravadas], atributos)
        self.evo_local = {"gravadas": {}, "enviar": {}}
        self._gravar_json(self.cfg.evolucoes, self.evo_local)
        return r

    def enviar_todos_ao_site(self):
        """Manda ao site os atributos do jogo de TODOS os jogadores ligados (o site recalcula o overall de cada um
        pela fórmula). Devolve o resultado do site."""
        enviar = self.evo_local.setdefault("enviar", {})
        for pes, sid in self.ligacoes.site_do_pes().items():
            if pes in self.jogadores:
                enviar[str(pes)] = sid
        self._gravar_json(self.cfg.evolucoes, self.evo_local)
        return self.sincronizar_site()

    def buscar_evolucoes(self):
        """Lista do site das evoluções que ainda não foram para o save (rede: rodar fora da tela)."""
        from .site_api import Site
        return Site.de_config(self.cfg).evolucoes() or []

    def aplicar_evolucoes(self, lista):
        """Soma as mudanças de cada evolução nos atributos do jogo (como alteração pendente, em amarelo).
        Pula as já gravadas no save e as já aplicadas agora. Devolve (aplicadas, avisos)."""
        gravadas = self.evo_local.get("gravadas", {})
        aplicadas, avisos = [], []
        for e in lista:
            if str(e["id"]) in gravadas or e["id"] in self.evolucoes:
                continue
            pid = e.get("pesId")
            if pid is None or pid not in self.jogadores:
                avisos.append(f"{e['nome']}: sem ID do PES ligado no site — ligue em “Ligações com o site…”.")
                continue
            novo = [min(MAX_ATRIB, max(MIN_ATRIB, v + d)) for v, d in zip(self.valores(pid), e["mudancas"])]
            self.definir(pid, novo)
            ev = {"pid": pid, "site_id": e["playerId"], "nome": e["nome"], "motivo": e["motivo"],
                  "de": e["overallAntes"], "para": e["overallDepois"],
                  "mudancas": {ATRIBUTOS[i][1]: d for i, d in enumerate(e["mudancas"]) if d}}
            self.evolucoes[e["id"]] = ev
            aplicadas.append(ev)
        return aplicadas, avisos

    def pids_evolucoes(self):
        """Jogadores com evolução do site esperando gravar."""
        return list(dict.fromkeys(e["pid"] for e in self.evolucoes.values() if e["pid"] in self.pendentes))

    # ------------------------------------------------------------ observações

    @staticmethod
    def _ler_json(caminho):
        try:
            with open(caminho, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _gravar_json(caminho, obj):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        os.replace(tmp, caminho)

    def _ler_observacoes(self):
        try:
            with open(self.cfg.observacoes, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _gravar_observacoes(self):
        os.makedirs(os.path.dirname(self.cfg.observacoes), exist_ok=True)
        tmp = self.cfg.observacoes + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.observacoes, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.cfg.observacoes)
