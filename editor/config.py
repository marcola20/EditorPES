# -*- coding: utf-8 -*-
"""Caminhos usados pelo editor. Os testes criam um Config apontando para cópias temporárias."""
import os
from dataclasses import dataclass, field

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCIA = os.path.join(PASTA, "referencia")


@dataclass
class Config:
    save: str = os.path.expandvars(
        r"%USERPROFILE%\Documents\KONAMI\eFootball PES 2021 SEASON UPDATE\292733975847239682\save\EDIT00000000")
    banco: str = (r"D:\PES\eFootball PES 2021\PES 2009 Remake\livecpk\PES 2008"
                  r"\Database\common\etc\pesdb\Player.bin")
    lib: str = r"D:\PES\PES2021 Player Data Editor\Data\Lib"  # decrypter21.exe / encrypter21.exe
    backups: str = r"D:\PES\EditorPlanilha\backups"
    formula: str = os.path.join(REFERENCIA, "formula_pes21.json")
    selecoes: str = os.path.join(REFERENCIA, "selecoes.json")
    save_original: str = os.path.join(REFERENCIA, "save_original_data.dat")      # data.dat já descriptografado
    banco_original: str = os.path.join(REFERENCIA, "banco_original_Player.bin")
    observacoes: str = os.path.join(PASTA, "dados", "observacoes.json")
    a_conferir: str = os.path.join(PASTA, "dados", "a_conferir.json")   # alterados, ainda não vistos no jogo
    site_rosters: str = os.path.join(REFERENCIA, "site_rosters.tsv")    # alvo: overall do site Fc25_Draft
    site_times: str = os.path.join(REFERENCIA, "site_times.json")
    site_url: str = "https://cbfv-app.onrender.com"
    ligacoes: str = os.path.join(PASTA, "dados", "ligacoes.json")
    site_cache: str = os.path.join(PASTA, "dados", "site_cache.json")
    # Evoluções do site já gravadas no save e jogadores cujos atributos ainda não foram mandados ao site.
    evolucoes: str = os.path.join(PASTA, "dados", "evolucoes_site.json")
    # Último sorteio da liga de base gravado no save (times, formações, titulares e reservas).
    liga_base: str = os.path.join(PASTA, "dados", "liga_base.json")
    # Formações do site aprendidas do save (bytes da formação no jogo e lugar de cada posição do site).
    formacoes_jogo: str = os.path.join(PASTA, "dados", "formacoes_jogo.json")
    # Nomes de processo (minúsculos, sem .exe) que impedem a gravação.
    processos_proibidos: tuple = field(default=("pes2021", "player data editor"))

    @property
    def pasta_banco(self):
        return os.path.dirname(self.banco)

    @property
    def team_bin(self):
        return os.path.join(self.pasta_banco, "Team.bin")
