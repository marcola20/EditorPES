# -*- coding: utf-8 -*-
"""Janela "Liga de base": mostra o sorteio dos 10 times da Série B do jogo para conferir antes de gravar.

O sorteio usa os sem clube do site (até a idade do draft; zagueiros e laterais um pouco mais velhos). Cada time
recebe uma formação de 4 atrás e os titulares pelo maior overall; quem estava nos times da base sai (sem clube do
site → times dos veteranos; só do jogo → Colômbia/Chile). "Preparar para gravar" deixa tudo pendente.
"""
import random
import tkinter as tk
from collections import Counter
from tkinter import messagebox, ttk

from .elencos import ErroElenco
from .liga_base import SIGLA_PT


class TelaLigaBase(tk.Toplevel):
    def __init__(self, app, lista, aposentados, academias=None):
        super().__init__(app)
        self.app, self.s = app, app.sessao
        self.lista, self.aposentados = lista, aposentados
        # Academias do site com gente: os times da base vêm delas (o sorteio fica como opção).
        self.academias = academias or []
        self.modo_academias = any(a.get("jogadores") for a in self.academias)
        self.title("Liga de base")
        self.geometry(f"1000x700+{app.winfo_rootx() + 50}+{app.winfo_rooty() + 30}")
        self.transient(app)

        topo = ttk.Frame(self, padding=(14, 10, 14, 4))
        topo.pack(fill="x")
        self.lbl_titulo = ttk.Label(topo, style="Nome.TLabel")
        self.lbl_titulo.pack(side="left")
        self.btn_modo = ttk.Button(topo, command=self.trocar_modo)
        if self.academias:
            self.btn_modo.pack(side="right")
        self.lbl_resumo = ttk.Label(self, style="Sub.TLabel", padding=(14, 0), wraplength=960, justify="left")
        self.lbl_resumo.pack(anchor="w")
        ttk.Label(self, style="Sub.TLabel", padding=(14, 2), wraplength=960, justify="left", text=(
            "Os 10 primeiros times da Série B do jogo ficam só com os sorteados: titulares (maior overall, na "
            "ordem da formação) e reservas. Quem está lá hoje sai — sem clube do site vai para os times dos "
            "veteranos; jogador só do jogo vai para a Colômbia ou o Chile. Clique num time para abrir.")).pack(
            anchor="w")

        quadro = ttk.Frame(self, padding=(14, 6))
        quadro.pack(fill="both", expand=True)
        cols = [("papel", "Vaga", 70, "center"), ("nome", "Jogador", 260, "w"), ("pos", "Posição", 70, "center"),
                ("idade", "Idade", 60, "center"), ("ovr", "Overall", 70, "center"), ("obs", "", 200, "w")]
        self.tree = ttk.Treeview(quadro, columns=[c[0] for c in cols], show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Time")
        self.tree.column("#0", width=230, stretch=False)
        for c, titulo, larg, anc in cols:
            self.tree.heading(c, text=titulo)
            self.tree.column(c, width=larg, anchor=anc, stretch=c in ("nome", "obs"))
        barra = ttk.Scrollbar(quadro, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        self.tree.pack(side="left", fill="both", expand=True)
        barra.pack(side="left", fill="y")
        self.tree.tag_configure("time", font=("Segoe UI Semibold", 10))
        self.tree.tag_configure("reserva", foreground="#6b7280")
        self.tree.tag_configure("improviso", foreground="#b45309")

        self.caixa_avisos = ttk.LabelFrame(self, text="Avisos", style="Secao.TLabelframe", padding=(8, 4))
        self.txt_avisos = tk.Text(self.caixa_avisos, height=4, wrap="word", font=("Segoe UI", 9), relief="flat",
                                  background=self.cget("background"))
        self.txt_avisos.pack(fill="x")

        base = ttk.Frame(self, padding=(14, 6, 14, 12))
        base.pack(fill="x", side="bottom")
        ttk.Button(base, text="Fechar", command=self.destroy).pack(side="right")
        self.btn = ttk.Button(base, text="Preparar para gravar", command=self.confirmar)
        self.btn.pack(side="right", padx=8)
        self.btn_sortear = ttk.Button(base, text="Sortear de novo", command=self.sortear)
        self.btn_sortear.pack(side="left")
        ttk.Button(base, text="Enviar o gravado ao site", command=self.enviar_ao_site).pack(side="left", padx=(6, 18))
        ttk.Button(base, text="Abrir todos", command=lambda: self._abrir(True)).pack(side="left", padx=6)
        ttk.Button(base, text="Fechar todos", command=lambda: self._abrir(False)).pack(side="left")
        self.sortear(semente=0)

    def trocar_modo(self):
        self.modo_academias = not self.modo_academias
        self.sortear(semente=0)

    def sortear(self, semente=None):
        if semente is None:
            semente = random.randrange(1, 10 ** 6)
        self.lbl_titulo.config(text="Liga de base — elencos das academias do site" if self.modo_academias
                               else "Liga de base — sorteio com os sem clube do site")
        self.btn_modo.config(text="Usar o sorteio (sem academias)" if self.modo_academias
                             else "Usar as academias do site")
        self.btn_sortear.config(text="Montar de novo" if self.modo_academias else "Sortear de novo")
        try:
            if self.modo_academias:
                self.plano, self.movimentos, self.avisos = self.s.liga_base_das_academias(
                    self.lista, self.aposentados, self.academias, semente)
            else:
                self.plano, self.movimentos, self.avisos = self.s.sortear_liga_base(self.lista, self.aposentados,
                                                                                  semente)
        except ErroElenco as e:
            messagebox.showerror("Liga de base", str(e), parent=self)
            self.plano, self.movimentos, self.avisos = None, [], [str(e)]
        self._mostrar()

    def _mostrar(self):
        self.tree.delete(*self.tree.get_children())
        if not self.plano:
            self.btn.config(state="disabled")
            return
        for t in self.plano["times"]:
            jog = t["titulares"] + t["reservas"]
            media = sum(j["overall"] for j in t["titulares"]) / 11
            nome_time = t["nome"] + (f" · {t['academia']}" if t.get("academia") else "") \
                + (" · escalação do site" if t.get("tem_escalacao_site") else "")
            it = self.tree.insert("", "end", text=nome_time, open=False, tags=("time",),
                                  values=(t.get("formacao_site") or t["formacao"], f"{len(jog)} jogadores", "", "", f"{media:.1f}",
                                          "média dos titulares"))
            for j in t["titulares"]:
                obs = f"improvisado ({SIGLA_PT[j['pos']]})" if j["improvisado"] else ""
                self.tree.insert(it, "end", text="", tags=("improviso",) if obs else (),
                                 values=(SIGLA_PT[j["papel"]], j["nome"], SIGLA_PT[j["pos"]], j["idade"],
                                         j["overall"], obs))
            for j in t["reservas"]:
                self.tree.insert(it, "end", text="", tags=("reserva",),
                                 values=("res.", j["nome"], SIGLA_PT[j["pos"]], j["idade"], j["overall"], ""))
        tipos = Counter(m["tipo"] for m in self.movimentos)
        n = sum(len(t["titulares"]) + len(t["reservas"]) for t in self.plano["times"])
        self.lbl_resumo.config(text=(
            f"{n} jogadores em {len(self.plano['times'])} times · {len(self.plano['fora'])} de fora · "
            f"{tipos['entra']} entram nos times da base · {tipos['veterano']} sem clube do site vão para os "
            f"veteranos · {tipos['jogo']} jogadores só do jogo vão para Colômbia/Chile"
            + (f" · {tipos['clube']} voltam/sobem para o clube no site" if tipos['clube'] else "")))
        avisos = list(self.avisos)
        if self.plano["fora"]:
            avisos.append("De fora: " + ", ".join(f"{j['nome']} ({j['overall']})" for j in self.plano["fora"]))
        self.txt_avisos.config(state="normal")
        self.txt_avisos.delete("1.0", "end")
        self.txt_avisos.insert("1.0", "\n".join("• " + a for a in avisos))
        self.txt_avisos.config(state="disabled", height=min(6, max(1, len(avisos))))
        if avisos:
            self.caixa_avisos.pack(fill="x", padx=14, pady=(0, 6), before=self.tree.master)
        else:
            self.caixa_avisos.pack_forget()
        self.btn.config(state="normal")

    def enviar_ao_site(self):
        """Manda ao site o sorteio que JÁ ESTÁ no jogo (dados/liga_base.json), não o que está na tela."""
        gravado = self.s.plano_base_gravado()
        if not gravado:
            messagebox.showinfo("Liga de base", "Nenhuma liga de base gravada no jogo ainda.", parent=self)
            return
        if not messagebox.askyesno("Liga de base", (
                f"Mandar ao site o sorteio gravado no jogo em {gravado.get('gravado_em', '?')}?\n\n"
                "O site cria/atualiza os times da base, a liga de base da temporada e os elencos."), parent=self):
            return

        def depois(r):
            texto = (f"{r.get('liga')}: {r.get('times')} times, {r.get('jogadores')} jogadores "
                     f"({r.get('timesCriados')} time(s) criado(s)).")
            if r.get("avisos"):
                texto += "\n\nAvisos:\n" + "\n".join("• " + a for a in r["avisos"][:20])
            messagebox.showinfo("Liga de base", texto, parent=self)

        self.app._em_segundo_plano("Mandando a liga de base ao site…", self.s.enviar_liga_base_ao_site, depois)

    def _abrir(self, abrir):
        for it in self.tree.get_children():
            self.tree.item(it, open=abrir)

    def confirmar(self):
        try:
            self.s.aplicar_liga_base(self.plano, self.movimentos)
        except ErroElenco as e:
            messagebox.showerror("Liga de base", f"Não dá para aplicar assim — nada ficou pendente:\n\n{e}",
                                 parent=self)
            return
        self.destroy()
        self.app._depois_de_ajuste_em_lote()
        messagebox.showinfo("Liga de base", (
            f"Liga de base pronta: {len(self.plano['times'])} times, {len(self.movimentos)} transferências, "
            "escalações e formações.\n\nClique em “Gravar alterações” para ir para o jogo (com o PES fechado). "
            "O sorteio fica guardado em dados/liga_base.json."), parent=self.app)
