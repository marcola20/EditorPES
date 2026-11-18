# -*- coding: utf-8 -*-
"""Janela "Ligações com o site": conferir qual jogador do PES corresponde a cada jogador do site."""
import threading
import traceback
import tkinter as tk
from tkinter import messagebox, ttk

from .ligacoes import norm
from .overall import arredondar
from .site_api import ErroSite, Site

VERDE, VERMELHO, CINZA, AMARELO = "#1a7f37", "#c62828", "#6b7280", "#fff4cc"
FILTROS = ["A conferir", "Sugeridos", "Sem ligação", "Colisões", "Confirmados", "Todos"]


class TelaLigacoes(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.s = app, app.sessao
        self.L = self.s.ligacoes
        self.title("Ligações com o site")
        self.geometry(f"1320x780+{app.winfo_rootx() + 30}+{app.winfo_rooty() + 20}")
        self.transient(app)

        topo = ttk.Frame(self, padding=(14, 10, 14, 4))
        topo.pack(fill="x")
        ttk.Label(topo, text="Ligações site ↔ PES", style="Nome.TLabel").pack(side="left")
        self.lbl_resumo = ttk.Label(self, style="Sub.TLabel", padding=(14, 0))   # linha própria: não empurra botões
        self.btn_baixar = ttk.Button(topo, text="Baixar do site de novo", command=self.baixar)
        self.btn_baixar.pack(side="right")
        self.btn_enviar = ttk.Button(topo, text="Enviar ligações confirmadas ao site…", command=self.enviar)
        self.btn_enviar.pack(side="right", padx=8)
        self.btn_atrib = ttk.Button(topo, text="Atualizar atributos no site…", command=self.atualizar_atributos)
        self.btn_atrib.pack(side="right")

        self.lbl_resumo.pack(anchor="w")
        ttk.Label(self, style="Sub.TLabel", padding=(14, 0), wraplength=1250, justify="left", text=(
            "Só as ligações CONFIRMADAS valem para o alvo (coluna Site) e, no futuro, para enviar ao site. "
            "“Sugerido” é a regra automática do site (pelo nome, posição, idade e time). “A conferir” = sugestões "
            "que tinham homônimos no PES, quem ficou sem ligação e colisões.")).pack(anchor="w")

        filtro = ttk.Frame(self, padding=(14, 8))
        filtro.pack(fill="x")
        ttk.Label(filtro, text="Mostrar:").pack(side="left")
        self.var_filtro = tk.StringVar(value=FILTROS[0])
        cb = ttk.Combobox(filtro, values=FILTROS, textvariable=self.var_filtro, state="readonly", width=14)
        cb.pack(side="left", padx=(4, 14))
        cb.bind("<<ComboboxSelected>>", lambda e: self.refazer())
        ttk.Label(filtro, text="Buscar:").pack(side="left")
        self.var_busca = tk.StringVar()
        ent = ttk.Entry(filtro, textvariable=self.var_busca, width=28)
        ent.pack(side="left", padx=4)
        self.var_busca.trace_add("write", lambda *_: self.after(200, self.refazer))
        self.lbl_cont = ttk.Label(filtro, style="Sub.TLabel")
        self.lbl_cont.pack(side="left", padx=12)

        quadro = ttk.Frame(self, padding=(14, 0))
        quadro.pack(fill="both", expand=True)
        cols = [("sid", "Site #", 56, "e"), ("snome", "Nome no site", 170, "w"), ("spos", "Posição site", 120, "w"),
                ("sid2", "Idade", 44, "center"), ("sov", "Ovr site", 58, "center"), ("stime", "Time site", 110, "w"),
                ("pid", "PES", 64, "e"), ("pnome", "Nome no PES", 170, "w"), ("ppos", "Pos", 42, "center"),
                ("pidade", "Idade", 44, "center"), ("pov", "Estim.", 52, "center"),
                ("ptime", "Clube no jogo", 130, "w"), ("status", "Situação", 90, "center"), ("como", "Como", 230, "w")]
        self.tree = ttk.Treeview(quadro, columns=[c[0] for c in cols], show="headings", selectmode="extended")
        for cid, t, w, a in cols:
            self.tree.heading(cid, text=t)
            self.tree.column(cid, width=w, anchor=a, stretch=cid in ("snome", "pnome", "como"))
        self.tree.tag_configure("confirmado", foreground=VERDE)
        self.tree.tag_configure("sem", foreground=VERMELHO)
        self.tree.tag_configure("colisao", background="#fde8e8")
        self.tree.tag_configure("idade", background=AMARELO)
        sb = ttk.Scrollbar(quadro, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.trocar())

        base = ttk.Frame(self, padding=(14, 8, 14, 12))
        base.pack(fill="x")
        ttk.Button(base, text="Confirmar selecionados", command=self.confirmar).pack(side="left")
        ttk.Button(base, text="Trocar jogador do PES… (duplo clique)", command=self.trocar).pack(side="left", padx=6)
        ttk.Button(base, text="Não tem no PES", command=self.sem_pes).pack(side="left")
        ttk.Button(base, text="Voltar para a sugestão", command=self.desconfirmar).pack(side="left", padx=6)
        self.btn_seguros = ttk.Button(base, command=self.confirmar_seguros)
        self.btn_seguros.pack(side="right")
        self.refazer()

    # ------------------------------------------------------------ lista

    def _seguros(self):
        """Sugestões pelo nome único, nome completo (2+ palavras) e idade batendo: quase sem risco."""
        out = []
        for sid, j in self.L.site.items():
            l = self.L.dados.get(str(sid)) or {}
            pes = l.get("pes")
            if l.get("status") == "sugerido" and l.get("como") == "nome único" and " " in norm(j["name"]) \
                    and pes in self.s.jogadores and j.get("age") is not None \
                    and j["age"] - self.s.jogadores[pes].idade in (0, 1):
                out.append(sid)
        return out

    def refazer(self):
        filtro, busca = self.var_filtro.get(), norm(self.var_busca.get())
        colisoes = {sid for v in self.L.colisoes().values() for sid in v}
        self.tree.delete(*self.tree.get_children())
        n = 0
        for sid, j in sorted(self.L.site.items(), key=lambda kv: -kv[1]["overall"]):
            l = self.L.dados.get(str(sid)) or {"pes": None, "status": "sem", "como": "ainda não analisado"}
            st, pes = l["status"], l.get("pes")
            a_conferir = (st == "sugerido" and l.get("como", "").startswith("homônimos")) or st == "sem" \
                or sid in colisoes
            if filtro == "A conferir" and not a_conferir:
                continue
            if filtro == "Sugeridos" and st != "sugerido":
                continue
            if filtro == "Sem ligação" and st != "sem":
                continue
            if filtro == "Colisões" and sid not in colisoes:
                continue
            if filtro == "Confirmados" and st != "confirmado":
                continue
            p = self.s.jogadores.get(pes) if pes else None
            if busca and busca not in norm(j["name"]) and not (p and busca in norm(p.nome)) \
                    and busca != str(sid) and busca != str(pes):
                continue
            tags = [st]
            if sid in colisoes:
                tags.append("colisao")
            elif p and j.get("age") is not None and j["age"] - p.idade not in (0, 1):
                tags.append("idade")
            self.tree.insert("", "end", iid=str(sid), tags=tags, values=(
                sid, j["name"], j.get("positionName") or "", j.get("age") or "", j["overall"], j.get("teamName") or "",
                pes or "", p.nome if p else "", p.pos_pt if p else "", p.idade if p else "",
                arredondar(self.s.overall(pes)) if p else "", self.s.clube(pes) if p else "",
                {"confirmado": "✔ confirmado", "sugerido": "sugerido", "sem": "sem ligação"}.get(st, st),
                l.get("como", "")))
            n += 1
        from collections import Counter
        c = Counter((self.L.dados.get(str(sid)) or {}).get("status", "sem") for sid in self.L.site)
        self.lbl_resumo.config(text=f"{len(self.L.site)} jogadores no site (baixado em "
                                    f"{(self.L.cache.get('baixado_em') or '—').replace('T', ' ')}) · "
                                    f"{c['confirmado']} confirmados · {c['sugerido']} sugeridos · "
                                    f"{c['sem']} sem ligação · {len(colisoes)} em colisão")
        self.lbl_cont.config(text=f"{n} na lista · amarelo = idade não bate · rosa = colisão")
        seg = len(self._seguros())
        self.btn_seguros.config(text=f"Confirmar os {seg} seguros (nome completo único + idade)",
                                state="normal" if seg else "disabled")

    def _selecionados(self):
        return [int(i) for i in self.tree.selection()]

    def _salvar(self):
        self.L.gravar()
        self.s.atualizar_alvos()
        self.refazer()
        self.app._depois_de_ajuste_em_lote()

    # ------------------------------------------------------------ ações

    def confirmar(self):
        sel = self._selecionados()
        sem = [sid for sid in sel if not self.L.pes_de(sid)]
        if sem:
            messagebox.showwarning("Confirmar", "Há selecionados sem jogador do PES; use “Trocar” para escolher.",
                                   parent=self)
        for sid in sel:
            if self.L.pes_de(sid):
                self.L.definir(sid, self.L.pes_de(sid), "confirmado", "conferido por você")
        self._salvar()

    def confirmar_seguros(self):
        seg = self._seguros()
        if seg and messagebox.askyesno("Confirmar", f"Confirmar {len(seg)} ligações pelo nome completo único e "
                                                    f"idade batendo?", parent=self):
            for sid in seg:
                self.L.definir(sid, self.L.pes_de(sid), "confirmado", "nome completo único + idade")
            self._salvar()

    def sem_pes(self):
        for sid in self._selecionados():
            self.L.definir(sid, None, "confirmado", "não tem no PES (marcado por você)")
        self._salvar()

    def desconfirmar(self):
        for sid in self._selecionados():
            self.L.dados.pop(str(sid), None)
        self.L.sugerir(self.s)
        self._salvar()

    def trocar(self):
        sel = self._selecionados()
        if len(sel) != 1:
            messagebox.showinfo("Trocar", "Selecione um jogador do site.", parent=self)
            return
        sid = sel[0]
        j = self.L.site[sid]
        EscolherPes(self, j, self.L.homonimos(self.s, sid), lambda pes: (
            self.L.definir(sid, pes, "confirmado", "escolhido por você"), self._salvar()))

    def _em_fundo(self, botao, texto, trabalho, depois):
        rotulo = botao.cget("text")
        botao.config(state="disabled", text=texto)
        res = {}

        def rodar():
            try:
                res["ok"] = trabalho()
            except Exception as e:  # noqa: BLE001
                res["erro"], res["tb"] = e, traceback.format_exc()

        th = threading.Thread(target=rodar, daemon=True)
        th.start()

        def esperar():
            if th.is_alive():
                self.after(200, esperar)
                return
            botao.config(state="normal", text=rotulo)
            if "erro" in res:
                msg = str(res["erro"]) if isinstance(res["erro"], ErroSite) else res["tb"]
                messagebox.showerror("Site", msg, parent=self)
            else:
                depois(res["ok"])

        esperar()

    def _diferencas(self, no_site):
        """Itens para o PUT: confirmadas que diferem do site + desligar quem está com um ID que é de outro."""
        atual = {j["playerId"]: j.get("pesId") for j in no_site}
        nomes = {j["playerId"]: j["name"] for j in no_site}
        colididos = {sid for v in self.L.colisoes().values() for sid in v}
        quero = {int(sid): l.get("pes") for sid, l in self.L.dados.items()
                 if l.get("status") == "confirmado" and int(sid) in atual and int(sid) not in colididos}
        itens = {sid: pes for sid, pes in quero.items() if atual[sid] != pes}
        dono = {pes: sid for sid, pes in quero.items() if pes}
        for sid, pes in atual.items():
            if pes and pes in dono and dono[pes] != sid and sid not in quero:
                itens[sid] = None  # ligado automaticamente a um jogador do PES que é de outro
        linhas = []
        for sid, pes in itens.items():
            antes = atual[sid]
            txt_antes = f"PES {antes} {self.s.jogadores[antes].nome}" if antes in self.s.jogadores else (antes or "—")
            txt_depois = f"PES {pes} {self.s.jogadores[pes].nome}" if pes in self.s.jogadores else "sem ligação"
            linhas.append(f"#{sid} {nomes[sid]}: {txt_antes} → {txt_depois}")
        return [{"playerId": sid, "pesId": pes} for sid, pes in itens.items()], sorted(linhas), len(colididos)

    def enviar(self):
        site = Site.de_config(self.s.cfg)

        def depois(no_site):
            if no_site is None:
                messagebox.showerror("Site", "O site não respondeu as ligações.", parent=self)
                return
            itens, linhas, colididos = self._diferencas(no_site)
            aviso = f"\n\n{colididos} jogadores em colisão ficaram de fora (resolva antes)." if colididos else ""
            if not itens:
                messagebox.showinfo("Site", "O site já está com todas as ligações confirmadas." + aviso, parent=self)
                return
            mostra = "\n".join(linhas[:25]) + (f"\n… e mais {len(linhas) - 25}" if len(linhas) > 25 else "")
            if not messagebox.askyesno("Enviar ao site", f"{len(itens)} ligações diferentes no site:\n\n{mostra}"
                                                         f"{aviso}\n\nEnviar? (ligação nova recebe os atributos da "
                                                         f"base do PES do site)", parent=self):
                return
            self._em_fundo(self.btn_enviar, "Enviando…", lambda: site.definir_ligacoes(itens),
                           lambda r: messagebox.showinfo(
                               "Site", f"Pronto: {r['ligados']} ligados, {r['desligados']} desligados, "
                                       f"{r['iguais']} já estavam iguais.", parent=self))

        self._em_fundo(self.btn_enviar, "Lendo o site…", site.ligacoes, depois)

    def atualizar_atributos(self):
        """Depois de publicar o pes-jogadores.json.gz novo (gerado do save acertado): todos os confirmados
        recebem os atributos da base do site."""
        site = Site.de_config(self.s.cfg)
        colididos = {sid for v in self.L.colisoes().values() for sid in v}
        itens = [{"playerId": int(sid), "pesId": l["pes"]} for sid, l in self.L.dados.items()
                 if l.get("status") == "confirmado" and l.get("pes") and int(sid) in self.L.site
                 and int(sid) not in colididos]
        if not itens or not messagebox.askyesno(
                "Atualizar atributos", f"Atualizar os atributos de {len(itens)} jogadores no site com a base do PES "
                                       f"que está publicada lá?\n\nUse depois de publicar o pes-jogadores.json.gz "
                                       f"gerado do save acertado.", parent=self):
            return
        self._em_fundo(self.btn_atrib, "Enviando…", lambda: site.definir_ligacoes(itens, atualizar_atributos=True),
                       lambda r: messagebox.showinfo(
                           "Site", f"Pronto: {r.get('atualizados', 0)} atualizados, {r['ligados']} ligados, "
                                   f"{r['iguais']} iguais.", parent=self))

    def baixar(self):
        self.btn_baixar.config(state="disabled", text="Baixando…")
        res = {}

        def rodar():
            try:
                res["n"] = self.s.baixar_site()
            except Exception as e:  # noqa: BLE001
                res["erro"] = e
                res["tb"] = traceback.format_exc()

        th = threading.Thread(target=rodar, daemon=True)
        th.start()

        def esperar():
            if th.is_alive():
                self.after(200, esperar)
                return
            self.btn_baixar.config(state="normal", text="Baixar do site de novo")
            if "erro" in res:
                msg = str(res["erro"]) if isinstance(res["erro"], ErroSite) else res["tb"]
                messagebox.showerror("Site", "Não consegui baixar do site:\n" + msg, parent=self)
            else:
                self._salvar()

        esperar()


class EscolherPes(tk.Toplevel):
    """Escolhe o jogador do PES para um jogador do site (homônimos + busca livre)."""

    def __init__(self, tela, j, homonimos, ao_escolher):
        super().__init__(tela)
        self.s, self.ao_escolher = tela.s, ao_escolher
        self.title(f"Jogador do PES para {j['name']}")
        self.geometry(f"820x480+{tela.winfo_rootx() + 120}+{tela.winfo_rooty() + 120}")
        self.transient(tela)
        self.grab_set()
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=f"Site #{j['playerId']} {j['name']} — {j.get('positionName')}, {j.get('age')} anos, "
                          f"ovr {j['overall']}, {j.get('teamName') or 'sem time'}", font=("Segoe UI Semibold", 11)
                  ).pack(anchor="w")
        linha = ttk.Frame(f)
        linha.pack(fill="x", pady=8)
        ttk.Label(linha, text="Buscar no PES (nome ou ID):").pack(side="left")
        self.var = tk.StringVar(value=j["name"])
        e = ttk.Entry(linha, textvariable=self.var, width=30)
        e.pack(side="left", padx=6)
        self.var.trace_add("write", lambda *_: self.after(200, self.buscar))
        cols = [("id", "PES", 70), ("nome", "Nome", 220), ("pos", "Pos", 50), ("idade", "Idade", 50),
                ("ov", "Estim.", 60), ("time", "Clube no jogo", 200), ("ficha", "Ficha", 60)]
        self.tree = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for cid, t, w in cols:
            self.tree.heading(cid, text=t)
            self.tree.column(cid, width=w, anchor="w" if cid in ("nome", "time") else "center")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda ev: self.escolher())
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(8, 0))
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(b, text="Usar este", command=self.escolher).pack(side="right", padx=6)
        self._homonimos = homonimos
        self.buscar()
        e.focus_set()

    def buscar(self):
        achados, _ = self.s.buscar(self.var.get(), 100)
        ids = list(dict.fromkeys(self._homonimos + [p.id for p in achados]))
        self.tree.delete(*self.tree.get_children())
        for pid in ids[:150]:
            p = self.s.jogadores[pid]
            self.tree.insert("", "end", iid=str(pid), values=(pid, p.nome, p.pos_pt, p.idade,
                                                              arredondar(self.s.overall(pid)),
                                                              self.s.clube(pid) or "sem time", p.fonte))

    def escolher(self):
        sel = self.tree.selection()
        if sel:
            self.ao_escolher(int(sel[0]))
            self.destroy()
