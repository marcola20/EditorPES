# -*- coding: utf-8 -*-
"""Põe no save do PES a escalação ativa de cada time do site: formação, titulares nos lugares e ordem do banco.

    python aplicar_escalacoes.py            confere e grava (com backup), se algo mudou
    python aplicar_escalacoes.py --simular  só mostra o que mudaria, não grava
    --rodada-base N                         também põe o rodízio da liga de base da rodada N (os reservas que
                                            menos começaram entram; ver liga_base.rodizio)

Depois de gravar (ou se o jogo já estava igual), avisa o site: as escalações que estão no jogo ficam "vistas"
em /admin/escalacoes (some o aviso de mudanças). O Auto_PES21 roda isto antes de abrir o jogo. O PES precisa estar FECHADO (ele só lê o save ao abrir).
Saída: 0 = gravou ou já estava igual; 2 = jogo aberto, não gravou; 1 = erro.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from editor import gravacao  # noqa: E402
from editor.elencos import ErroElenco  # noqa: E402
from editor.site_api import ErroSite  # noqa: E402
from editor.liga_base import SIGLA_PT  # noqa: E402
from editor.config import Config  # noqa: E402
from editor.sessao import Sessao  # noqa: E402


def marcar_vistas(s, itens):
    """O site dá baixa no aviso de mudanças das escalações que estão no jogo. Erro aqui só avisa."""
    if not itens:
        return
    try:
        r = s.marcar_escalacoes_vistas(itens)
    except Exception as e:  # noqa: BLE001 - o save já está certo; o aviso no site fica para a próxima
        print(f"AVISO site: não marquei as escalações como vistas — {e}")
        return
    if not r:
        return
    print(f"Site: {len(r.get('marcadas') or [])} escalação(ões) marcadas como vistas.")
    if r.get("mudaramDepois"):
        print("AVISO site: mudaram de novo depois que eu li (seguem com aviso): " + ", ".join(r["mudaramDepois"]))
    if r.get("naoAchadas"):
        print("AVISO site: sem escalação ativa: " + ", ".join(r["naoAchadas"]))


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    simular = "--simular" in argv
    rodada_base = None
    if "--rodada-base" in argv:
        i = argv.index("--rodada-base")
        rodada_base = int(argv[i + 1]) if i + 1 < len(argv) and argv[i + 1].isdigit() else None
    cfg = Config()
    abertos = gravacao.processos_abertos(cfg)
    if abertos and not simular:
        print("Escalações: não gravei — feche antes: " + ", ".join(abertos))
        return 2

    s = Sessao(cfg)
    s.carregar()
    try:
        dados = s.buscar_escalacoes()
        mudancas, avisos, iguais = s.conferir_escalacoes(dados)
    except ErroSite as e:
        if not rodada_base:
            raise
        # o rodízio da base não depende do site: segue só com ele
        print(f"AVISO escalações do site: {e}")
        dados, mudancas, avisos, iguais = None, [], [], []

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

    base_muda = False
    if rodada_base:
        try:
            # time da base com escalação no site (os donos da academia escalaram) não entra no rodízio
            com_site = {x.get("teamName") for x in (dados or {}).get("escalacoes", [])}
            da_rodada, trocas, igual = s.rodizio_da_rodada(rodada_base, pular=com_site)
            if igual:
                print(f"Liga de base, rodada {rodada_base}: o jogo já está com os titulares da rodada.")
            else:
                print(f"Liga de base, rodada {rodada_base}: {len(trocas)} reserva(s) começam jogando")
                for time, entra, sai, papel in trocas:
                    print(f"  {time}: entra {entra}, sai {sai} ({SIGLA_PT.get(papel, papel)})")
                base_muda = True
                if not simular:
                    s.pedir_rodizio(rodada_base, da_rodada)
        except ErroElenco as e:
            print(f"AVISO liga de base: rodízio não aplicado — {e}")
            base_muda = False

    if not mudancas and not base_muda:
        print("Escalações: nada a gravar.")
        if not simular:
            marcar_vistas(s, s.escalacoes_vistas(dados, iguais))
        return 0
    if simular:
        print(f"Escalações: {len(mudancas)} time(s) do site" + (" e o rodízio da base" if base_muda else "")
              + " mudariam (simulação, nada gravado).")
        return 0

    if mudancas:
        s.pedir_escalacoes(dados)
    info, _ = s.gravar_reaplicando()
    if not info:
        print("Escalações: nada a gravar.")
        marcar_vistas(s, s.escalacoes_vistas(dados, iguais))
        return 0
    extra = f" + rodízio da base (rodada {info['rodizio_base']})" if info.get("rodizio_base") else ""
    print(f"Escalações gravadas: {len(info['escalacoes'])} time(s){extra}. Backup: {os.path.basename(info['save'])}")
    # só o rodízio da base gravou: as do site estavam iguais e também contam como vistas
    marcar_vistas(s, info.get("escalacoes_vistas") if mudancas else s.escalacoes_vistas(dados, iguais))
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
