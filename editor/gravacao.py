# -*- coding: utf-8 -*-
"""Ler e gravar o save/banco com as regras de segurança do CONTEXTO.md:

1. PES2021 e Player Data Editor fechados (o jogo aberto regrava o EDIT com o que tem na memória).
2. Save e banco não podem ter mudado desde a leitura.
3. Backup com data/hora (EDIT e Player.bin) antes de substituir.
4. Criptografar, descriptografar de novo e comparar antes de substituir.
5. Mudança só na área de jogadores do save (< 0x9d4648).
"""
import datetime
import os
import shutil
import subprocess
import tempfile

from .formato import FIM_JOGADORES, INICIO_JOGADORES, comprimir_pesdb, descomprimir_pesdb

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErroGravacao(Exception):
    pass


class ArquivoMudou(ErroGravacao):
    """O save ou o Player.bin mudou no disco depois da leitura (ex.: o jogo gravou ao fechar)."""


def processos_abertos(cfg):
    """Nomes dos processos abertos que impedem gravar (PES2021, Player Data Editor)."""
    r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                       creationflags=SEM_JANELA, errors="replace")
    if r.returncode != 0:
        raise ErroGravacao("Não consegui listar os processos do Windows (tasklist).")
    achados = set()
    for linha in r.stdout.splitlines():
        nome = linha.split('","')[0].strip('"')
        base = nome.lower().removesuffix(".exe")
        if any(p in base for p in cfg.processos_proibidos):
            achados.add(nome)
    return sorted(achados)


FERRAMENTAS = ("decrypter21.exe", "encrypter21.exe")
ERRO_VIRUS = 225  # ERROR_VIRUS_INFECTED: o antivírus barrou o programa ao rodar


def texto_antivirus(caminho, sumiu, ao_abrir=False):
    """Explica o que fazer quando o Windows Defender tira de cena o encrypter/decrypter do Player Data Editor."""
    exe = os.path.basename(caminho)
    como = "tirou de lá (quarentena)" if sumiu else "bloqueou ao rodar"
    situacao = "Dá para editar, mas só vai gravar depois de liberar." if ao_abrir else "Nada foi gravado."
    depois = "" if ao_abrir else " Depois grave de novo."
    return (f"O antivírus {como} o {exe}, que o editor usa para abrir e gravar o save. {situacao}\n\n"
            "Para liberar, na Segurança do Windows:\n"
            f"1. Histórico de proteção → item \"Ameaça em quarentena\" do {exe} → Ações → Restaurar.\n"
            "2. Para não ser pego de novo: Proteção contra vírus e ameaças → Gerenciar configurações → "
            f"Exclusões → Adicionar exclusão → Arquivo → escolha o {exe}.{depois}\n\nArquivo: {caminho}")


def ferramentas_faltando(cfg):
    """Caminhos do decrypter/encrypter que sumiram da pasta Lib do Player Data Editor."""
    return [p for p in (os.path.join(cfg.lib, n) for n in FERRAMENTAS) if not os.path.isfile(p)]


def _rodar(cfg, exe, *args, cwd):
    caminho = os.path.join(cfg.lib, exe)
    if not os.path.exists(caminho):
        if any(os.path.isfile(os.path.join(cfg.lib, n)) for n in FERRAMENTAS if n != exe):
            raise ErroGravacao(texto_antivirus(caminho, sumiu=True))
        raise ErroGravacao(f"Não achei {caminho}")
    try:
        r = subprocess.run([caminho, *args], cwd=cwd, capture_output=True, text=True, creationflags=SEM_JANELA,
                           errors="replace")
    except OSError as e:
        if getattr(e, "winerror", None) == ERRO_VIRUS:
            raise ErroGravacao(texto_antivirus(caminho, sumiu=False)) from e
        raise
    if r.returncode != 0:
        raise ErroGravacao(f"Erro rodando {exe}: {r.stdout}{r.stderr}")


def descriptografar_bytes(cfg, edit_bytes, pasta):
    """Descriptografa `edit_bytes` dentro de `pasta` e devolve o caminho da pasta out/."""
    with open(os.path.join(pasta, "EDIT00000000"), "wb") as f:
        f.write(edit_bytes)
    _rodar(cfg, "decrypter21.exe", "EDIT00000000", "out", cwd=pasta)
    out = os.path.join(pasta, "out")
    if not os.path.exists(os.path.join(out, "data.dat")):
        raise ErroGravacao("O decrypter não gerou out/data.dat")
    return out


def ler_tudo(cfg):
    """Lê save (bruto + data.dat) e banco (bruto + descomprimido)."""
    with open(cfg.save, "rb") as f:
        save_raw = f.read()
    with tempfile.TemporaryDirectory(prefix="editorpes_") as tmp:
        with open(os.path.join(descriptografar_bytes(cfg, save_raw, tmp), "data.dat"), "rb") as f:
            data = f.read()
    with open(cfg.banco, "rb") as f:
        banco_raw = f.read()
    return save_raw, data, banco_raw, descomprimir_pesdb(banco_raw)


