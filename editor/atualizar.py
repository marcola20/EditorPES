# -*- coding: utf-8 -*-
"""Atualiza o editor instalado (o zip baixado das releases do GitHub) para a última versão publicada.

O botão "Atualizar" da janela usa procurar() ao abrir e aplicar() quando clicado (igual ao Auto_PES21).

Só mexe nos arquivos de CÓDIGO: os que estão no MANIFESTO.txt da versão nova (a lista que o empacotar.py grava,
igual aos arquivos do git). O que é deste PC (caminhos.ini, dados/site.json, backups, o Python do pacote) nunca
está nessa lista e, por garantia, também está em NUNCA_SOBRESCREVER/PASTAS_NUNCA.

Na pasta de desenvolvimento (checkout do git) não faz nada: ali quem atualiza é o git, e quem publica é você.
"""
import json
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPOSITORIO = "marcola20/EditorPES"
URL_ULTIMA = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
URL_RELEASES = f"https://github.com/{REPOSITORIO}/releases/latest"
NOME_PACOTE_CODIGO = "codigo.zip"     # asset da release só com o código

PASTA_PROJETO = Path(__file__).resolve().parent.parent
ARQUIVO_VERSAO = PASTA_PROJETO / "VERSAO"
ARQUIVO_MANIFESTO = PASTA_PROJETO / "MANIFESTO.txt"
ARQUIVO_PYTHON = "VERSAO_PYTHON"             # versão do Python que foi junto no pacote

SEGUNDOS_TIMEOUT = 30

NUNCA_SOBRESCREVER = {"caminhos.ini", "dados/site.json", "dados/site_cache.json"}
PASTAS_NUNCA = ("python/", "backups/", ".git/")


class ErroAtualizacao(Exception):
    pass


def versao_local():
    """'dev' na pasta de desenvolvimento (sem VERSAO, que só o pacote tem)."""
    try:
        return ARQUIVO_VERSAO.read_text(encoding="utf-8").strip() or "dev"
    except OSError:
        return "dev"


def e_desenvolvimento():
    return (PASTA_PROJETO / ".git").exists() or versao_local() == "dev"


def _numeros(versao):
    """'v1.10.2' -> (1, 10, 2). Compara número a número: 1.10 é maior que 1.9."""
    partes = []
    for parte in versao.strip().lstrip("vV").split("."):
        digitos = "".join(c for c in parte if c.isdigit())
        partes.append(int(digitos) if digitos else 0)
    return tuple(partes)


def _pedir(url, aceitar="application/vnd.github+json"):
    pedido = urllib.request.Request(url, headers={"User-Agent": "EditorPES", "Accept": aceitar})
    return urllib.request.urlopen(pedido, timeout=SEGUNDOS_TIMEOUT)


def procurar():
    """{"local", "nova" (ou None), "notas", "pode_aplicar", "motivo", "url"}. Nunca levanta erro: sem internet ou
    sem release, só não há versão nova."""
    local = versao_local()
    resposta = {"local": local, "nova": None, "notas": "", "pode_aplicar": False, "motivo": ""}
    if e_desenvolvimento():
        resposta["motivo"] = "pasta de desenvolvimento (atualize pelo git)"
        return resposta
    try:
        with _pedir(URL_ULTIMA) as r:
            release = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        resposta["motivo"] = "nenhuma versão publicada ainda" if erro.code == 404 else f"GitHub respondeu {erro.code}"
        return resposta
    except (OSError, ValueError) as erro:
        resposta["motivo"] = f"sem contato com o GitHub ({erro})"
        return resposta

    nova = str(release.get("tag_name") or "").lstrip("vV")
    if not nova or _numeros(nova) <= _numeros(local):
        return resposta
    asset = next((a for a in release.get("assets") or [] if a.get("name") == NOME_PACOTE_CODIGO), None)
    resposta.update(nova=nova, notas=str(release.get("body") or "").strip()[:3000])
    if asset is None:
        resposta["motivo"] = f"a versão {nova} só tem o pacote completo: baixe em {URL_RELEASES}"
        return resposta
    resposta.update(pode_aplicar=True, url=asset["browser_download_url"])
    return resposta


