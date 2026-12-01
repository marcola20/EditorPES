# -*- coding: utf-8 -*-
"""Põe no save do PES a escalação ativa de cada time do site: formação, titulares nos lugares e ordem do banco.

    python aplicar_escalacoes.py            confere e grava (com backup), se algo mudou
    python aplicar_escalacoes.py --simular  só mostra o que mudaria, não grava

O Auto_PES21 roda isto antes de abrir o jogo. O PES precisa estar FECHADO (ele só lê o save ao abrir).
Saída: 0 = gravou ou já estava igual; 2 = jogo aberto, não gravou; 1 = erro.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from editor import gravacao  # noqa: E402
from editor.config import Config  # noqa: E402
from editor.sessao import Sessao  # noqa: E402


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    simular = "--simular" in argv
    cfg = Config()
    abertos = gravacao.processos_abertos(cfg)
    if abertos and not simular:
        print("Escalações: não gravei — feche antes: " + ", ".join(abertos))
        return 2

    s = Sessao(cfg)
    s.carregar()
    dados = s.buscar_escalacoes()
    mudancas, avisos, iguais = s.conferir_escalacoes(dados)

    if iguais:
        print(f"Já iguais ao site: {len(iguais)} time(s)")
    for m in mudancas:
        linha = f"{m['time']}: {m['formacao']}"
        if m["troca_formacao"]:
            linha += f" — formação trocada, {m['origem']} ({m['papeis_antes']} -> {m['papeis_depois']})"
        if m["entram"]:
            linha += " — entram " + ", ".join(m["entram"]) + "; saem " + ", ".join(m["saem"])
        if m["troca_lugares"] and not m["troca_formacao"] and not m["entram"]:
            linha += " — lugares/banco"
        if m["troca_funcoes"]:
            linha += " — funções especiais"
        if m["troca_instrucoes"]:
            linha += " — instruções"
        print(linha)
    for a in avisos:
        print("AVISO " + a)

    if not mudancas:
        print("Escalações: nada a gravar.")
        return 0
    if simular:
        print(f"Escalações: {len(mudancas)} time(s) mudariam (simulação, nada gravado).")
        return 0

    s.pedir_escalacoes(dados)
    info, _ = s.gravar_reaplicando()
    if not info:
        print("Escalações: nada a gravar.")
        return 0
    print(f"Escalações gravadas: {len(info['escalacoes'])} time(s). Backup: {os.path.basename(info['save'])}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except gravacao.ErroGravacao as e:
        print(f"Escalações: não gravei — {e}")
        sys.exit(2 if "Feche" in str(e) else 1)
    except Exception as e:  # noqa: BLE001 - quem chama (Auto_PES21) só mostra e segue
        print(f"Escalações: erro — {type(e).__name__}: {e}")
        sys.exit(1)
