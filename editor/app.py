# -*- coding: utf-8 -*-
"""Janela do editor (tkinter). Abrir por "Abrir Editor PES.bat"."""
import os
import threading
import traceback
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from . import config as configuracao
from .config import PASTA, Config
from .formato import ATRIBUTOS, GRUPOS_TELA, MAX_ATRIB, MIN_ATRIB, POSICOES, POSICOES_PT
from .gravacao import ErroGravacao, ferramentas_faltando, processos_abertos, texto_antivirus
from .overall import ESTILO_ATRIB, arredondar, historico
from .sessao import Sessao, normalizar
from .tela_ligacoes import TelaLigacoes
from .tela_transferencias import TelaTransferencias
from .tela_liga_base import TelaLigaBase
from .tela_configuracao import TelaConfiguracao
from . import atualizar

VERDE, VERMELHO, AZUL, CINZA, AMARELO = "#1a7f37", "#c62828", "#1f6feb", "#6b7280", "#fff4cc"
LIMITE_LISTA = 300


def delta_txt(d):
    return "" if d == 0 else f"{d:+d}"


class Aguarde(tk.Toplevel):
    """Janelinha modal com barra de progresso enquanto algo roda em segundo plano."""

    def __init__(self, pai, texto):
        super().__init__(pai)
        self.title("Aguarde")
        self.resizable(False, False)
        self.transient(pai)
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        f = ttk.Frame(self, padding=20)
        f.pack()
        ttk.Label(f, text=texto).pack(anchor="w")
        pb = ttk.Progressbar(f, mode="indeterminate", length=320)
        pb.pack(pady=(10, 0))
        pb.start(12)
        self.update_idletasks()
        x = pai.winfo_rootx() + (pai.winfo_width() - self.winfo_width()) // 2
        y = pai.winfo_rooty() + (pai.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()


class Rolavel(ttk.Frame):
    """Frame com barra de rolagem vertical (o conteúdo fica em .interno)."""

    def __init__(self, pai):
        super().__init__(pai)
        fundo = ttk.Style(self).lookup("TFrame", "background") or "#f0f0f0"
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=fundo)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.interno = ttk.Frame(self.canvas, padding=(14, 10, 14, 10))
        janela = self.canvas.create_window(0, 0, window=self.interno, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.interno.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(janela, width=e.width))
        self.bind_all("<MouseWheel>", self._roda, add="+")

    def _roda(self, ev):
        w = self.winfo_containing(ev.x_root, ev.y_root)
        while w is not None and w is not self:
            w = w.master
        if w is self and self.interno.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if ev.delta > 0 else 1, "units")


class AjusteTime(tk.Toplevel):
    """Ajusta o elenco inteiro: o usuário digita o overall visto no jogo; o alvo vem do site."""

    def __init__(self, app, tid=None, pids=None, titulo=None, preencher=True):
        """Um time (tid) ou uma lista de jogadores (pids). preencher = o "vi no jogo" já vem com a estimativa."""
        super().__init__(app)
        self.app, self.s, self.tid = app, app.sessao, tid
        nome_time = self.s.times.get(tid, str(tid)) if tid is not None else (titulo or "Todos os ligados ao site")
        self.title(f"Ajustar {nome_time} pelo site")
        self.geometry(f"940x{min(900, app.winfo_height() - 40)}+{app.winfo_rootx() + 60}+{app.winfo_rooty() + 20}")
        self.transient(app)

        topo = ttk.Frame(self, padding=(16, 12, 16, 4))
        topo.pack(fill="x")
        ttk.Label(topo, text=f"{nome_time}: do jogo para o site", style="Nome.TLabel").pack(anchor="w")
        ttk.Label(topo, style="Sub.TLabel", wraplength=760, justify="left", text=(
            "Digite o overall que aparece no jogo (Enter ou ↓ vai para o próximo). O alvo é o overall do site. "
            "Quem ficar em branco não é mexido. O ajuste parte dos atributos gravados e substitui alterações "
            "manuais não gravadas desses jogadores." + (
                "\nAqui o “vi no jogo” já vem com o esperado (observação sua ou fórmula). Troque pelo valor real "
                "quando souber; só o que você digitar vira observação." if pids is not None and preencher else "") + (
                "\nQuem bater com o site sai da lista “A conferir”." if not preencher else ""))
                  ).pack(anchor="w", pady=(2, 0))

        rol = Rolavel(self)
        rol.pack(fill="both", expand=True)
        g = rol.interno
        cab = [("Nº", 4), ("Jogador", 24), ("Pos", 5), ("Esperado", 9), ("Vi no jogo", 10), ("Site", 6),
               ("Resultado", 30)]
        for c, (t, w) in enumerate(cab):
            ttk.Label(g, text=t, width=w, font=("Segoe UI Semibold", 9),
                      anchor="w" if c in (1, 6) else "center").grid(row=0, column=c, padx=3, pady=(0, 4))
        self.linhas = []   # (pid, var_visto, lbl_resultado)
        self.entradas = []
        self.preenchido = {}   # pid -> valor da fórmula posto no campo (não é observação)
        linhas = self.s.elenco(tid) if tid is not None else [(self.s.jogadores[p], "") for p in pids]
        for r, (j, num) in enumerate(linhas, start=1):
            alvo = self.s.alvo_site(j.id)
            cal = self.s.overall_calibrado(j.id)
            esperado = arredondar(cal) if cal is not None else arredondar(self.s.formula.conta(j.atributos, j.pos, j.pe))
            ttk.Label(g, text=num, anchor="center", width=4).grid(row=r, column=0)
            ttk.Label(g, text=j.nome, width=24).grid(row=r, column=1, sticky="w", padx=3)
            ttk.Label(g, text=j.pos_pt, anchor="center", width=5).grid(row=r, column=2)
            ttk.Label(g, text=f"{esperado}" + ("" if cal is not None else " (fórm.)"), style="Sub.TLabel",
                      anchor="center", width=9).grid(row=r, column=3)
            var = tk.StringVar()
            if pids is not None and preencher:
                var.set(str(esperado))
                self.preenchido[j.id] = str(esperado)   # estimativa, não observação
            e = ttk.Entry(g, textvariable=var, width=6, justify="center", font=("Segoe UI", 11))
            e.grid(row=r, column=4, pady=1)
            ttk.Label(g, text="—" if alvo is None else str(alvo), anchor="center", width=6,
                      font=("Segoe UI Semibold", 10)).grid(row=r, column=5)
            res = ttk.Label(g, text="" if alvo is not None else "sem alvo no site (só registra o visto)",
                            style="Sub.TLabel" if alvo is None else "TLabel", width=40)
            res.grid(row=r, column=6, sticky="w", padx=3)
            self.linhas.append((j.id, var, res))
            self.entradas.append(e)
        for k, e in enumerate(self.entradas):
            for tecla, passo in (("<Return>", 1), ("<Down>", 1), ("<Up>", -1)):
                e.bind(tecla, lambda ev, k=k, p=passo: self._pular(k + p))

        fora = self.s.site_fora_do_elenco(tid) if tid is not None else []
        if fora:
            ttk.Label(g, style="Sub.TLabel", wraplength=740, justify="left", text=(
                "No site, mas fora deste elenco no jogo (transferências são o próximo passo): " +
                ", ".join(f"{a.nome} ({a.overall})" for a in fora))).grid(
                row=len(self.linhas) + 1, column=0, columnspan=7, sticky="w", pady=(10, 0))

        base = ttk.Frame(self, padding=(16, 8, 16, 12))
        base.pack(fill="x")
        self.lbl_resumo = ttk.Label(base, wraplength=880, justify="left")
        self.lbl_resumo.pack(fill="x", pady=(0, 6))
        self.var_abaixo = tk.BooleanVar(value=False)
        ttk.Checkbutton(base, text="permitir baixar abaixo do original (para quem está acima do site)",
                        variable=self.var_abaixo).pack(side="left")
        ttk.Button(base, text="Fechar", command=self.destroy).pack(side="right")
        ttk.Button(base, text="Calcular ajustes", command=self.calcular).pack(side="right", padx=8)
        if self.entradas:
            self.after(100, self.entradas[0].focus_set)

    def _pular(self, k):
        if 0 <= k < len(self.entradas):
            self.entradas[k].focus_set()
            self.entradas[k].select_range(0, "end")
        return "break"

    def calcular(self):
        s = self.s
        vistos = []
        for pid, var, res in self.linhas:
            txt = var.get().strip()
            if not txt:
                continue
            if not txt.isdigit() or not 40 <= int(txt) <= 99:
                messagebox.showwarning("Ajustar", f"Valor inválido para {s.jogadores[pid].nome}: {txt}", parent=self)
                return
            vistos.append((pid, int(txt), res, self.preenchido.get(pid) != txt))
        if not vistos:
            messagebox.showinfo("Ajustar", "Digite o overall visto no jogo de pelo menos um jogador.", parent=self)
            return
        mexidos = 0
        for pid, visto, res, real in vistos:
            j = s.jogadores[pid]
            alvo = s.alvo_site(pid)
            if alvo is None or alvo == visto:
                if real:
                    s.registrar_observacao(pid, visto)
                s.descartar(pid)
                res.config(text="já está no alvo" if alvo == visto else "visto registrado", foreground=VERDE)
                continue
            r = s.ajustar(pid, visto, alvo, self.var_abaixo.get(), registrar=real)
            n = len(r.mudancas(j.atributos))
            mexidos += bool(n)
            txt = f"{visto} → ~{arredondar(r.estimado)} ({n} atributo{'s' if n != 1 else ''})"
            if r.avisos:
                txt += (" — acima do site e sem subida para desfazer" if alvo < visto and not self.var_abaixo.get()
                        else " — não alcança o alvo")
            res.config(text=txt, foreground="" if r.alcancou else VERMELHO)
        # como a fórmula foi nestes jogadores (visto x fórmula com os atributos que o jogo usou)
        erros = [visto - f for _, visto, f in s.erro_formula({pid for pid, _, _, real in vistos if real})]
        texto = f"{mexidos} jogador(es) com atributos alterados (pendentes — feche e clique em “Gravar alterações”)."
        if erros:
            texto += (f" Fórmula nos {len(erros)} com overall visto: erro médio "
                      f"{sum(abs(e) for e in erros) / len(erros):.1f}, o jogo mostra em média "
                      f"{sum(erros) / len(erros):+.1f} em relação à fórmula.")
        self.lbl_resumo.config(text=texto)
        self.app._depois_de_ajuste_em_lote()


