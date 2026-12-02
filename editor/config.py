# -*- coding: utf-8 -*-
"""Caminhos usados pelo editor. Os testes criam um Config apontando para cópias temporárias.

Os caminhos que mudam de um PC para outro (save, pasta do PES, Player Data Editor, backups) ficam em caminhos.ini,
que NÃO vai para o git: cada PC tem o seu. Na primeira vez ele é criado a partir de caminhos.exemplo.ini; o save
é procurado sozinho em Documentos\\KONAMI (o Documentos de verdade, mesmo no OneDrive ou em outro disco), e o que
não for achado a janela do editor pergunta e grava aqui (app.conferir_caminhos).
"""
import configparser
import glob
import os
import shutil
from dataclasses import dataclass, field

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCIA = os.path.join(PASTA, "referencia")
ARQUIVO_CAMINHOS = os.path.join(PASTA, "caminhos.ini")
ARQUIVO_EXEMPLO = os.path.join(PASTA, "caminhos.exemplo.ini")

PADRAO_PASTA_PES = r"C:\Program Files (x86)\eFootball PES 2021"
PADRAO_PLAYER_DATA_EDITOR = r"C:\PES2021 Player Data Editor"
BANCO_NO_PATCH = r"PES 2009 Remake\livecpk\PES 2008\Database\common\etc\pesdb\Player.bin"
SAVE_EM_DOCUMENTOS = r"KONAMI\eFootball PES 2021 SEASON UPDATE\*\save\EDIT00000000"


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
    coisa, ou nada, = restrito: só Escalações do site, Conferir transferências, Recarregar e Gravar, e do site o
    editor só marca as escalações aplicadas no jogo como vistas."""
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(arquivo, encoding="utf-8")
    return ini.get("editor", "modo", fallback="restrito").strip().lower()


def pasta_documentos():
    """A pasta Documentos de verdade, pelo Windows: vale também quando ela está no OneDrive ou em outro disco."""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        u = uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7")   # FOLDERID_Documents
        guid = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        caminho = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(caminho)) == 0:
            pasta = caminho.value
            ctypes.windll.ole32.CoTaskMemFree(caminho)
            return pasta
    except (AttributeError, OSError, ValueError):
        pass
    return os.path.expandvars(r"%USERPROFILE%\Documents")


def pastas_documentos():
    """Onde o Documentos pode estar: a do Windows primeiro, depois os lugares comuns (OneDrive em pt/en)."""
    candidatas = [pasta_documentos(), os.path.expandvars(r"%USERPROFILE%\Documents")]
    for base in (os.environ.get("OneDrive"), os.environ.get("OneDriveConsumer"),
                 os.path.expandvars(r"%USERPROFILE%\OneDrive")):
        if base:
            candidatas += [os.path.join(base, "Documents"), os.path.join(base, "Documentos")]
    vistas = []
    for c in candidatas:
        if c and os.path.normcase(c) not in map(os.path.normcase, vistas):
            vistas.append(c)
    return vistas


def achar_save():
    """O EDIT00000000 em Documentos\\KONAMI (a pasta do meio é o número da conta). Mais de um: o mais recente.
    Não achou: devolve onde ele estaria no Documentos do Windows (o editor pergunta onde está)."""
    achados = []
    for docs in pastas_documentos():
        achados += glob.glob(os.path.join(docs, SAVE_EM_DOCUMENTOS))
    if achados:
        return max(achados, key=os.path.getmtime)
    return os.path.join(pasta_documentos(), SAVE_EM_DOCUMENTOS.replace("*", "<conta>"))


def garantir_caminhos_ini():
    """Primeira vez neste PC: cria o caminhos.ini a partir do modelo (é só ajustar o que faltar)."""
    if not os.path.exists(ARQUIVO_CAMINHOS) and os.path.exists(ARQUIVO_EXEMPLO):
        shutil.copyfile(ARQUIVO_EXEMPLO, ARQUIVO_CAMINHOS)


def salvar_caminho(chave, valor, arquivo=ARQUIVO_CAMINHOS):
    """Grava `chave = valor` na seção [caminhos] do caminhos.ini, mantendo os comentários do arquivo."""
    linhas = open(arquivo, encoding="utf-8").read().splitlines() if os.path.exists(arquivo) else []
    secao, feito, inicio = None, False, None
    for i, linha in enumerate(linhas):
        t = linha.strip()
        if t.startswith("[") and t.endswith("]"):
            secao = t[1:-1].strip().lower()
            if secao == "caminhos":
                inicio = i
            continue
        if secao == "caminhos" and not t.startswith("#") and t.split("=", 1)[0].strip().lower() == chave:
            linhas[i] = f"{chave} = {valor}"
            feito = True
            break
    if not feito:
        if inicio is None:
            linhas = ["[caminhos]", f"{chave} = {valor}", ""] + linhas
        else:
            linhas.insert(inicio + 1, f"{chave} = {valor}")
    with open(arquivo, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")


garantir_caminhos_ini()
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
