# -*- coding: utf-8 -*-
"""Janela "Conferência de transferências": deixa os elencos do jogo iguais aos times do site.

Mostra o que muda (trocas entre times do site, chegadas de fora, dispensas para a Série B) para conferir antes;
o que ficar marcado vira transferência pendente e vai para o save em "Gravar alterações".
"""
import tkinter as tk
from tkinter import messagebox, ttk

from .elencos import ErroElenco

TIPOS = {"troca": "Troca", "chegada": "Chegada", "dispensa": "Dispensa"}
SIM, NAO = "✔", "—"


class TelaTransferencias(tk.Toplevel):
    def __init__(self, app, movimentos, avisos):
        super().__init__(app)
        self.app, self.s = app, app.sessao
        self.movimentos = movimentos
        self.title("Conferência de transferências")
        self.geometry(f"980x640+{app.winfo_rootx() + 60}+{app.winfo_rooty() + 40}")
        self.transient(app)

        topo = ttk.Frame(self, padding=(14, 10, 14, 4))
        topo.pack(fill="x")
        ttk.Label(topo, text="Transferências do site → jogo", style="Nome.TLabel").pack(side="left")
        self.lbl_resumo = ttk.Label(self, style="Sub.TLabel", padding=(14, 0))
        self.lbl_resumo.pack(anchor="w")
        ttk.Label(self, style="Sub.TLabel", padding=(14, 2), wraplength=940, justify="left", text=(
            "Cada time do site fica no jogo com exatamente os jogadores que tem no site. Quem chega ocupa a vaga "
            "(camisa e lugar na escalação) de quem sai, da mesma posição primeiro. Dispensado vai para um time da "
            "Série B do jogo (o que tem menos gente na posição dele) — clique em “Vai para” para escolher outro. "
            "Clique no resto da linha (ou espaço) para tirar/pôr um movimento.")).pack(anchor="w")

        quadro = ttk.Frame(self, padding=(14, 6))
        quadro.pack(fill="both", expand=True)
        cols = [("ok", "Aplicar", 60, "center"), ("tipo", "Movimento", 90, "w"), ("nome", "Jogador", 220, "w"),
                ("de", "Sai de", 220, "w"), ("para", "Vai para", 220, "w")]
        self.tree = ttk.Treeview(quadro, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for c, titulo, larg, anc in cols:
            self.tree.heading(c, text=titulo)
            self.tree.column(c, width=larg, anchor=anc, stretch=c in ("nome", "de", "para"))
        barra = ttk.Scrollbar(quadro, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        self.tree.pack(side="left", fill="both", expand=True)
        barra.pack(side="left", fill="y")
        self.tree.tag_configure("fora", foreground="#9ca3af")
        for k, m in enumerate(movimentos):
            self.tree.insert("", "end", iid=str(k),
                             values=(SIM, TIPOS[m["tipo"]], m["nome"], m["de"], m["para"]))
        self.tree.bind("<ButtonRelease-1>", self._clicou)
        self.tree.bind("<space>", lambda e: self._alternar(self.tree.focus()))

        if avisos:
            caixa = ttk.LabelFrame(self, text=f"Avisos ({len(avisos)}) — não mexi nestes", style="Secao.TLabelframe",
                                   padding=(8, 4))
            caixa.pack(fill="x", padx=14, pady=(0, 6))
            txt = tk.Text(caixa, height=min(6, len(avisos)), wrap="word", font=("Segoe UI", 9), relief="flat",
                          background=self.cget("background"))
            txt.insert("1.0", "\n".join("• " + a for a in avisos))
            txt.config(state="disabled")
            txt.pack(fill="x")

        base = ttk.Frame(self, padding=(14, 6, 14, 12))
        base.pack(fill="x")
        ttk.Button(base, text="Fechar", command=self.destroy).pack(side="right")
        self.btn = ttk.Button(base, text="Preparar para gravar", command=self.confirmar)
        self.btn.pack(side="right", padx=8)
        ttk.Button(base, text="Marcar todos", command=lambda: self._todos(True)).pack(side="left")
        ttk.Button(base, text="Desmarcar todos", command=lambda: self._todos(False)).pack(side="left", padx=6)
        self._resumo()

    def _marcados(self):
        return [self.movimentos[int(i)] for i in self.tree.get_children() if self.tree.set(i, "ok") == SIM]

    def _resumo(self):
        sel = self._marcados()
        cont = {t: sum(m["tipo"] == t for m in sel) for t in TIPOS}
        self.lbl_resumo.config(text=f"{len(sel)} de {len(self.movimentos)} marcados · {cont['troca']} troca(s) · "
                                    f"{cont['chegada']} chegada(s) · {cont['dispensa']} dispensa(s)")
        self.btn.config(state="normal" if sel else "disabled")

    def _alternar(self, iid):
        if not iid:
            return
        marcado = self.tree.set(iid, "ok") == SIM
        self.tree.set(iid, "ok", NAO if marcado else SIM)
        self.tree.item(iid, tags=("fora",) if marcado else ())
        self._resumo()

    def _clicou(self, e):
        if self.tree.identify_region(e.x, e.y) != "cell":
            return
        iid = self.tree.identify_row(e.y)
        if self.tree.identify_column(e.x) == "#5" and self.movimentos[int(iid)]["tipo"] == "dispensa":
            self._escolher_destino(iid)
        else:
            self._alternar(iid)

    def _escolher_destino(self, iid):
        """Combobox em cima da célula “Vai para” com os times da Série B."""
        m = self.movimentos[int(iid)]
        opcoes = {f"{self.s.times.get(t, t)} ({len(self.s.elencos[t])})": t for t in self.s.times_serie_b()}
        opcoes["sem clube"] = None
        x, y, w, h = self.tree.bbox(iid, "para")
        var = tk.StringVar(value=next((k for k, t in opcoes.items() if t == m["destino"]), "sem clube"))
        cb = ttk.Combobox(self.tree, values=list(opcoes), textvariable=var, state="readonly")
        cb.place(x=x, y=y, width=w, height=h)
        cb.focus_set()

        def escolheu(_=None):
            m["destino"] = opcoes[var.get()]
            m["para"] = self.s.times.get(m["destino"], "") if m["destino"] else "sem clube"
            self.tree.set(iid, "para", m["para"])
            cb.destroy()

        cb.bind("<<ComboboxSelected>>", escolheu)
        cb.bind("<Escape>", lambda _: cb.destroy())

        def saiu(_=None):   # clicou fora (a lista aberta do combobox é filha dele: não conta)
            try:
                foco = str(self.focus_get() or "")
            except (KeyError, tk.TclError):   # foco na lista aberta: o tkinter não conhece esse widget
                return
            if cb.winfo_exists() and not foco.startswith(str(cb)):
                cb.destroy()

        cb.bind("<FocusOut>", lambda _: self.after(150, saiu))
        cb.after(50, lambda: cb.winfo_exists() and cb.event_generate("<Down>"))   # já abre a lista

    def _todos(self, marcar):
        for iid in self.tree.get_children():
            self.tree.set(iid, "ok", SIM if marcar else NAO)
            self.tree.item(iid, tags=() if marcar else ("fora",))
        self._resumo()

    def confirmar(self):
        sel = self._marcados()
        try:
            self.s.aplicar_transferencias_do_site(sel)
        except ErroElenco as e:
            messagebox.showerror("Transferências", f"Não dá para aplicar assim — nada ficou pendente:\n\n{e}\n\n"
                                                   "Desmarque algum movimento ou ajuste o elenco no site.", parent=self)
            return
        self.destroy()
        self.app._depois_de_ajuste_em_lote()
        messagebox.showinfo("Transferências", f"{len(sel)} movimento(s) prontos (escalação já refeita).\n\n"
                                              "Clique em “Gravar alterações” para ir para o jogo. Eles também "
                                              "entram na lista “A conferir”.", parent=self.app)