class AdicionarSite(tk.Toplevel):
    """Confere nome/posição/idade/overall e cria o jogador no site (com a ligação ao PES)."""

    def __init__(self, app, pid):
        super().__init__(app)
        from .ligacoes import POS_SITE
        self.app, self.s, self.pid = app, app.sessao, pid
        j = self.s.jogadores[pid]
        self.title(f"Adicionar {j.nome} ao site")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        f = ttk.Frame(self, padding=16)
        f.pack()
        ttk.Label(f, text=f"{j.nome} — PES {pid} · {j.pos_pt} · {self.s.clube(pid) or 'sem clube'}",
                  font=("Segoe UI Semibold", 11)).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        self.var_nome = tk.StringVar(value=j.nome)
        self.nomes_pos = self.s.POSICOES_SITE
        self.var_pos = tk.StringVar(value=self.nomes_pos.get(POS_SITE[j.pos] if j.pos < len(POS_SITE) else 1, ""))
        liga = self.s.idade_da_liga
        if liga is None:
            try:
                liga = self.s.buscar_idade_da_liga()
            except Exception:  # noqa: BLE001
                liga = None
        anos = liga["anosASomar"] if liga else 0
        self.var_idade = tk.StringVar(value=str(j.idade + anos))
        self.var_ovr = tk.StringVar(value=str(arredondar(self.s.esperado(pid))))
        campos = [("Nome no site", ttk.Entry(f, textvariable=self.var_nome, width=30)),
                  ("Posição", ttk.Combobox(f, textvariable=self.var_pos, values=list(self.nomes_pos.values()),
                                           state="readonly", width=27)),
                  ("Idade", ttk.Spinbox(f, from_=14, to=55, textvariable=self.var_idade, width=6)),
                  ("Overall", ttk.Spinbox(f, from_=40, to=99, textvariable=self.var_ovr, width=6))]
        for r, (rot, w) in enumerate(campos, start=1):
            ttk.Label(f, text=rot).grid(row=r, column=0, sticky="w", padx=(0, 10), pady=3)
            w.grid(row=r, column=1, sticky="w", pady=3)
        if liga:
            dica = (f"no jogo: {j.idade}; +{anos} para a idade da liga ({liga['temporadaDasIdades']})"
                    if anos else f"no jogo: {j.idade} (já é a idade da liga)")
            ttk.Label(f, text=dica, style="Sub.TLabel").grid(row=3, column=1, sticky="w", padx=(70, 0))
        else:
            ttk.Label(f, text=f"no jogo: {j.idade} — não consegui ler do site quantos anos somar; ajuste à mão",
                      foreground="#b00").grid(row=3, column=1, sticky="w", padx=(70, 0))
        ttk.Label(f, style="Sub.TLabel", wraplength=380, justify="left", text=(
            "O overall vem do que o jogo deve mostrar (visto ou fórmula). O jogador entra no site como disponível "
            "e fica ligado a este jogador do PES. A idade vai para o site e para o jogo (grave depois em "
            "“Gravar alterações”).")).grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 8))
        b = ttk.Frame(f)
        b.grid(row=6, column=0, columnspan=2, sticky="e")
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="right")
        self.btn = ttk.Button(b, text="Adicionar ao site", command=self.confirmar)
        self.btn.pack(side="right", padx=6)

    def confirmar(self):
        nome = self.var_nome.get().strip()
        pos = next((k for k, v in self.nomes_pos.items() if v == self.var_pos.get()), None)
        try:
            idade, ovr = int(self.var_idade.get()), int(self.var_ovr.get())
        except ValueError:
            messagebox.showwarning("Adicionar", "Idade e overall precisam ser números.", parent=self)
            return
        if len(nome) < 2 or pos is None or not 14 <= idade <= 55 or not 40 <= ovr <= 99:
            messagebox.showwarning("Adicionar", "Confira nome, posição, idade (14-55) e overall (40-99).", parent=self)
            return
        if not messagebox.askyesno("Adicionar ao site", f"Criar no site:\n\n{nome} — {self.var_pos.get()}, "
                                                        f"{idade} anos, overall {ovr}?", parent=self):
            return
        self.btn.config(state="disabled", text="Enviando…")
        res = {}

        def rodar():
            try:
                res["ok"] = self.s.colocar_no_site(self.pid, nome, idade, ovr, pos)
            except Exception as e:  # noqa: BLE001
                res["erro"] = e

        th = threading.Thread(target=rodar, daemon=True)
        th.start()

        def esperar():
            if th.is_alive():
                self.after(200, esperar)
                return
            if "erro" in res:
                self.btn.config(state="normal", text="Adicionar ao site")
                messagebox.showerror("Site", f"Não consegui criar no site:\n{res['erro']}", parent=self)
                return
            sid, enviada = res["ok"]
            idade_pendente = "idade" in self.s.campos_pendentes.get(self.pid, {})
            messagebox.showinfo("Site", f"{nome} criado no site (#{sid}) e ligado ao PES {self.pid}." + (
                f"\n\nA idade {idade} ficou pendente para o jogo: clique em “Gravar alterações”." if idade_pendente else "") + (
                "" if enviada else "\n\nA ligação com o PES ficou confirmada no editor; ela vai para o site no "
                                   "“Enviar ligações confirmadas ao site…” quando a parte do PES estiver publicada."),
                parent=self)
            self.destroy()
            self.app._depois_de_ajuste_em_lote()

        esperar()


