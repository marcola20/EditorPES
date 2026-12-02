# -*- coding: utf-8 -*-
"""Janela "Configurar…": os caminhos deste PC (caminhos.ini) e o token do site (dados/site.json), com "Procurar…"
e um ✓/✗ de cada um."""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import config as configuracao
from .site_api import gravar_site_json, ler_site_json

VERDE, VERMELHO = "#15803d", "#b91c1c"


def _ok_save(v):
    return os.path.isfile(v)


def _ok_pes(v):
    return os.path.isfile(os.path.join(v, configuracao.BANCO_NO_PATCH))


def _ok_pde(v):
    return os.path.isfile(os.path.join(v, "Data", "Lib", "decrypter21.exe"))


def _ok_backups(v):
    return not v or os.path.isdir(v) or os.path.isdir(os.path.dirname(v.rstrip("\\/")))


# chave do caminhos.ini, rótulo, é arquivo?, conferência, dica
CAMPOS = (
    ("save", "Save do PES (EDIT00000000)", True, _ok_save,
     "Documentos\\KONAMI\\eFootball PES 2021 SEASON UPDATE\\<número>\\save\\EDIT00000000"),
    ("pasta_pes", "Pasta do PES 2021", False, _ok_pes, "a pasta do PES2021.exe (com o patch \"PES 2009 Remake\")"),
    ("pasta_player_data_editor", "Pasta do PES2021 Player Data Editor", False, _ok_pde,
     "a que tem Data\\Lib\\decrypter21.exe"),
    ("backups", "Pasta dos backups do save", False, _ok_backups, "vazio = pasta \"backups\" do editor"),
)


class TelaConfiguracao(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        cfg = app.sessao.cfg
        self.title("Configurar caminhos deste PC")
        self.transient(app)
        self.resizable(True, False)
        atual = {
            "save": cfg.save,
            "pasta_pes": cfg.banco[:-len(configuracao.BANCO_NO_PATCH) - 1] if cfg.banco.endswith(
                configuracao.BANCO_NO_PATCH) else os.path.dirname(cfg.banco),
            "pasta_player_data_editor": os.path.dirname(os.path.dirname(cfg.lib)),
            "backups": cfg.backups,
        }
        corpo = ttk.Frame(self, padding=16)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(1, weight=1)
        ttk.Label(corpo, text=f"Gravado em {configuracao.ARQUIVO_CAMINHOS}", foreground="#6b7280").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
        self.vars, self.marcas = {}, {}
        for i, (chave, rotulo, arquivo, ok, dica) in enumerate(CAMPOS):
            linha = 1 + 2 * i
            ttk.Label(corpo, text=rotulo).grid(row=linha, column=0, sticky="w", padx=(0, 10))
            var = tk.StringVar(value=atual[chave])
            self.vars[chave] = var
            ttk.Entry(corpo, textvariable=var, width=90).grid(row=linha, column=1, sticky="ew")
            ttk.Button(corpo, text="Procurar…", command=lambda c=chave, a=arquivo: self._procurar(c, a)).grid(
                row=linha, column=2, padx=(6, 6))
            marca = tk.Label(corpo, width=2, font=("Segoe UI Semibold", 12))
            marca.grid(row=linha, column=3)
            self.marcas[chave] = (marca, ok)
            ttk.Label(corpo, text=dica, foreground="#6b7280").grid(row=linha + 1, column=1, sticky="w", pady=(0, 8))
            var.trace_add("write", lambda *_, c=chave: self._marcar(c))
            self._marcar(chave)
        # token do site (dados/site.json): quem cuida do site passa para você
        linha = 1 + 2 * len(CAMPOS)
        self.pasta_dados = os.path.dirname(cfg.ligacoes)
        self.token_antes = (ler_site_json(self.pasta_dados).get("token") or "").strip()
        ttk.Label(corpo, text="Token do site").grid(row=linha, column=0, sticky="w", padx=(0, 10))
        self.var_token = tk.StringVar(value=self.token_antes)
        self.ent_token = ttk.Entry(corpo, textvariable=self.var_token, width=90, show="•")
        self.ent_token.grid(row=linha, column=1, sticky="ew")
        self.var_ver = tk.BooleanVar(value=False)
        ttk.Checkbutton(corpo, text="mostrar", variable=self.var_ver,
                        command=lambda: self.ent_token.config(show="" if self.var_ver.get() else "•")).grid(
            row=linha, column=2, padx=(6, 6), sticky="w")
        self.marca_token = tk.Label(corpo, width=2, font=("Segoe UI Semibold", 12))
        self.marca_token.grid(row=linha, column=3)
        ttk.Label(corpo, text="quem cuida do site passa para você (cole aqui; fica em dados\\site.json)",
                  foreground="#6b7280").grid(row=linha + 1, column=1, sticky="w", pady=(0, 8))
        self.var_token.trace_add("write", lambda *_: self._marcar_token())
        self._marcar_token()
        botoes = ttk.Frame(corpo)
        botoes.grid(row=linha + 2, column=0, columnspan=4, sticky="e", pady=(8, 0))
        ttk.Button(botoes, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botoes, text="Salvar e recarregar", command=self._salvar).pack(side="right", padx=8)
        self.grab_set()

    def _marcar(self, chave):
        marca, ok = self.marcas[chave]
        valido = ok(self.vars[chave].get().strip().strip('"'))
        marca.config(text="✓" if valido else "✗", fg=VERDE if valido else VERMELHO)

    def _marcar_token(self):
        tem = bool(self.var_token.get().strip())
        self.marca_token.config(text="✓" if tem else "✗", fg=VERDE if tem else VERMELHO)

    def _procurar(self, chave, arquivo):
        atual = self.vars[chave].get().strip().strip('"')
        inicio = os.path.dirname(atual) if arquivo else atual
        if not os.path.isdir(inicio or ""):
            inicio = configuracao.pasta_documentos()
        if arquivo:
            escolhido = filedialog.askopenfilename(
                parent=self, title="Escolha o save do PES 2021 (EDIT00000000)", initialdir=inicio,
                filetypes=[("Save do PES 2021", "EDIT00000000"), ("Todos os arquivos", "*.*")])
        else:
            escolhido = filedialog.askdirectory(parent=self, initialdir=inicio, title="Escolha a pasta")
        if escolhido:
            self.vars[chave].set(os.path.normpath(escolhido))

    def _salvar(self):
        valores = {c: self.vars[c].get().strip().strip('"') for c, *_ in CAMPOS}
        ruins = [rot for c, rot, _, ok, _ in CAMPOS if c != "backups" and not ok(valores[c])]
        if ruins and not messagebox.askyesno(
                "Configurar", "Estes ainda não foram achados:\n• " + "\n• ".join(ruins) + "\n\nSalvar assim mesmo?",
                parent=self):
            return
        for chave, valor in valores.items():
            configuracao.salvar_caminho(chave, valor)
        token = self.var_token.get().strip().strip('"')
        if token and token != self.token_antes:
            gravar_site_json(self.pasta_dados, token)
        cfg = self.app.sessao.cfg
        cfg.save = valores["save"]
        cfg.banco = os.path.join(valores["pasta_pes"], configuracao.BANCO_NO_PATCH)
        cfg.lib = os.path.join(valores["pasta_player_data_editor"], "Data", "Lib")
        cfg.backups = valores["backups"] or os.path.join(configuracao.PASTA, "backups")
        self.destroy()
        self.app.recarregar()