def _ler(caminho):
    with open(caminho, "rb") as f:
        return f.read()


def _substituir(caminho, conteudo):
    """Escreve num arquivo temporário ao lado e troca de uma vez; depois confere o que ficou no disco."""
    tmp = caminho + ".editorpes_tmp"
    with open(tmp, "wb") as f:
        f.write(conteudo)
    os.replace(tmp, caminho)
    if _ler(caminho) != conteudo:
        raise ErroGravacao(f"O arquivo gravado não confere: {caminho}")


def gravar(cfg, save_raw_lido, data_lido, data_novo, banco_raw_lido, banco_lido, banco_novo, rotulo="",
           regioes_extra=()):
    """Grava as mudanças. Devolve dict com os backups criados. Nada é substituído se alguma checagem falhar.
    regioes_extra = [(início, fim)] do save que também podem mudar (elencos e táticas, nas transferências)."""
    muda_save = bytes(data_novo) != bytes(data_lido)
    muda_banco = bytes(banco_novo) != bytes(banco_lido)
    if not muda_save and not muda_banco:
        raise ErroGravacao("Não há alterações para gravar.")

    # 1. jogo/editor fechados
    abertos = processos_abertos(cfg)
    if abertos:
        raise ErroGravacao("Feche antes de gravar: " + ", ".join(abertos))

    # 2. nada mudou no disco desde a leitura
    if _ler(cfg.save) != save_raw_lido:
        raise ArquivoMudou("O save mudou desde que o editor leu (o jogo gravou?). Clique em Recarregar.")
    if _ler(cfg.banco) != banco_raw_lido:
        raise ArquivoMudou("O Player.bin mudou desde que o editor leu. Clique em Recarregar.")

    # 5. só a área de jogadores
    if len(data_novo) != len(data_lido) or len(banco_novo) != len(banco_lido):
        raise ErroGravacao("Tamanho do save/banco mudou — não gravo.")
    if muda_save:
        permitidas = sorted([(INICIO_JOGADORES, FIM_JOGADORES), *regioes_extra])
        pos = 0
        for ini, fim in permitidas + [(len(data_lido), len(data_lido))]:
            if bytes(data_novo[pos:ini]) != bytes(data_lido[pos:ini]):
                raise ErroGravacao("Mudança fora das áreas permitidas do save (jogadores/elencos/táticas) — não gravo.")
            pos = max(pos, fim)

    with tempfile.TemporaryDirectory(prefix="editorpes_") as tmp:
        # 4. criptografa, descriptografa de novo e compara
        edit_novo = None
        if muda_save:
            out = descriptografar_bytes(cfg, save_raw_lido, tmp)
            with open(os.path.join(out, "data.dat"), "wb") as f:
                f.write(data_novo)
            _rodar(cfg, "encrypter21.exe", "out", "EDIT_novo", cwd=tmp)
            _rodar(cfg, "decrypter21.exe", "EDIT_novo", "check", cwd=tmp)
            if _ler(os.path.join(tmp, "check", "data.dat")) != bytes(data_novo):
                raise ErroGravacao("O save criptografado não confere ao descriptografar — não gravo.")
            edit_novo = _ler(os.path.join(tmp, "EDIT_novo"))
        banco_raw_novo = comprimir_pesdb(banco_raw_lido, banco_novo) if muda_banco else None

        # 3. backups (sempre os dois, como nos scripts de referência)
        os.makedirs(cfg.backups, exist_ok=True)
        agora = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        sufixo = f"_{rotulo}" if rotulo else ""
        bkp_save = os.path.join(cfg.backups, f"EDIT00000000_{agora}{sufixo}")
        bkp_banco = os.path.join(cfg.backups, f"Player.bin_{agora}{sufixo}")
        shutil.copy2(cfg.save, bkp_save)
        shutil.copy2(cfg.banco, bkp_banco)
        if _ler(bkp_save) != save_raw_lido or _ler(bkp_banco) != banco_raw_lido:
            raise ErroGravacao("Backup não confere — não gravo.")

        # 1 de novo, logo antes de substituir
        abertos = processos_abertos(cfg)
        if abertos:
            raise ErroGravacao("Feche antes de gravar: " + ", ".join(abertos))
        if edit_novo is not None:
            _substituir(cfg.save, edit_novo)
        if banco_raw_novo is not None:
            _substituir(cfg.banco, banco_raw_novo)

    return {"save": bkp_save, "banco": bkp_banco, "gravou_save": muda_save, "gravou_banco": muda_banco}