class App(tk.Tk):
    def __init__(self, cfg=None):
        super().__init__()
        self.title(f"Editor PES 2021 — versão {atualizar.versao_local()}")
        self.geometry("1360x860")
        self.minsize(1100, 700)
        try:
            self.state("zoomed")
        except tk.TclError:
            pass
        cfg = cfg or Config()
        self._conferir_caminhos(cfg)
        self.sessao = Sessao(cfg)
        self.carregado = False
        self.pid = None
        self.modo = None            # ("busca", texto) ou ("time", tid)
        self._preenchendo = False
        self._busca_agendada = None
        self._jogo_aberto = []
        self._gravar_ao_fechar = False
        self._estilos()
        self._montar()
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind_all("<Control-f>", lambda e: (self.ent_busca.focus_set(), self.ent_busca.select_range(0, "end")))
        self.bind_all("<Control-s>", lambda e: self.gravar())
        self.report_callback_exception = self._erro_inesperado
        self.after(100, self.recarregar)
        self.after(500, self._vigiar_jogo)
        self.after(1500, self._procurar_atualizacao)
        self.after(1200, self._pedir_token_se_faltar)

    # ================================================================ caminhos deste PC

    def _conferir_caminhos(self, cfg):
        """Save, pasta do PES e PES2021 Player Data Editor: o que não existir neste PC, pergunta e grava no
        caminhos.ini (vale das próximas vezes, e também para o aplicar_escalacoes.py do Auto_PES21)."""
        if not os.path.isfile(cfg.save):
            messagebox.showinfo(
                "Onde está o save do PES?",
                "Não achei o save do PES 2021 (o arquivo EDIT00000000).\n\nEle fica em Documentos\\KONAMI\\"
                "eFootball PES 2021 SEASON UPDATE\\<um número>\\save. Escolha esse arquivo na próxima janela.",
                parent=self)
            caminho = filedialog.askopenfilename(
                parent=self, title="Escolha o save do PES 2021 (EDIT00000000)",
                initialdir=configuracao.pasta_documentos(),
                filetypes=[("Save do PES 2021", "EDIT00000000"), ("Todos os arquivos", "*.*")])
            if caminho:
                cfg.save = os.path.normpath(caminho)
                configuracao.salvar_caminho("save", cfg.save)
        if not os.path.isfile(cfg.banco):
            messagebox.showinfo(
                "Onde está o PES?",
                "Não achei a pasta do PES 2021 com o patch \"PES 2009 Remake\".\n\n"
                "Escolha a pasta onde está o PES2021.exe na próxima janela.", parent=self)
            pasta = filedialog.askdirectory(parent=self, title="Escolha a pasta do PES 2021 (a do PES2021.exe)")
            if pasta:
                banco = os.path.join(os.path.normpath(pasta), configuracao.BANCO_NO_PATCH)
                if os.path.isfile(banco):
                    cfg.banco = banco
                    configuracao.salvar_caminho("pasta_pes", os.path.normpath(pasta))
                else:
                    messagebox.showwarning("Pasta do PES", f"Nessa pasta não está o patch:\n{banco}", parent=self)
        if not os.path.isfile(os.path.join(cfg.lib, "decrypter21.exe")):
            messagebox.showinfo(
                "Onde está o PES2021 Player Data Editor?",
                "Não achei o PES2021 Player Data Editor (o editor usa o decrypter21.exe e o encrypter21.exe dele "
                "para abrir e gravar o save).\n\nEscolha a pasta dele (a que tem o \"PES2021 Player Data "
                "Editor.exe\") na próxima janela.", parent=self)
            pasta = filedialog.askdirectory(parent=self, title="Escolha a pasta do PES2021 Player Data Editor")
            if pasta:
                lib = os.path.join(os.path.normpath(pasta), "Data", "Lib")
                if os.path.isfile(os.path.join(lib, "decrypter21.exe")):
                    cfg.lib = lib
                    configuracao.salvar_caminho("pasta_player_data_editor", os.path.normpath(pasta))
                else:
                    messagebox.showwarning("Player Data Editor", f"Nessa pasta não está o decrypter21.exe:\n{lib}",
                                           parent=self)
        # pasta certa, mas o antivírus levou um dos dois (o encrypter21.exe costuma cair na quarentena)
        faltam = ferramentas_faltando(cfg)
        if len(faltam) == 1:
            messagebox.showwarning("Antivírus", texto_antivirus(faltam[0], sumiu=True, ao_abrir=True), parent=self)

    # ================================================================ aparência

    def _estilos(self):
        st = ttk.Style(self)
        if "vista" in st.theme_names():
            st.theme_use("vista")
        for nome in ("TkDefaultFont", "TkTextFont", "TkHeadingFont"):
            tkfont.nametofont(nome).configure(family="Segoe UI", size=10)
        st.configure("Titulo.TLabel", font=("Segoe UI Semibold", 15))
        st.configure("Nome.TLabel", font=("Segoe UI Semibold", 20))
        st.configure("Sub.TLabel", foreground=CINZA)
        st.configure("Grande.TLabel", font=("Segoe UI Semibold", 34))
        st.configure("Secao.TLabelframe.Label", font=("Segoe UI Semibold", 10))
        st.configure("Treeview", rowheight=24)
        st.configure("Treeview.Heading", font=("Segoe UI Semibold", 9))
        st.configure("Pos.TLabel", anchor="center", justify="center", padding=(6, 3))
        st.configure("PosAtual.TLabel", anchor="center", justify="center", padding=(6, 3),
                     font=("Segoe UI Semibold", 10), foreground=AZUL)

    # ================================================================ montagem

    def _montar(self):
        topo = ttk.Frame(self, padding=(14, 10))
        topo.pack(fill="x")
        # Modo restrito (outro PC, ver config.ler_modo): só escalações, transferências, recarregar e gravar.
        self.completo = self.sessao.cfg.completo
        ttk.Label(topo, text="Editor PES 2021", style="Titulo.TLabel").pack(side="left")
        if not self.completo:
            ttk.Label(topo, text="modo restrito", style="Sub.TLabel").pack(side="left", padx=(8, 0))
        # empacotado DEPOIS dos botões: em tela estreita quem encolhe é o resumo, não os botões
        self.lbl_resumo = ttk.Label(topo, text="carregando…", style="Sub.TLabel")
        self.btn_gravar = ttk.Button(topo, text="Gravar alterações", command=self.gravar, state="disabled")
        self.btn_gravar.pack(side="right")
        ttk.Button(topo, text="Recarregar", command=self.recarregar).pack(side="right", padx=8)
        ttk.Button(topo, text="Configurar…", command=lambda: TelaConfiguracao(self)).pack(side="right", padx=(0, 8))
        if self.completo:
            ttk.Button(topo, text="Ligações com o site…", command=self.abrir_ligacoes).pack(side="right")
        ttk.Button(topo, text="Conferir transferências…", command=self.conferir_transferencias).pack(
            side="right", padx=(0, 8))
        if self.completo:
            ttk.Button(topo, text="Liga de base…", command=self.liga_base).pack(side="right", padx=(0, 8))
        ttk.Button(topo, text="Escalações do site…", command=self.escalacoes_do_site).pack(side="right", padx=(0, 8))
        if self.completo:
            ttk.Button(topo, text="Enviar atributos ao site…", command=self.enviar_atributos_ao_site).pack(
                side="right", padx=(0, 8))
            ttk.Button(topo, text="Enviar camisas ao site…", command=self.enviar_camisas_ao_site).pack(
                side="right", padx=(0, 8))
            ttk.Button(topo, text="Ajustar todos pelo site…", command=self.ajustar_todos).pack(side="right", padx=8)
        self.lbl_jogo = tk.Label(topo, text="", padx=10, pady=3, font=("Segoe UI Semibold", 9))
        self.lbl_jogo.pack(side="right", padx=8)
        self.lbl_resumo.pack(side="left", padx=14)
        # Faixa verde de largura inteira quando há versão nova (ver _procurar_atualizacao): fora da linha dos
        # botões para aparecer em qualquer tela (num notebook de 1366 px o botão no topo ficava sem espaço).
        self.faixa = tk.Frame(self, bg="#dcfce7", padx=14, pady=6)
        self.lbl_faixa = tk.Label(self.faixa, bg="#dcfce7", fg="#14532d", font=("Segoe UI Semibold", 10))
        self.lbl_faixa.pack(side="left")
        self.btn_atualizar = ttk.Button(self.faixa, text="Atualizar agora", command=self._atualizar)
        self.btn_atualizar.pack(side="left", padx=12)
        self._topo = topo
        ttk.Separator(self).pack(fill="x")

        corpo = ttk.PanedWindow(self, orient="horizontal")
        corpo.pack(fill="both", expand=True)
        esq = ttk.Frame(corpo, padding=(14, 10, 8, 10))
        self.dir = ttk.Frame(corpo)
        corpo.add(esq, weight=4)
        if self.completo:   # restrito: sem o painel de editar jogador (atributos, ajuste, adicionar ao site)
            corpo.add(self.dir, weight=6)
        self._montar_lista(esq)
        self._montar_detalhe(self.dir)
        if not self.completo:
            self.btn_time_site.grid_remove()
            self.btn_conferir.grid_remove()
        self.after(300, lambda: corpo.sashpos(0, max(600, int(self.winfo_width() * 0.44))))

    def _montar_lista(self, esq):
        esq.columnconfigure(0, weight=1)
        esq.rowconfigure(5, weight=1)
        ttk.Label(esq, text="Buscar jogador (nome ou ID)").grid(row=0, column=0, sticky="w")
        self.var_busca = tk.StringVar()
        self.ent_busca = ttk.Entry(esq, textvariable=self.var_busca, font=("Segoe UI", 11))
        self.ent_busca.grid(row=1, column=0, sticky="ew", pady=(2, 8))
        self.var_busca.trace_add("write", lambda *_: self._agendar_busca())

        ttk.Label(esq, text="…ou ver o elenco de um time (digite para filtrar)").grid(row=2, column=0, sticky="w")
        linha_time = ttk.Frame(esq)
        linha_time.grid(row=3, column=0, sticky="ew", pady=(2, 8))
        linha_time.columnconfigure(0, weight=1)
        self.cb_time = ttk.Combobox(linha_time, height=30, font=("Segoe UI", 11))
        self.cb_time.grid(row=0, column=0, sticky="ew")
        self.btn_time_site = ttk.Button(linha_time, text="Conferir time no jogo…", state="disabled",
                                        command=self.ajustar_time)
        self.btn_time_site.grid(row=0, column=1, padx=(8, 0))
        self.btn_conferir = ttk.Button(linha_time, text="A conferir", command=self.mostrar_a_conferir)
        self.btn_conferir.grid(row=0, column=2, padx=(8, 0))
        self.cb_time.bind("<<ComboboxSelected>>", lambda e: self._time_escolhido())
        self.cb_time.bind("<Return>", lambda e: self._time_escolhido())
        self.cb_time.bind("<KeyRelease>", self._filtrar_times)

        # listas do site + filtros
        filtros = ttk.Frame(esq)
        filtros.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(filtros, text="No site", command=lambda: self.mostrar_lista("site")).pack(side="left")
        ttk.Button(filtros, text="Fora do site", command=lambda: self.mostrar_lista("fora")).pack(side="left", padx=(6, 12))
        ttk.Label(filtros, text="Pos").pack(side="left")
        self.var_f_pos = tk.StringVar(value="todas")
        cb = ttk.Combobox(filtros, textvariable=self.var_f_pos, values=["todas"] + POSICOES_PT, state="readonly", width=6)
        cb.pack(side="left", padx=(3, 8))
        cb.bind("<<ComboboxSelected>>", lambda e: self._filtro_mudou())
        self.var_f_min, self.var_f_max, self.var_f_idade = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for rot, var in (("Ovr de", self.var_f_min), ("até", self.var_f_max), ("Idade até", self.var_f_idade)):
            ttk.Label(filtros, text=rot).pack(side="left")
            e = ttk.Entry(filtros, textvariable=var, width=4, justify="center")
            e.pack(side="left", padx=(3, 8))
            var.trace_add("write", lambda *_: self._filtro_mudou())
        self.var_f_semtime = tk.BooleanVar(value=False)
        self.chk_semtime = ttk.Checkbutton(filtros, text="sem time", variable=self.var_f_semtime,
                                           command=self._filtro_mudou)
        self.chk_semtime.pack(side="left")
        self.var_f_errados = tk.BooleanVar(value=False)
        self.chk_errados = ttk.Checkbutton(filtros, text="errados ou não vistos", variable=self.var_f_errados,
                                           command=self._filtro_mudou)
        self.chk_errados.pack(side="left", padx=(6, 0))
        self.var_f_clube = tk.BooleanVar(value=True)
        self.chk_clube = ttk.Checkbutton(filtros, text="com clube", variable=self.var_f_clube,
                                         command=self._filtro_mudou)

        quadro = ttk.Frame(esq)
        quadro.grid(row=5, column=0, sticky="nsew")
        quadro.columnconfigure(0, weight=1)
        quadro.rowconfigure(0, weight=1)
        colunas = [("num", "Nº", 30, "center"), ("id", "ID", 58, "e"), ("nome", "Nome", 180, "w"),
                   ("pos", "Pos", 38, "center"), ("idade", "Idade", 40, "center"),
                   ("est", "Estimado", 60, "center"), ("jogo", "No jogo", 56, "center"),
                   ("site", "Site", 44, "center"), ("dif", "Dif.", 40, "center"),
                   ("time", "Time", 104, "w"), ("ficha", "Ficha", 44, "center")]
        self.tree = ttk.Treeview(quadro, columns=[c[0] for c in colunas], show="headings", selectmode="browse")
        for cid, titulo, larg, anc in colunas:
            self.tree.heading(cid, text=titulo, command=lambda c=cid: self._ordenar(c))
            self.tree.column(cid, width=larg, anchor=anc, stretch=cid in ("nome", "time"))
        self.tree.tag_configure("pendente", background=AMARELO)
        self.tree.tag_configure("difere", foreground=VERMELHO)
        self.tree.tag_configure("difere_est", foreground="#b45309")
        sb = ttk.Scrollbar(quadro, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._linha_escolhida())
        self.lbl_contagem = ttk.Label(esq, text="", style="Sub.TLabel")
        self.lbl_contagem.grid(row=6, column=0, sticky="w", pady=(6, 0))
        self._ordem = (None, False)

    def _montar_detalhe(self, d):
        self.vazio = ttk.Label(d, text="Busque um jogador ou escolha um time à esquerda.", style="Sub.TLabel",
                               font=("Segoe UI", 12))
        self.vazio.pack(pady=80)
        self.rolavel = Rolavel(d)
        self.det = self.rolavel.interno
        self.det.bind("<Configure>", self._ajustar_quebras, add="+")

        cab = ttk.Frame(self.det)
        cab.pack(fill="x")
        self.lbl_nome = ttk.Label(cab, style="Nome.TLabel")
        self.lbl_nome.pack(side="left")
        ttk.Button(cab, text="Voltar aos originais", command=self.restaurar_original).pack(side="right")
        self.btn_add_site = ttk.Button(cab, text="Adicionar ao site…", command=self.adicionar_ao_site)
        self.btn_add_site.pack(side="right", padx=(0, 6))
        ttk.Button(cab, text="Desfazer alterações", command=self.descartar).pack(side="right", padx=6)
        self.lbl_info = ttk.Label(self.det, style="Sub.TLabel")
        self.lbl_info.pack(anchor="w", fill="x")
        self.lbl_times = ttk.Label(self.det, style="Sub.TLabel")
        self.lbl_times.pack(anchor="w", fill="x", pady=(0, 8))

        # --- overall
        cards = ttk.Frame(self.det)
        cards.pack(fill="x")
        c1 = ttk.Frame(cards)
        c1.pack(side="left", padx=(0, 30))
        self.lbl_ovr = ttk.Label(c1, text="—", style="Grande.TLabel", foreground=AZUL)
        self.lbl_ovr.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 10))
        ttk.Label(c1, text="Estimado (fórmula)").grid(row=0, column=1, sticky="sw")
        self.lbl_ovr_sub = ttk.Label(c1, style="Sub.TLabel")
        self.lbl_ovr_sub.grid(row=1, column=1, sticky="nw")
        c2 = ttk.Frame(cards)
        c2.pack(side="left")
        self.lbl_cal = ttk.Label(c2, text="—", style="Grande.TLabel", foreground=VERDE)
        self.lbl_cal.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 10))
        ttk.Label(c2, text="Esperado no jogo").grid(row=0, column=1, sticky="sw")
        self.lbl_cal_sub = ttk.Label(c2, style="Sub.TLabel")
        self.lbl_cal_sub.grid(row=1, column=1, sticky="nw")

        # --- ajuste por observação (função principal)
        aj = ttk.LabelFrame(self.det, text="Ajustar pelo overall do jogo", padding=(12, 8),
                            style="Secao.TLabelframe")
        aj.pack(fill="x", pady=(10, 0))
        linha = ttk.Frame(aj)
        linha.pack(fill="x")
        ttk.Label(linha, text="Vi no jogo (opcional):").pack(side="left")
        self.var_visto = tk.StringVar()
        e1 = ttk.Entry(linha, textvariable=self.var_visto, width=5, justify="center", font=("Segoe UI", 12))
        e1.pack(side="left", padx=(4, 14))
        ttk.Label(linha, text="Quero:").pack(side="left")
        self.var_alvo = tk.StringVar()
        e2 = ttk.Entry(linha, textvariable=self.var_alvo, width=5, justify="center", font=("Segoe UI", 12))
        e2.pack(side="left", padx=(4, 4))
        self.lbl_alvo_site = ttk.Label(linha, style="Sub.TLabel")
        self.lbl_alvo_site.pack(side="left", padx=(0, 14))
        for e in (e1, e2):
            e.bind("<Return>", lambda ev: self.ajustar())
        ttk.Button(linha, text="Ajustar", command=self.ajustar).pack(side="left")
        self.var_abaixo = tk.BooleanVar(value=False)
        ttk.Checkbutton(aj, text="permitir baixar abaixo do original", variable=self.var_abaixo).pack(
            anchor="w", pady=(6, 0))
        self.lbl_regra = ttk.Label(aj, style="Sub.TLabel", justify="left")
        self.lbl_regra.pack(anchor="w", fill="x", pady=(4, 0))
        self.lbl_result = ttk.Label(aj, justify="left")
        self.lbl_result.pack(anchor="w", fill="x", pady=(4, 0))

        # --- overall por posição
        fpos = ttk.Frame(self.det)
        fpos.pack(fill="x", pady=(10, 4))
        ttk.Label(fpos, text="Por posição:", style="Sub.TLabel").pack(side="left", padx=(0, 4))
        self.lbl_pos = []
        for k in range(len(POSICOES)):
            lb = ttk.Label(fpos, style="Pos.TLabel", width=4)
            lb.pack(side="left")
            self.lbl_pos.append(lb)

        # --- atributos
        fat = ttk.Frame(self.det)
        fat.pack(fill="x")
        fat.columnconfigure(0, weight=1)
        fat.columnconfigure(1, weight=1)
        self.vars, self.spins, self.lbl_delta, self.barras, self.lbl_attr = [], [], [], [], []
        lugares = {"Ataque": (0, 0, 1), "Defesa": (1, 0, 1), "Físico": (0, 1, 1), "Goleiro": (1, 1, 1)}
        caixas = {}
        for nome, (lin, col, span) in lugares.items():
            lf = ttk.LabelFrame(fat, text=nome, padding=(10, 2), style="Secao.TLabelframe")
            lf.grid(row=lin, column=col, rowspan=span, sticky="nsew", padx=(0 if col == 0 else 8, 0), pady=3)
            caixas[nome] = lf
        for nome, faixa in GRUPOS_TELA:
            lf = caixas[nome]
            for r, i in enumerate(faixa):
                lb = ttk.Label(lf, text=ATRIBUTOS[i][1], width=21)
                lb.grid(row=r, column=0, sticky="w")
                var = tk.StringVar()
                sp = ttk.Spinbox(lf, from_=MIN_ATRIB, to=MAX_ATRIB, width=4, textvariable=var, justify="center",
                                 font=("Segoe UI", 10))
                sp.grid(row=r, column=1, pady=1)
                sp.bind("<MouseWheel>", lambda e, i=i: self._roda(i, e))
                sp.bind("<FocusOut>", lambda e, i=i: self._corrigir(i))
                var.trace_add("write", lambda *_, i=i: self._attr_mudou(i))
                dl = ttk.Label(lf, width=4, anchor="w")
                dl.grid(row=r, column=2, padx=(4, 4))
                cv = tk.Canvas(lf, width=48, height=8, highlightthickness=0, bg="#e5e7eb")
                cv.grid(row=r, column=3)
                self.vars.append(var)
                self.spins.append(sp)
                self.lbl_delta.append(dl)
                self.barras.append(cv)
                self.lbl_attr.append(lb)
        ttk.Label(self.det, text="Barra = peso do atributo no overall da posição.  ★ = atributo do estilo de jogo.  "
                                 "Roda do mouse sobre o número muda o valor.", style="Sub.TLabel").pack(
            anchor="w", pady=(2, 8))

    def _ajustar_quebras(self, ev):
        largura = max(300, ev.width - 70)
        for lb in (self.lbl_info, self.lbl_times, self.lbl_regra, self.lbl_result):
            lb.config(wraplength=largura)

    # ================================================================ carga / status

    def _em_segundo_plano(self, texto, trabalho, depois):
        dlg = Aguarde(self, texto)
        res = {}

        def rodar():
            try:
                res["ok"] = trabalho()
            except Exception as e:  # noqa: BLE001 - mostrado ao usuário
                res["erro"], res["tb"] = e, traceback.format_exc()

        th = threading.Thread(target=rodar, daemon=True)
        th.start()

        def esperar():
            if th.is_alive():
                self.after(100, esperar)
                return
            dlg.grab_release()
            dlg.destroy()
            if "erro" in res:
                if isinstance(res["erro"], ErroGravacao):
                    messagebox.showerror("Não gravei", str(res["erro"]), parent=self)
                else:
                    self._erro_inesperado(type(res["erro"]), res["erro"], None, res["tb"])
            else:
                depois(res["ok"])

        esperar()

    # ================================================================ atualização (release do GitHub)

    def _pedir_token_se_faltar(self):
        """Sem dados/site.json (o token): avisa e abre o Configurar…, onde é só colar."""
        from .site_api import ler_site_json
        if (ler_site_json(os.path.dirname(self.sessao.cfg.ligacoes)).get("token") or "").strip():
            return
        messagebox.showinfo("Token do site", "Falta o token do site (quem cuida do site passa para você).\n\n"
                            "Cole no campo \"Token do site\" da janela que vai abrir e clique em "
                            "\"Salvar e recarregar\".", parent=self)
        TelaConfiguracao(self)

    def _procurar_atualizacao(self):
        res = {}
        th = threading.Thread(target=lambda: res.update(info=atualizar.procurar()), daemon=True)
        th.start()

        def esperar():
            if th.is_alive():
                self.after(500, esperar)
                return
            info = res.get("info") or {}
            if info.get("nova"):
                self._info_atualizacao = info
                self.lbl_faixa.config(text=f"Versão nova do editor: {info['nova']} (você está na {info['local']}).")
                self.faixa.pack(fill="x", after=self._topo)

        esperar()

    def _atualizar(self):
        info = getattr(self, "_info_atualizacao", None) or {}
        if not info.get("pode_aplicar"):
            messagebox.showinfo("Atualizar", info.get("motivo") or "Não há versão nova.", parent=self)
            return
        texto = f"Versão {info['local']} → {info['nova']}."
        if info.get("notas"):
            texto += "\n\nO que mudou:\n" + info["notas"][:1500]
        if self.sessao.total_pendentes():
            texto += "\n\nAtenção: há alterações NÃO gravadas, e elas se perdem ao atualizar."
        if not messagebox.askyesno("Atualizar o editor", texto + "\n\nAtualizar agora? O editor fecha e abre de "
                                   "novo sozinho.", parent=self):
            return

        def depois(versao):
            messagebox.showinfo("Atualizado", f"Versão {versao} instalada. O editor vai abrir de novo.", parent=self)
            self._reabrir()

        self._em_segundo_plano("Baixando e instalando a versão nova…", lambda: atualizar.aplicar(info), depois)

    def _reabrir(self):
        import subprocess
        import sys
        exe = sys.executable
        if os.path.basename(exe).lower() == "python.exe" and os.path.isfile(exe[:-10] + "pythonw.exe"):
            exe = exe[:-10] + "pythonw.exe"
        subprocess.Popen([exe, os.path.join(PASTA, "EditorPES.pyw")], cwd=PASTA)
        self.destroy()

    def recarregar(self):
        if self.sessao.total_pendentes() and not messagebox.askyesno(
                "Recarregar", "Há alterações não gravadas. Recarregar descarta essas alterações. Continuar?"):
            return
        self._em_segundo_plano("Lendo o save e o banco do patch…", self.sessao.carregar, lambda _: self._carregou())

    def _carregou(self):
        s = self.sessao
        self.carregado = True
        self._mostrar_resumo()
        self._atualizar_botao_conferir()
        if not getattr(self, "_site_atualizado", False):
            self._site_atualizado = True
            self._atualizar_site()
        else:
            self._atualizar_site(baixar_lista=False)
        self._times = []
        vistos = {}
        for tid, nome in s.times_ordenados():
            rot = nome if nome not in vistos else f"{nome} ({tid})"
            vistos[nome] = True
            self._times.append((rot, tid))
        self._rotulo_time = {r: t for r, t in self._times}
        self.cb_time["values"] = [r for r, _ in self._times]
        self._atualizar_botao_gravar()
        self._refazer_lista()
        if self.pid in s.jogadores:
            self._preencher(self.pid)

    def _mostrar_resumo(self):
        s = self.sessao
        n_save = sum(j.fonte == "save" for j in s.jogadores.values())
        site = (s.ligacoes.cache.get("baixado_em") or "").replace("T", " ")[5:16]
        self.lbl_resumo.config(text=f"{len(s.jogadores):,} jogadores · {n_save:,} fichas editadas no save · "
                                    f"{len(s.elencos)} times".replace(",", ".") +
                                    (f" · overalls do site de {site}" if site else ""))

    def _atualizar_site(self, baixar_lista=True):
        """Baixa os overalls do site ao abrir (o site muda: venda rápida etc.). Sem internet, segue com a cópia.
        Também confirma no site o que já foi gravado no save e traz as evoluções da venda rápida."""
        self.lbl_resumo.config(text=self.lbl_resumo.cget("text") + " · atualizando site…")
        res = {}

        def rodar():
            s = self.sessao
            if baixar_lista:
                try:
                    res["ok"] = s.baixar_site()
                except Exception as e:  # noqa: BLE001 - sem internet/site fora: fica com a cópia anterior
                    res["erro"] = e
            if not self.completo:   # restrito: não sincroniza nada com o site nem traz evoluções/idades/camisas
                return
            try:
                s.sincronizar_site()
            except Exception as e:  # noqa: BLE001 - fica anotado em dados/evolucoes_site.json para a próxima
                res["erro_sinc"] = e
            try:
                res["evolucoes"] = s.buscar_evolucoes()
            except Exception as e:  # noqa: BLE001
                res["erro_evo"] = e
            try:
                s.buscar_idade_da_liga()
            except Exception:  # noqa: BLE001 - o "Adicionar ao site" tenta de novo e avisa se não der
                pass
            try:
                res["aposentados"] = s.buscar_aposentados()
            except Exception:  # noqa: BLE001 - site sem a parte de aposentadoria: segue sem
                res["aposentados"] = []
            try:
                res["elencos"] = s.buscar_elencos_do_site()
            except Exception:  # noqa: BLE001 - sem as camisas do site desta vez
                res["elencos"] = []

        th = threading.Thread(target=rodar, daemon=True)
        th.start()

        def esperar():
            if th.is_alive():
                self.after(300, esperar)
                return
            self._mostrar_resumo()
            if "erro" in res:
                self.lbl_resumo.config(text=self.lbl_resumo.cget("text") + " (não consegui atualizar o site)")
            if "erro_evo" in res:
                self.lbl_resumo.config(text=self.lbl_resumo.cget("text") + " (não consegui ver as evoluções do site)")
            if not self.completo:
                self._refazer_lista()
                return
            aplicadas, avisos = self.sessao.aplicar_evolucoes(res.get("evolucoes", []))
            if aplicadas:
                self.modo = ("evolucoes", None)
            idades, avisos_idade = self.sessao.aplicar_idades_do_site()
            saidas, avisos_apos = self.sessao.aplicar_aposentados(res.get("aposentados", []))
            camisas, avisos_cam = self.sessao.aplicar_camisas_do_site(res.get("elencos", []))
            self._refazer_lista()
            if self.pid is not None:
                self._preencher(self.pid)
            self._atualizar_botao_gravar()
            if aplicadas or avisos:
                self._avisar_evolucoes(aplicadas, avisos)
            if idades or avisos_idade:
                self._avisar_idades(idades, avisos_idade)
            if saidas or avisos_apos:
                self._avisar_aposentados(saidas, avisos_apos)
            if camisas or avisos_cam:
                self._avisar_camisas(camisas, avisos_cam)

        esperar()

    def _avisar_aposentados(self, saidas, avisos):
        linhas = [f"• {nome}: sai de {', '.join(times)}" for nome, times in saidas[:15]]
        if len(saidas) > 15:
            linhas.append(f"… e mais {len(saidas) - 15}")
        texto = ""
        if saidas:
            texto = (f"{len(saidas)} jogador(es) se aposentaram no site e ainda estão em clubes no jogo:\n\n" +
                     "\n".join(linhas) + "\n\nJá deixei a saída deles pronta (continuam nas seleções). Clique em "
                     "“Gravar alterações”. Se algum time ficar com poucos jogadores, a gravação avisa e não grava nada.")
        if avisos:
            texto += ("\n\n" if texto else "") + "Não consegui aplicar:\n" + "\n".join(avisos)
        messagebox.showinfo("Aposentados do site", texto, parent=self)

    def _avisar_camisas(self, camisas, avisos):
        linhas = [f"• {time}: {nome} {de if de else 'sem número'} → {para}" for time, nome, de, para in camisas[:20]]
        if len(camisas) > 20:
            linhas.append(f"… e mais {len(camisas) - 20}")
        texto = ""
        if camisas:
            texto = (f"Os técnicos mudaram {len(camisas)} camisa(s) no site:\n\n" + "\n".join(linhas) +
                     "\n\nJá deixei os números prontos (quem estava com um desses números no jogo ganha outro livre). "
                     "Clique em “Gravar alterações”.")
        if avisos:
            texto += ("\n\n" if texto else "") + "\n".join(avisos)
        messagebox.showinfo("Camisas do site", texto, parent=self)

    def enviar_camisas_ao_site(self):
        """Manda ao site os números das camisas que estão no jogo. O site só preenche quem ainda não tem número."""
        if not self.carregado:
            return
        if not messagebox.askyesno(
                "Enviar camisas ao site",
                "Mandar ao site os números das camisas que estão no jogo (save gravado)?\n\n"
                "Só entra quem ainda não tem número no site e só se o número estiver livre no time: o que os técnicos "
                "já escolheram na aba Camisas não muda. Jogador que no jogo está em outro clube fica sem número.",
                parent=self):
            return

        def depois(r):
            r = r or {}
            texto = f"{r.get('gravados', 0)} camisa(s) gravadas no site."
            if r.get("iguais"):
                texto += f"\n{r['iguais']} já estavam iguais."
            if r.get("jaTinham"):
                texto += f"\n{r['jaTinham']} já tinham outro número escolhido no site (não mexi)."
            if r.get("outroClube"):
                texto += (f"\n{r['outroClube']} estão em outro clube no jogo (transferência ainda não gravada): "
                          f"ficaram sem número.")
            conflitos = r.get("conflitos") or []
            if conflitos:
                texto += "\n\nNúmero já ocupado no time:\n" + "\n".join("• " + c for c in conflitos[:20])
                if len(conflitos) > 20:
                    texto += f"\n… e mais {len(conflitos) - 20}"
            messagebox.showinfo("Enviar camisas ao site", texto, parent=self)

        self._em_segundo_plano("Mandando as camisas do jogo ao site…", self.sessao.enviar_camisas_ao_site, depois)

    def _avisar_idades(self, idades, avisos):
        linhas = [f"• {nome}: {de} → {para}" for _, nome, de, para in idades[:15]]
        if len(idades) > 15:
            linhas.append(f"… e mais {len(idades) - 15}")
        texto = ""
        if idades:
            texto = (f"O site tem a idade diferente do jogo em {len(idades)} jogador(es):\n\n" + "\n".join(linhas) +
                     "\n\nJá deixei as idades do site prontas para gravar (o site manda na idade). "
                     "Clique em “Gravar alterações” para ir para o EDIT e o Player.bin.")
        if avisos:
            texto += ("\n\n" if texto else "") + "Não consegui aplicar:\n" + "\n".join(avisos)
        messagebox.showinfo("Idades do site", texto, parent=self)

    def _avisar_evolucoes(self, aplicadas, avisos):
        linhas = [f"• {e['nome']}: {e['motivo'].lower()}, overall {e['de']} → {e['para']} ("
                  + ", ".join(f"{n} {d:+d}" for n, d in e["mudancas"].items()) + ")" for e in aplicadas[:15]]
        if len(aplicadas) > 15:
            linhas.append(f"… e mais {len(aplicadas) - 15}")
        texto = ""
        if aplicadas:
            texto = (f"O site tem {len(aplicadas)} evolução(ões) de atributos para levar ao jogo:\n\n" + "\n".join(linhas) +
                     "\n\nJá deixei os atributos prontos (em amarelo, somados aos que o jogo tem). "
                     "Clique em “Gravar alterações” para ir para o EDIT; depois o site fica sabendo sozinho.")
        if avisos:
            texto += ("\n\n" if texto else "") + "Não consegui aplicar:\n" + "\n".join(avisos)
        messagebox.showinfo("Evoluções do site (treino e venda rápida)", texto, parent=self)

    def _vigiar_jogo(self):
        def checar():
            try:
                abertos = processos_abertos(self.sessao.cfg)
            except Exception:  # noqa: BLE001
                abertos = None
            self.after(0, lambda: self._mostrar_jogo(abertos))

        threading.Thread(target=checar, daemon=True).start()
        self.after(4000, self._vigiar_jogo)

    def _mostrar_jogo(self, abertos):
        self._jogo_aberto = abertos or []
        if abertos == [] and self._gravar_ao_fechar and self.sessao.total_pendentes():
            self._gravar_ao_fechar = False
            self._executar_gravacao(automatico=True)
        if abertos is None:
            self.lbl_jogo.config(text="não consegui checar o jogo", bg="#eee", fg=CINZA)
        elif abertos:
            self.lbl_jogo.config(text="● Aberto: " + ", ".join(abertos) + " — gravação bloqueada",
                                 bg="#fde8e8", fg=VERMELHO)
        else:
            self.lbl_jogo.config(text="● PES fechado — pode gravar", bg="#e6f4ea", fg=VERDE)

    # ================================================================ lista

    def _agendar_busca(self):
        if self._busca_agendada:
            self.after_cancel(self._busca_agendada)
        self._busca_agendada = self.after(250, self._buscar)

    def _buscar(self):
        self._busca_agendada = None
        texto = self.var_busca.get().strip()
        if texto:
            self.cb_time.set("")
            self.modo = ("busca", texto)
        elif self.modo and self.modo[0] == "busca":
            self.modo = None
        self._refazer_lista()

    def _filtrar_times(self, ev):
        if ev.keysym in ("Return", "Up", "Down", "Escape", "Tab"):
            return
        t = normalizar(self.cb_time.get().strip())
        self.cb_time["values"] = [r for r, _ in self._times if t in normalizar(r)] if t else \
            [r for r, _ in self._times]

    def _time_escolhido(self):
        if not self.carregado:
            return
        rot = self.cb_time.get().strip()
        tid = self._rotulo_time.get(rot)
        if tid is None:
            opcoes = self.cb_time["values"]
            if not opcoes:
                return
            rot = opcoes[0]
            tid = self._rotulo_time[rot]
            self.cb_time.set(rot)
        self.var_busca.set("")
        if self._busca_agendada:
            self.after_cancel(self._busca_agendada)
            self._busca_agendada = None
        self.modo = ("time", tid)
        self._refazer_lista()

    def _valores_linha(self, j, num=""):
        s = self.sessao
        cal = s.overall_calibrado(j.id)
        nome = ("✎ " if j.id in s.pendentes else "") + j.nome
        alvo = s.alvo_site(j.id)
        esperado = arredondar(cal if cal is not None else s.overall(j.id))
        dif = "" if alvo is None else ("ok" if alvo == esperado else f"{alvo - esperado:+d}")
        return (num, j.id, nome, j.pos_pt, j.idade, arredondar(s.overall(j.id)),
                "" if cal is None else arredondar(cal), "" if alvo is None else alvo, dif, s.clube(j.id), j.fonte)

    def _tags(self, pid):
        """Amarelo = alteração não gravada. Vermelho = difere do site pelo overall visto no jogo;
        laranja = difere pela fórmula (sem observação, pode errar 1)."""
        s = self.sessao
        cal, alvo = s.overall_calibrado(pid), s.alvo_site(pid)
        tags = ["pendente"] if pid in s.pendentes else []
        if alvo is not None:
            if cal is not None and arredondar(cal) != alvo:
                tags.append("difere")
            elif cal is None and arredondar(s.overall(pid)) != alvo:
                tags.append("difere_est")
        return tuple(tags)

    def _refazer_lista(self):
        self.tree.delete(*self.tree.get_children())
        if not self.carregado or not self.modo:
            self.lbl_contagem.config(text="")
            self.btn_time_site.config(state="disabled")
            return
        s = self.sessao
        if self.modo[0] in ("site", "fora"):
            f = self._filtros()
            if self.modo[0] == "site":
                achados = s.lista_site(f["pos"], f["min"], f["max"], f["idade"], self.var_f_semtime.get(),
                                       self.var_f_errados.get())
                txt = (f"{len(achados)} jogador(es) do site a conferir: nunca vistos no jogo, vistos errados ou "
                       f"alterados depois de vistos" if self.var_f_errados.get()
                       else f"{len(achados)} jogador(es) no site (filtro pelo overall do site)")
            else:
                achados = s.lista_fora_do_site(f["pos"], f["min"], f["max"], f["idade"], self.var_f_clube.get())
                txt = f"{len(achados)} jogador(es) fora do site (filtro pelo overall esperado no jogo)"
            if len(achados) > LIMITE_LISTA:
                txt += f" — mostrando os {LIMITE_LISTA} primeiros, use os filtros"
            linhas = [(j, "") for j in achados[:LIMITE_LISTA]]
        elif self.modo[0] == "evolucoes":
            linhas = [(s.jogadores[p], "") for p in s.pids_evolucoes()]
            txt = (f"{len(linhas)} jogador(es) com evolução do site (treino ou venda rápida) esperando gravar"
                   if linhas else "Nenhuma evolução do site esperando gravar")
        elif self.modo[0] == "conferir":
            linhas = [(s.jogadores[p], "") for p in s.lista_a_conferir()]
            txt = (f"{len(linhas)} jogador(es) alterados e ainda não conferidos no jogo — clique em "
                   f"“Conferir time no jogo…” e digite o overall que o jogo mostra")
        elif self.modo[0] == "busca":
            achados, total = s.buscar(self.modo[1], LIMITE_LISTA)
            linhas = [(j, "") for j in achados]
            txt = f"{total} jogador(es)" + (f" — mostrando os {LIMITE_LISTA} primeiros, refine a busca"
                                            if total > LIMITE_LISTA else "")
            if s.busca_parcial:
                txt = "Ninguém com todas as palavras; mostrando quem tem alguma delas no nome — " + txt
        else:
            linhas = s.elenco(self.modo[1])
            txt = f"{len(linhas)} jogadores no elenco de {s.times.get(self.modo[1])}"
        for j, num in linhas:
            self.tree.insert("", "end", iid=str(j.id), values=self._valores_linha(j, num), tags=self._tags(j.id))
        self.lbl_contagem.config(text=txt)
        # qualquer time: sem alvo no site, a tela só registra o overall visto (dado para a fórmula)
        self.btn_time_site.config(state="normal" if self.modo[0] in ("time", "conferir", "site", "fora") and linhas
                                  else "disabled")
        if self._ordem[0]:
            self._ordenar(self._ordem[0], manter=True)
        if self.pid is not None and self.tree.exists(str(self.pid)):
            self.tree.selection_set(str(self.pid))
            self.tree.see(str(self.pid))

    def _atualizar_linha(self, pid):
        iid = str(pid)
        if self.tree.exists(iid):
            num = self.tree.set(iid, "num")
            self.tree.item(iid, values=self._valores_linha(self.sessao.jogadores[pid], num), tags=self._tags(pid))

    def _ordenar(self, col, manter=False):
        atual, desc = self._ordem
        desc = desc if manter else (not desc if atual == col else col in ("est", "jogo", "site", "dif", "idade"))
        self._ordem = (col, desc)

        def chave(iid):
            v = self.tree.set(iid, col)
            if col == "dif":
                return (0, 0) if v == "ok" else ((0, abs(int(v))) if v else (1, 0))
            if col in ("num", "id", "idade", "est", "jogo", "site"):
                return (0, int(v)) if v.lstrip("-").isdigit() else (1, 0)
            return (0, normalizar(v.replace("✎ ", "")))

        itens = sorted(self.tree.get_children(), key=chave, reverse=desc)
        for k, iid in enumerate(itens):
            self.tree.move(iid, "", k)

    def _linha_escolhida(self):
        sel = self.tree.selection()
        if sel and int(sel[0]) != self.pid:
            self._preencher(int(sel[0]))

    # ================================================================ detalhe

    def _preencher(self, pid):
        s = self.sessao
        j = s.jogadores[pid]
        self.pid = pid
        if not self.rolavel.winfo_ismapped():
            self.vazio.pack_forget()
            self.rolavel.pack(fill="both", expand=True)
        self.lbl_nome.config(text=j.nome)
        perna = "esquerdo" if j.perna else "direito"
        ficha = "save (EDIT)" if j.fonte == "save" else "banco do patch (Player.bin)"
        self.lbl_info.config(text=f"ID {j.id} · {j.pos_pt} ({POSICOES[j.pos]}) · Estilo: {j.estilo_nome} · "
                                  f"{j.idade} anos · {j.altura} cm · {j.peso} kg · pé {perna} · ficha: {ficha}")
        times = [s.times.get(t, str(t)) for t in s.times_do.get(pid, [])]
        self.btn_add_site.config(state="disabled" if s.no_site(pid) else "normal")
        self.lbl_times.config(text="Times: " + (", ".join(times) if times else "nenhum (não aparece no jogo)")
                              + " · " + self._texto_site(pid))
        estilo_attrs = set(ESTILO_ATRIB.get(j.estilo, []))
        for i, (sigla, nome, _, _) in enumerate(ATRIBUTOS):
            self.lbl_attr[i].config(text=nome + (" ★" if sigla in estilo_attrs else ""))
        self._preenchendo = True
        try:
            for i, v in enumerate(s.valores(pid)):
                self.vars[i].set(str(v))
        finally:
            self._preenchendo = False
        self.var_visto.set("")
        alvo = s.alvo_site(pid)
        self.var_alvo.set("" if alvo is None else str(alvo))
        self.lbl_alvo_site.config(text="" if alvo is None else f"(site: {s.site[pid].time})")
        self.lbl_result.config(text="")
        if j.pos == 0:
            regra = "Goleiro: o ajuste mexe só nos atributos de goleiro."
        else:
            regra = ("Para subir: primeiro os atributos do estilo de jogo (★), depois os de maior peso na posição. "
                     if j.estilo in ESTILO_ATRIB else "Sem estilo de jogo: sobe os atributos de maior peso. ")
        self.lbl_regra.config(text=regra + " Para descer: desfaz primeiro o que já foi subido em relação ao "
                                           "original.\nSem \"Vi no jogo\": ajusta pela fórmula (o overall do site) "
                                           "e pode descer abaixo do original.")
        self._atualizar_overall()

    def _atualizar_overall(self):
        s, pid = self.sessao, self.pid
        j = s.jogadores[pid]
        f = s.formula
        valores = s.valores(pid)
        est = f.conta(valores, j.pos, j.pe)
        est0 = f.conta(j.atributos, j.pos, j.pe)
        self.lbl_ovr.config(text=str(arredondar(est)))
        if pid in s.pendentes:
            d = arredondar(est) - arredondar(est0)
            self.lbl_ovr_sub.config(text=f"gravado: {arredondar(est0)}  →  agora: {arredondar(est)} "
                                         f"({delta_txt(d) or '±0'}) · {est:.1f}")
        else:
            self.lbl_ovr_sub.config(text=f"{est:.1f} · sem alterações")
        obs = s.observacoes.get(str(pid))
        cal = s.overall_calibrado(pid)
        if cal is None:
            self.lbl_cal.config(text="—", foreground=CINZA)
            self.lbl_cal_sub.config(text="observação feita em outra posição" if obs else
                                    "digite abaixo o overall que você vê no jogo")
        else:
            self.lbl_cal.config(text=str(arredondar(cal)), foreground=VERDE)
            n = len([h for h in historico(obs) if h.get("pos") == j.pos])
            d = s.diferenca_jogo(pid)
            extra = f" · {n} observações, margem ±{d[1]:.2f}" if n > 1 and d else ""
            if d and d[2] != 1.0:
                extra += f" · para ele cada ponto da fórmula vale ~{d[2]:.1f} no jogo"
            self.lbl_cal_sub.config(text=f"você viu {obs['visto']} em {obs['data']}{extra}")
        por = f.por_posicao(valores, j.pe)
        for k, lb in enumerate(self.lbl_pos):
            lb.config(text=f"{POSICOES_PT[k]}\n{arredondar(por[k])}",
                      style="PosAtual.TLabel" if k == j.pos else "Pos.TLabel")
        w = f.pesos(j.pos, valores, j.pe)
        mx = max(w) or 1
        for i in range(len(ATRIBUTOS)):
            d = valores[i] - j.atributos[i]
            self.lbl_delta[i].config(text=delta_txt(d), foreground=VERDE if d > 0 else VERMELHO)
            cv = self.barras[i]
            cv.delete("all")
            if w[i] > 0:
                cv.create_rectangle(0, 0, max(2, int(54 * w[i] / mx)), 8, fill=AZUL, width=0)

    def _attr_mudou(self, i):
        if self._preenchendo or self.pid is None:
            return
        try:
            v = int(self.vars[i].get())
        except ValueError:
            return
        if not MIN_ATRIB <= v <= MAX_ATRIB:
            return
        valores = list(self.sessao.valores(self.pid))
        if valores[i] == v:
            return
        valores[i] = v
        self.sessao.definir(self.pid, valores)
        self._depois_de_mudar()

    def _corrigir(self, i):
        """Ao sair do campo, volta ao último valor válido."""
        if self.pid is None:
            return
        certo = str(self.sessao.valores(self.pid)[i])
        if self.vars[i].get() != certo:
            self._preenchendo = True
            self.vars[i].set(certo)
            self._preenchendo = False

    def _roda(self, i, ev):
        try:
            v = int(self.vars[i].get())
        except ValueError:
            return "break"
        self.vars[i].set(str(min(MAX_ATRIB, max(MIN_ATRIB, v + (1 if ev.delta > 0 else -1)))))
        return "break"

    def _depois_de_mudar(self):
        self._atualizar_botao_conferir()
        self._atualizar_overall()
        self._atualizar_linha(self.pid)
        self._atualizar_botao_gravar()

    def _atualizar_botao_gravar(self):
        n = self.sessao.total_pendentes()
        if self._gravar_ao_fechar and n:
            texto = f"⏳ Grava quando o PES fechar ({n})"
        else:
            texto = f"Gravar alterações ({n})" if n else "Gravar alterações"
        self.btn_gravar.config(text=texto, state="normal" if n else "disabled")

    # ================================================================ ações

    def ajustar(self):
        if self.pid is None:
            return
        s, pid = self.sessao, self.pid
        j = s.jogadores[pid]
        if not self.var_visto.get().strip():
            self._ajustar_pela_formula()
            return
        try:
            visto = int(self.var_visto.get().strip())
        except ValueError:
            messagebox.showwarning("Ajustar", "Digite o overall que aparece no jogo.", parent=self)
            return
        alvo_txt = self.var_alvo.get().strip()
        try:
            alvo = int(alvo_txt) if alvo_txt else visto
        except ValueError:
            messagebox.showwarning("Ajustar", "O overall desejado precisa ser um número.", parent=self)
            return
        if not (40 <= visto <= 99 and 40 <= alvo <= 99):
            messagebox.showwarning("Ajustar", "Os overalls precisam estar entre 40 e 99.", parent=self)
            return
        if pid in s.pendentes and not messagebox.askyesno(
                "Ajustar", "O ajuste parte dos atributos gravados (os que o jogo usou quando você viu o overall) "
                           "e substitui as alterações manuais deste jogador. Continuar?", parent=self):
            return
        if alvo == visto:
            s.registrar_observacao(pid, visto)
            s.descartar(pid)
            self._preencher(pid)
            self.var_visto.set(str(visto))
            self._depois_de_mudar()
            self.lbl_result.config(text=f"Observação registrada: o jogo mostra {visto}. O \"esperado no jogo\" "
                                        f"agora parte desse valor.", foreground="")
            return
        r = s.ajustar(pid, visto, alvo, self.var_abaixo.get())
        self._preencher(pid)
        self.var_visto.set(str(visto))
        self.var_alvo.set(str(alvo))
        self._depois_de_mudar()
        nomes = {a[0]: a[1] for a in ATRIBUTOS}
        mud = r.mudancas(j.atributos)
        partes = [f"{nomes[k]} {v:+d}" for k, v in sorted(mud.items(), key=lambda kv: -abs(kv[1]))]
        texto = (f"Jogo: {visto} → ~{arredondar(r.estimado)} ({r.estimado:.1f}).  "
                 + ("Mudanças: " + ", ".join(partes) if partes else "Nenhuma mudança.")
                 + ("\n" + " ".join(r.avisos) if r.avisos else "")
                 + ("\nConfira e clique em “Gravar alterações”." if partes else ""))
        self.lbl_result.config(text=texto, foreground="" if r.alcancou else VERMELHO)

    def _ajustar_pela_formula(self):
        """Sem "Vi no jogo": o alvo é o overall da fórmula (o mesmo cálculo do site). Parte dos atributos gravados,
        sobe ou desce até a fórmula dar o alvo; para descer pode passar do original (o site também faz assim)."""
        s, pid = self.sessao, self.pid
        j = s.jogadores[pid]
        try:
            alvo = int(self.var_alvo.get().strip())
        except ValueError:
            messagebox.showwarning("Ajustar", "Digite em \"Quero\" o overall que você quer (pela fórmula). "
                                              "Se viu outro número no jogo, preencha também \"Vi no jogo\".",
                                   parent=self)
            return
        if not 40 <= alvo <= 99:
            messagebox.showwarning("Ajustar", "O overall precisa estar entre 40 e 99.", parent=self)
            return
        if pid in s.pendentes and not messagebox.askyesno(
                "Ajustar", "O ajuste parte dos atributos gravados e substitui as alterações manuais deste jogador. "
                           "Continuar?", parent=self):
            return
        antes = s.formula.conta(j.atributos, j.pos, j.pe)
        r = s.ajustar(pid, arredondar(antes), alvo, permitir_abaixo_original=True, registrar=False, pela_formula=True)
        self._preencher(pid)
        self.var_alvo.set(str(alvo))
        self._depois_de_mudar()
        nomes = {a[0]: a[1] for a in ATRIBUTOS}
        mud = r.mudancas(j.atributos)
        partes = [f"{nomes[k]} {v:+d}" for k, v in sorted(mud.items(), key=lambda kv: -abs(kv[1]))]
        texto = (f"Fórmula: {arredondar(antes)} ({antes:.1f}) → {arredondar(r.estimado)} ({r.estimado:.1f}).  "
                 + ("Mudanças: " + ", ".join(partes) if partes else "Nenhuma mudança.")
                 + ("\n" + " ".join(r.avisos) if r.avisos else "")
                 + ("\nConfira e clique em “Gravar alterações”: o site recebe os atributos e fica com o mesmo overall."
                    if partes else ""))
        self.lbl_result.config(text=texto, foreground="" if r.alcancou else VERMELHO)

    def _texto_site(self, pid):
        s = self.sessao
        a = s.site.get(pid)
        if a and a.site_id:
            return f"Site: #{a.site_id} {a.nome}, ovr {a.overall} (ligação confirmada)"
        if a:
            return f"Site: {a.nome}, ovr {a.overall} (lista da Série A)"
        sug = [(int(sid), l) for sid, l in s.ligacoes.dados.items() if l.get("pes") == pid]
        if sug:
            sid, _ = sug[0]
            j = s.ligacoes.site.get(sid, {})
            return f"Site: #{sid} {j.get('name', '?')}, ovr {j.get('overall', '?')} (sugerida — confirme em Ligações)"
        return "não está no site"

    def ajustar_todos(self):
        """Todos os ligados ao site cujo overall esperado no jogo difere do site, maiores diferenças primeiro."""
        if not self.carregado:
            return
        s = self.sessao
        dif = []
        for pid in s.site:
            if pid not in s.jogadores:
                continue
            cal = s.overall_calibrado(pid)
            esperado = arredondar(cal if cal is not None else s.overall(pid))
            if esperado != s.alvo_site(pid) and not s.protegido(pid):
                dif.append((-abs(s.alvo_site(pid) - esperado), s.jogadores[pid].nome, pid))
        if not dif:
            messagebox.showinfo("Ajustar todos", "Todos os ligados já batem com o site.", parent=self)
            return
        AjusteTime(self, pids=[pid for *_, pid in sorted(dif)])

    def enviar_atributos_ao_site(self):
        """Deixa os atributos do site iguais aos do jogo para todos os ligados; o site recalcula o overall."""
        s = self.sessao
        if not self.carregado:
            return
        n = sum(pes in s.jogadores for pes in s.ligacoes.site_do_pes())
        if not messagebox.askyesno(
                "Enviar atributos ao site",
                f"Mandar ao site os atributos que estão no jogo (save gravado) dos {n} jogadores ligados?\n\n"
                "O site passa a ter os mesmos atributos do jogo e recalcula o overall de cada um pela fórmula do PES. "
                "Alterações ainda não gravadas (em amarelo) não vão.", parent=self):
            return

        def depois(r):
            r = r or {}
            mudou = r.get("overalls") or []
            texto = f"{r.get('atualizados', 0)} jogador(es) atualizados no site."
            if mudou:
                texto += f"\n\nOverall mudou em {len(mudou)}:\n" + "\n".join(
                    f"• {m['nome']}: {m['antes']} → {m['depois']} ({m['formula']:.2f})" for m in mudou[:25])
                if len(mudou) > 25:
                    texto += f"\n… e mais {len(mudou) - 25}"
            if r.get("ignorados"):
                texto += f"\n\nFicaram de fora (não existem ou estão sem atributos no site): {len(r['ignorados'])}"
            messagebox.showinfo("Enviar atributos ao site", texto, parent=self)
            self._atualizar_site()

        self._em_segundo_plano("Mandando os atributos do jogo ao site…", s.enviar_todos_ao_site, depois)

    def adicionar_ao_site(self):
        if self.pid is not None and not self.sessao.no_site(self.pid):
            AdicionarSite(self, self.pid)

    def conferir_transferencias(self):
        """Janela de transferências: baixa os times do site e mostra o que muda nos elencos do jogo."""
        def depois(lista):
            movimentos, avisos = self.sessao.conferir_transferencias(lista)
            if movimentos:
                TelaTransferencias(self, movimentos, avisos)
                return
            texto = "Tudo certo: os elencos dos times do site no jogo já batem com o site."
            if self.sessao.transferencias:
                texto += "\n\n(Contando as transferências que já estão esperando “Gravar alterações”.)"
            if avisos:
                texto += "\n\nAvisos (não mexi nestes):\n" + "\n".join("• " + a for a in avisos[:20])
            messagebox.showinfo("Transferências", texto, parent=self)

        self._em_segundo_plano("Baixando os times do site…", self.sessao.buscar_elencos_do_site, depois)

    def escalacoes_do_site(self):
        """Formação, titulares e banco de cada time do site no jogo: mostra o que muda e deixa para gravar."""
        if not self.carregado:
            return

        def trabalho():
            dados = self.sessao.buscar_escalacoes()
            conferido = self.sessao.conferir_escalacoes(dados)
            mudancas, _, iguais = conferido
            vistas = None
            if not mudancas and iguais:   # o jogo já está igual ao site: some o aviso em /admin/escalacoes
                try:
                    vistas = self.sessao.marcar_escalacoes_vistas(self.sessao.escalacoes_vistas(dados, iguais))
                except Exception:  # noqa: BLE001 - só o aviso do site
                    vistas = None
            return dados, conferido, vistas

        def depois(res):
            dados, (mudancas, avisos, iguais), vistas = res
            linhas = []
            for m in mudancas:
                txt = f"• {m['time']}: {m['formacao']}"
                if m["troca_formacao"]:
                    txt += f" — troca a formação ({m['origem']})"
                if m["entram"]:
                    txt += " — entram " + ", ".join(m["entram"]) + "; saem " + ", ".join(m["saem"])
                if m["troca_lugares"] and not m["troca_formacao"] and not m["entram"]:
                    txt += " — lugares/banco"
                if m["troca_funcoes"]:
                    txt += " — funções especiais"
                if m["troca_instrucoes"]:
                    txt += " — instruções"
                linhas.append(txt)
            if iguais:
                linhas.append(f"Já iguais ao site: {len(iguais)} time(s).")
            if vistas and vistas.get("marcadas"):
                linhas.append(f"Marcadas como vistas no site: {len(vistas['marcadas'])}.")
            if avisos:
                linhas.append("\nAvisos (não mexi nestes):\n" + "\n".join("• " + a for a in avisos[:20]))
            if not mudancas:
                messagebox.showinfo("Escalações do site", "Nada a mudar.\n\n" + "\n".join(linhas), parent=self)
                return
            if messagebox.askyesno("Escalações do site", "\n".join(linhas) +
                                   f"\n\nDeixar os {len(mudancas)} time(s) para “Gravar alterações”?", parent=self):
                self.sessao.pedir_escalacoes(dados)
                self._atualizar_botao_gravar()

        self._em_segundo_plano("Baixando as escalações do site…", trabalho, depois)

    def liga_base(self):
        """Sorteia os 10 times da liga de base (Série B do jogo) com os sem clube do site e mostra para conferir."""
        if not self.carregado:
            return
        if self.sessao.base_plano and not messagebox.askyesno(
                "Liga de base", "Já há uma liga de base esperando “Gravar alterações”. Sortear de novo? "
                                "(a anterior é trocada pela nova)", parent=self):
            return
        self._em_segundo_plano("Baixando os jogadores do site…", self.sessao.buscar_dados_base,
                               lambda r: TelaLigaBase(self, *r))

    def abrir_ligacoes(self):
        if self.carregado:
            TelaLigacoes(self)

    def ajustar_time(self):
        if self.modo and self.modo[0] == "time":
            AjusteTime(self, self.modo[1])
        elif self.modo and self.modo[0] == "conferir":
            AjusteTime(self, pids=self.sessao.lista_a_conferir(), titulo="A conferir no jogo", preencher=False)
        elif self.modo and self.modo[0] in ("site", "fora"):
            pids = [int(i) for i in self.tree.get_children()]
            if len(pids) > 150 and not messagebox.askyesno(
                    "Conferir", f"São {len(pids)} jogadores; a tela fica pesada. Use os filtros (posição, overall) para "
                                f"conferir em partes. Abrir os 150 primeiros?", parent=self):
                return
            AjusteTime(self, pids=pids[:150], titulo="No site" if self.modo[0] == "site" else "Fora do site",
                       preencher=False)

    def _filtros(self):
        def numero(var):
            t = var.get().strip()
            return int(t) if t.isdigit() else None
        pos = self.var_f_pos.get()
        return {"pos": POSICOES_PT.index(pos) if pos in POSICOES_PT else None, "min": numero(self.var_f_min),
                "max": numero(self.var_f_max), "idade": numero(self.var_f_idade)}

    def _filtro_mudou(self):
        if self.modo and self.modo[0] in ("site", "fora"):
            if getattr(self, "_filtro_agendado", None):
                self.after_cancel(self._filtro_agendado)
            self._filtro_agendado = self.after(300, self._refazer_lista)

    def mostrar_lista(self, qual):
        if not self.carregado:
            return
        self.var_busca.set("")
        self.cb_time.set("")
        if self._busca_agendada:
            self.after_cancel(self._busca_agendada)
            self._busca_agendada = None
        if qual == "site":
            self.chk_clube.pack_forget()
            self.chk_semtime.pack(side="left")
            self.chk_errados.pack(side="left", padx=(6, 0))
        else:
            self.chk_semtime.pack_forget()
            self.chk_errados.pack_forget()
            self.chk_clube.pack(side="left")
        self.modo = (qual, None)
        self._refazer_lista()

    def mostrar_a_conferir(self):
        if not self.carregado:
            return
        self.var_busca.set("")
        self.cb_time.set("")
        if self._busca_agendada:
            self.after_cancel(self._busca_agendada)
            self._busca_agendada = None
        self.modo = ("conferir", None)
        self._refazer_lista()

    def _atualizar_botao_conferir(self):
        n = len(self.sessao.lista_a_conferir()) if self.carregado else 0
        self.btn_conferir.config(text=f"A conferir ({n})" if n else "A conferir")

    def _depois_de_ajuste_em_lote(self):
        self._atualizar_botao_conferir()
        if self.modo and self.modo[0] == "conferir":
            self._refazer_lista()
        for iid in self.tree.get_children():
            self._atualizar_linha(int(iid))
        if self.pid is not None:
            self._preencher(self.pid)
        self._atualizar_botao_gravar()

    def descartar(self):
        if self.pid is None:
            return
        self.sessao.descartar(self.pid)
        self._preencher(self.pid)
        self._depois_de_mudar()

    def restaurar_original(self):
        if self.pid is None:
            return
        orig = self.sessao.original(self.pid)
        if orig is None:
            messagebox.showinfo("Original", "Não há registro original deste jogador.", parent=self)
            return
        if orig == self.sessao.jogadores[self.pid].atributos:
            messagebox.showinfo("Original", "Os atributos gravados já são os originais.", parent=self)
        self.sessao.definir(self.pid, orig)
        self._preencher(self.pid)
        self._depois_de_mudar()

    def gravar(self):
        s = self.sessao
        if not s.total_pendentes():
            return
        if self._gravar_ao_fechar:
            if messagebox.askyesno("Gravar", "Já estou esperando o PES fechar para gravar. Cancelar a espera?\n"
                                             "(as alterações continuam pendentes)", parent=self):
                self._gravar_ao_fechar = False
                self._atualizar_botao_gravar()
            return
        linhas = []
        for pid, valores in list(s.pendentes.items())[:20]:
            j = s.jogadores[pid]
            a, b = (arredondar(s.formula.conta(j.atributos, j.pos, j.pe)),
                    arredondar(s.formula.conta(valores, j.pos, j.pe)))
            n = sum(x != y for x, y in zip(valores, j.atributos))
            linhas.append(f"• {j.nome}: estimado {a} → {b}, {n} atributo(s) — ficha {j.fonte}")
        if len(s.pendentes) > 20:
            linhas.append(f"… e mais {len(s.pendentes) - 20}")
        idades = [(pid, c["idade"]) for pid, c in s.campos_pendentes.items() if "idade" in c]
        vao = [(pid, destino) for pid, destino in s.transferencias if destino is not None]
        if vao:
            nomes = ", ".join(f"{s.jogadores[p].nome} → {s.times.get(d, d)}" for p, d in vao[:5])
            linhas.append(f"• Transferências ({len(vao)}): {nomes}" + ("…" if len(vao) > 5 else ""))
        saem = [pid for pid, destino in s.transferencias if destino is None]
        if saem:
            nomes = ", ".join(s.jogadores[p].nome for p in saem[:5])
            linhas.append(f"• Saem dos clubes ({len(saem)}, dispensados/aposentados): {nomes}" +
                          ("…" if len(saem) > 5 else ""))
        if idades:
            exemplos = ", ".join(f"{s.jogadores[p].nome} {s.jogadores[p].idade}→{i}" for p, i in idades[:5])
            linhas.append(f"• Idade do site em {len(idades)} jogador(es): {exemplos}" + ("…" if len(idades) > 5 else ""))
        if s.camisas:
            linhas.append(f"• Camisas do site: {len(s.pids_camisas())} jogador(es) em {len(s.camisas)} time(s)")
        if s.escalacoes_site:
            linhas.append("• Escalações do site (formação, titulares e banco)")
        if s.base_plano:
            linhas.append(f"• Liga de base: {len(s.base_plano['times'])} times da Série B do jogo com escalação "
                          f"e formação novas")
        aberto = ", ".join(self._jogo_aberto)
        pergunta = (f"Gravar {s.total_pendentes()} jogador(es)?\n\n" + "\n".join(linhas) +
                    f"\n\nAntes de gravar faço backup do EDIT e do Player.bin em\n{s.cfg.backups}")
        if aberto:
            pergunta += (f"\n\n{aberto} está aberto: o jogo só lê o EDIT ao abrir e grava por cima com o que tem "
                         f"na memória. Eu gravo sozinho assim que ele FECHAR — depois é só abrir de novo.")
        if not messagebox.askyesno("Gravar", pergunta, parent=self):
            return
        if aberto:
            self._gravar_ao_fechar = True
            self._atualizar_botao_gravar()
            return
        self._executar_gravacao()

    def _executar_gravacao(self, automatico=False):
        s = self.sessao

        def trabalho():
            info, conflitos = s.gravar_reaplicando()
            sinc, erro_sinc = None, None
            if self.completo:   # restrito: do site, só marca as escalações como vistas (abaixo)
                try:
                    sinc = s.sincronizar_site()
                except Exception as e:  # noqa: BLE001 - fica anotado e vai na próxima vez que abrir
                    erro_sinc = e
            base = None
            if self.completo and info and info.get("liga_base"):   # liga de base: o site recebe times e elencos
                try:
                    base = s.enviar_liga_base_ao_site()
                except Exception as e:  # noqa: BLE001 - dá para mandar de novo pelo botão
                    base = e
            vistas = None
            if info and info.get("escalacoes_vistas"):   # escalações no jogo: some o aviso em /admin/escalacoes
                try:
                    vistas = s.marcar_escalacoes_vistas(info["escalacoes_vistas"])
                except Exception as e:  # noqa: BLE001 - só o aviso do site; o save já está certo
                    vistas = e
            self._vistas_gravacao = vistas
            return info, conflitos, sinc, erro_sinc, base

        def depois(res):
            info, conflitos, sinc, erro_sinc, base = res
            vistas = getattr(self, "_vistas_gravacao", None)
            self._carregou()
            partes = []
            if info:
                onde = [x for x, ok in (("save", info["gravou_save"]), ("Player.bin", info["gravou_banco"])) if ok]
                partes.append("Gravado em: " + " e ".join(onde) + ".\n\nBackups:\n" +
                              os.path.basename(info["save"]) + "\n" + os.path.basename(info["banco"]))
            if conflitos:
                partes.append("O jogo mudou estes jogadores ao gravar o save, então ficaram de fora (refaça o "
                              "ajuste): " + ", ".join(s.jogadores[p].nome if p in s.jogadores else str(p)
                                                      for p in conflitos))
            if info and info.get("evolucoes"):
                partes.append(f"{len(info['evolucoes'])} evolução(ões) da venda rápida foram para o jogo.")
            if info and info.get("idades"):
                partes.append(f"Idade do site gravada em {info['idades']} jogador(es).")
            if info and info.get("camisas"):
                partes.append(f"{info['camisas']} camisa(s) trocadas nos elencos.")
            if info and info.get("escalacoes"):
                partes.append("Escalação do site gravada em: " + ", ".join(m["time"] for m in info["escalacoes"]) + ".")
            if isinstance(vistas, Exception):
                partes.append(f"Não consegui marcar as escalações como vistas no site ({vistas}).")
            elif vistas and vistas.get("marcadas"):
                partes.append(f"Site: {len(vistas['marcadas'])} escalação(ões) marcadas como vistas." +
                              ("\nMudaram de novo depois (seguem com aviso): " + ", ".join(vistas["mudaramDepois"])
                               if vistas.get("mudaramDepois") else ""))
            if isinstance(base, Exception):
                partes.append(f"Liga de base gravada no jogo, mas não consegui mandar ao site ({base}). Use "
                              f"“Liga de base…” › “Enviar ao site” depois.")
            elif base:
                partes.append(f"Site: {base.get('liga')} com {base.get('times')} times e {base.get('jogadores')} "
                              f"jogadores ({base.get('timesCriados')} time(s) criado(s))." +
                              ("\nAvisos: " + "; ".join(base.get("avisos")[:8]) if base.get("avisos") else ""))
            if erro_sinc is not None:
                partes.append(f"Não consegui avisar o site agora ({erro_sinc}). Fica anotado: aviso na próxima vez "
                              f"que o editor abrir.")
            elif sinc:
                mudou = sinc.get("overalls") or []
                txt = f"Site atualizado: {sinc.get('atualizados', 0)} jogador(es) com os atributos do jogo"
                if mudou:
                    txt += "; overall mudou em: " + ", ".join(f"{m['nome']} {m['antes']}→{m['depois']}"
                                                            for m in mudou[:10])
                    if len(mudou) > 10:
                        txt += f" e mais {len(mudou) - 10}"
                partes.append(txt + ".")
            partes.append("Abra o jogo, confira o overall e, se precisar, digite o novo valor visto.")
            if automatico:
                self.deiconify()
                self.lift()
            messagebox.showinfo("Gravado" if info else "Nada gravado", "\n\n".join(partes), parent=self)

        texto = "PES fechou — gravando…" if automatico else "Gravando (backup, criptografia e conferência)…"
        self._em_segundo_plano(texto, trabalho, depois)

    def fechar(self):
        if self.sessao.total_pendentes() and not messagebox.askyesno(
                "Sair", f"Há {self.sessao.total_pendentes()} jogador(es) com alterações não gravadas. Sair mesmo assim?"):
            return
        self.destroy()

    def _erro_inesperado(self, tipo, valor, tb, texto=None):
        texto = texto or "".join(traceback.format_exception(tipo, valor, tb))
        try:
            os.makedirs(os.path.join(PASTA, "dados"), exist_ok=True)
            with open(os.path.join(PASTA, "dados", "erros.log"), "a", encoding="utf-8") as f:
                f.write(texto + "\n")
        except OSError:
            pass
        messagebox.showerror("Erro", f"{valor}\n\n(detalhes em dados\\erros.log)", parent=self)


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001 - só melhora a nitidez
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