def _seguro(relativo):
    """Caminho do zip que pode ser gravado na pasta do editor."""
    if not relativo or relativo.startswith(("/", "\\")) or ":" in relativo:
        return False
    partes = Path(relativo).parts
    if ".." in partes:
        return False
    rel = "/".join(partes)
    if rel in NUNCA_SOBRESCREVER:
        return False
    return not any(rel == p.rstrip("/") or rel.startswith(p) for p in PASTAS_NUNCA)


def _ler_manifesto(caminho):
    try:
        texto = caminho.read_text(encoding="utf-8")
    except OSError:
        return []
    return [linha.strip() for linha in texto.splitlines() if linha.strip()]


def _python_maior_menor(texto):
    return _numeros(texto)[:2]


def aplicar_zip(zip_codigo, falar=print):
    """Aplica um codigo.zip já baixado. Devolve a versão instalada. Confere o zip inteiro antes de trocar."""
    with tempfile.TemporaryDirectory(prefix="editorpes_") as temp:
        temp = Path(temp)
        try:
            with zipfile.ZipFile(zip_codigo) as z:
                z.extractall(temp)
        except zipfile.BadZipFile:
            raise ErroAtualizacao("o arquivo baixado não é um zip válido")

        manifesto = _ler_manifesto(temp / "MANIFESTO.txt")
        versao = (temp / "VERSAO").read_text(encoding="utf-8").strip() if (temp / "VERSAO").is_file() else ""
        if not manifesto or not versao or "EditorPES.pyw" not in manifesto:
            raise ErroAtualizacao("o pacote veio incompleto (sem MANIFESTO, VERSAO ou EditorPES.pyw)")
        faltando = [n for n in manifesto if not (temp / n).is_file()]
        if faltando:
            raise ErroAtualizacao(f"o pacote veio sem {len(faltando)} arquivo(s), ex.: {faltando[0]}")
        # O Python do pacote não é trocado (está em uso). Versão nova com outro Python (3.14 -> 3.15): zip completo.
        if (temp / ARQUIVO_PYTHON).is_file():
            precisa = (temp / ARQUIVO_PYTHON).read_text(encoding="utf-8").strip()
            if _python_maior_menor(precisa) != tuple(sys.version_info[:2]):
                raise ErroAtualizacao(f"a versão {versao} usa o Python {precisa}: baixe o zip completo em "
                                      f"{URL_RELEASES} e descompacte por cima")

        antigos = set(_ler_manifesto(ARQUIVO_MANIFESTO))
        trocados = 0
        for nome in manifesto + ["MANIFESTO.txt", "VERSAO", ARQUIVO_PYTHON]:
            if not (temp / nome).is_file():
                continue
            if not _seguro(nome):
                falar(f"  (pulei {nome}: é deste PC)")
                continue
            destino = PASTA_PROJETO / nome
            destino.parent.mkdir(parents=True, exist_ok=True)
            novo = destino.with_name(destino.name + ".novo")
            shutil.copyfile(temp / nome, novo)
            novo.replace(destino)
            trocados += 1

        # Arquivo de código que saiu da versão nova: apaga. Só os que estavam no manifesto antigo.
        for nome in sorted(antigos - set(manifesto)):
            caminho = PASTA_PROJETO / nome
            if _seguro(nome) and caminho.is_file():
                caminho.unlink()
                falar(f"  removido: {nome}")

    falar(f"Versão {versao} instalada ({trocados} arquivo(s)).")
    return versao


def aplicar(info=None, falar=print):
    """Baixa o codigo.zip da última release e aplica. Devolve a versão."""
    if e_desenvolvimento():
        raise ErroAtualizacao("esta é a pasta de desenvolvimento: atualize pelo git")
    info = info or procurar()
    if not info.get("pode_aplicar"):
        raise ErroAtualizacao(info.get("motivo") or "não há versão nova")
    falar(f"Baixando a versão {info['nova']}...")
    with tempfile.TemporaryDirectory(prefix="editorpes_") as temp:
        destino = Path(temp) / NOME_PACOTE_CODIGO
        try:
            with _pedir(info["url"], aceitar="application/octet-stream") as r, open(destino, "wb") as f:
                shutil.copyfileobj(r, f)
        except OSError as erro:
            raise ErroAtualizacao(f"não consegui baixar a versão nova: {erro}")
        return aplicar_zip(destino, falar)
