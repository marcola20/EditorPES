# -*- coding: utf-8 -*-
"""Leitor de arquivos .cpk (CRI) do PES — só leitura. Lista e extrai arquivos (com descompressão CRILAYLA).

    python ferramentas\\cpk.py "D:\\...\\My Faces.cpk" listar [filtro]
    python ferramentas\\cpk.py "D:\\...\\My Faces.cpk" extrair <caminho no cpk> <destino>
"""
import os
import struct
import sys


def _utf(buf):
    """Tabela @UTF -> lista de dicts."""
    if buf[:4] != b"@UTF":
        raise ValueError("tabela @UTF não encontrada (cpk criptografado?)")
    tam, rows_off, strings_off, data_off, _nome, ncols, row_len, nrows = struct.unpack_from(">IIIIIHHI", buf, 4)
    base = 8
    strings = buf[base + strings_off:base + data_off]

    def texto(off):
        fim = strings.index(b"\0", off)
        return strings[off:fim].decode("utf-8", "replace")

    tipos = {0: (">B", 1), 1: (">b", 1), 2: (">H", 2), 3: (">h", 2), 4: (">I", 4), 5: (">i", 4), 6: (">Q", 8),
             7: (">q", 8), 8: (">f", 4), 0xA: (">I", 4), 0xB: (">II", 8)}
    cols = []
    pos = 32
    for _ in range(ncols):
        flags = buf[pos]
        nome = texto(struct.unpack_from(">I", buf, pos + 1)[0])
        pos += 5
        armaz, tipo = flags & 0xF0, flags & 0x0F
        const = None
        if armaz == 0x30:   # valor constante na definição da coluna
            fmt, n = tipos[tipo]
            const = struct.unpack_from(fmt, buf, pos)
            const = texto(const[0]) if tipo == 0xA else const[0]
            pos += n
        cols.append((nome, armaz, tipo, const))
    linhas = []
    for r in range(nrows):
        p = base + rows_off + r * row_len
        linha = {}
        for nome, armaz, tipo, const in cols:
            if armaz == 0x50:
                fmt, n = tipos[tipo]
                v = struct.unpack_from(fmt, buf, p)
                p += n
                linha[nome] = texto(v[0]) if tipo == 0xA else (v if tipo == 0xB else v[0])
            elif armaz == 0x30:
                linha[nome] = const
            else:
                linha[nome] = None
        linhas.append(linha)
    return linhas


def _crilayla(dados):
    """Descompressão CRILAYLA (algoritmo público usado pelos cpk da CRI)."""
    if dados[:8] != b"CRILAYLA":
        return dados
    tam_desc, tam_comp = struct.unpack_from("<II", dados, 8)
    cabecalho = dados[16 + tam_comp:16 + tam_comp + 0x100]
    saida = bytearray(tam_desc + 0x100)
    saida[:0x100] = cabecalho
    comp = dados[16:16 + tam_comp]
    pos_bits = [len(comp) * 8]

    def ler(n):
        v = 0
        for _ in range(n):
            pos_bits[0] -= 1
            byte = comp[pos_bits[0] >> 3]
            v = (v << 1) | ((byte >> (pos_bits[0] & 7)) & 1)   # de trás para frente, bit mais alto primeiro
        return v

    escrito = 0
    fim = len(saida) - 1
    while escrito < tam_desc:
        if ler(1):
            ref = fim - escrito + ler(13) + 3
            n = 3
            tamanhos = [2, 3, 5, 8]
            nivel = 0
            while True:
                bits = tamanhos[min(nivel, 3)]
                v = ler(bits)
                n += v
                if v != (1 << bits) - 1:
                    break
                nivel += 1
            for _ in range(n):
                saida[fim - escrito] = saida[ref]
                ref -= 1
                escrito += 1
        else:
            saida[fim - escrito] = ler(8)
            escrito += 1
    return bytes(saida)


class Cpk:
    def __init__(self, caminho):
        self.caminho = caminho
        self.f = open(caminho, "rb")
        cab = self.f.read(0x800)
        if cab[:4] != b"CPK ":
            raise ValueError("não é um cpk")
        info = _utf(cab[0x10:])[0]
        self.toc_off, self.content_off = info["TocOffset"], info["ContentOffset"]
        self.f.seek(self.toc_off)
        toc = self.f.read(16)
        tam = struct.unpack_from("<Q", toc, 8)[0]
        self.arquivos = _utf(self.f.read(tam))
        base = min(self.toc_off, self.content_off)
        for a in self.arquivos:
            a["offset_real"] = a["FileOffset"] + base
            a["caminho"] = (a["DirName"] + "/" if a.get("DirName") else "") + a["FileName"]

    def ler(self, arquivo):
        self.f.seek(arquivo["offset_real"])
        dados = self.f.read(arquivo["FileSize"])
        return _crilayla(dados) if arquivo["ExtractSize"] != arquivo["FileSize"] else dados


if __name__ == "__main__":
    c = Cpk(sys.argv[1])
    if sys.argv[2] == "listar":
        filtro = sys.argv[3] if len(sys.argv) > 3 else ""
        for a in c.arquivos:
            if filtro in a["caminho"]:
                print(a["caminho"], a["FileSize"], a["ExtractSize"])
    elif sys.argv[2] == "extrair":
        a = next(x for x in c.arquivos if x["caminho"] == sys.argv[3])
        os.makedirs(os.path.dirname(os.path.abspath(sys.argv[4])), exist_ok=True)
        open(sys.argv[4], "wb").write(c.ler(a))
        print("extraído", sys.argv[4])
