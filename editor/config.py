# -*- coding: utf-8 -*-
"""Caminhos usados pelo editor. Os testes criam um Config apontando para cópias temporárias.

Os caminhos que mudam de um PC para outro (save, pasta do PES, Player Data Editor, backups) ficam em caminhos.ini,
que NÃO vai para o git: cada PC tem o seu (modelo: caminhos.exemplo.ini). Sem ele valem os padrões abaixo, e o
save é procurado sozinho em Documentos\\KONAMI.
"""
import configparser
import glob
import os
from dataclasses import dataclass, field

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCIA = os.path.join(PASTA, "referencia")
ARQUIVO_CAMINHOS = os.path.join(PASTA, "caminhos.ini")

PADRAO_PASTA_PES = r"C:\Program Files (x86)\eFootball PES 2021"
PADRAO_PLAYER_DATA_EDITOR = r"C:\PES2021 Player Data Editor"
BANCO_NO_PATCH = r"PES 2009 Remake\livecpk\PES 2008\Database\common\etc\pesdb\Player.bin"
SAVES = r"%USERPROFILE%\Documents\KONAMI\eFootball PES 2021 SEASON UPDATE\*\save\EDIT00000000"


def ler_caminhos(arquivo=ARQUIVO_CAMINHOS):
    """[caminhos] do caminhos.ini: chave -> caminho ("~" e %VARIAVEL% valem). Sem arquivo: {}."""
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(arquivo, encoding="utf-8")
    if not ini.has_section("caminhos"):
        return {}
    return {k: os.path.expanduser(os.path.expandvars(v.strip().strip('"')))
            for k, v in ini["caminhos"].items() if v.strip()}


def ler_modo(arquivo=ARQUIVO_CAMINHOS):
    """[editor] modo do caminhos.ini. "completo" = tudo (o PC de quem cuida do save e do site); qualquer outra
    coisa, ou nada, = restrito: só Escalações do site, Conferir transferências, Recarregar e Gravar, e o editor
    não manda nada ao site."""
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(arquivo, encoding="utf-8")
    return ini.get("editor", "modo", fallback="restrito").strip().lower()


def achar_save():
    """O EDIT00000000 em Documentos\\KONAMI (a pasta do meio é o número da conta). Mais de um: o mais recente."""
    achados = glob.glob(os.path.expandvars(SAVES))
    return max(achados, key=os.path.getmtime) if achados else os.path.expandvars(SAVES)


_C = ler_caminhos()


@dataclass
class Config:
    save: str = _C.get("save") or achar_save()
    banco: str = os.path.join(_C.get("pasta_pes", PADRAO_PASTA_PES), BANCO_NO_PATCH)
    # decrypter21.exe / encrypter21.exe, do PES2021 Player Data Editor
    lib: str = os.path.join(_C.get("pasta_player_data_editor", PADRAO_PLAYER_DATA_EDITOR), "Data", "Lib")
    backups: str = _C.get("backups") or os.path.join(PASTA, "backups")
    completo: bool = ler_modo() == "completo"   # False = modo restrito (outro PC)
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
    # Rodízio da base: os 11 que o editor gravou no save em cada rodada (conta quem já começou jogando).
    rodizio_base: str = os.path.join(PASTA, "dados", "rodizio_base.json")
    # Nomes de processo (minúsculos, sem .exe) que impedem a gravação.
    processos_proibidos: tuple = field(default=("pes2021", "player data editor"))

    @property
    def pasta_banco(self):
        return os.path.dirname(self.banco)

    @property
    def team_bin(self):
        return os.path.join(self.pasta_banco, "Team.bin")
