# -*- coding: utf-8 -*-
"""Leitura e escrita dos registros do save (data.dat) e do banco do patch (Player.bin / Team.bin).

Tudo aqui trabalha só com bytes já descriptografados/descomprimidos; nada toca em disco.
Formatos descritos em CONTEXTO.md.
"""
import struct
import zlib
from dataclasses import dataclass

REG = 312                   # registro de jogador (igual no save e no banco)
INICIO_JOGADORES = 124      # save: 1º jogador
FIM_JOGADORES = 0x9D4648    # save: começo dos elencos (mudança de atributo só antes disso)
INICIO_ELENCOS = 0x9D4648
TAM_ELENCO = 284            # time u32 + 40 ids u32 + 40 camisas u16 + 40 bytes de marcação
INICIO_TATICAS = 0xA09880
TAM_TATICA = 628
TAM_TIME = 1532             # Team.bin

# (sigla, nome na tela, bit no banco [6 bits, valor-40], bit no save [7 bits, valor real]).
# A ordem é a da fórmula de overall (formula_pes21.json).
ATRIBUTOS = [
    ("OA", "Talento Ofensivo", 370, 112), ("BC", "Controle de Bola", 281, 119), ("DRI", "Drible", 352, 320),
    ("TIG", "Condução Firme", 416, 128), ("LP", "Passe Rasteiro", 263, 135), ("LOF", "Passe Alto", 402, 142),
    ("FIN", "Finalização", 396, 149), ("HEA", "Cabeceio", 288, 302), ("PK", "Bola Parada", 250, 160),
    ("CUR", "Curva", 332, 167),
    ("SPD", "Velocidade", 306, 174), ("ACC", "Aceleração", 344, 181), ("KP", "Força do Chute", 358, 365),
    ("JMP", "Impulsão", 294, 192), ("PHY", "Contato Físico", 390, 199), ("BAL", "Equilíbrio", 376, 206),
    ("STA", "Resistência", 338, 213),
    ("DA", "Talento Defensivo", 275, 288), ("BW", "Desarme", 312, 224), ("AGG", "Agressividade", 384, 231),
    ("GKA", "Talento de Goleiro", 326, 238), ("GKC", "Firmeza do Goleiro", 364, 245),
    ("GKCL", "Afastamento do Goleiro", 269, 295), ("GKR", "Reflexos do Goleiro", 320, 358),
    ("GKRE", "Alcance do Goleiro", 300, 256),
]
SIGLAS = [a[0] for a in ATRIBUTOS]
IDX = {s: i for i, s in enumerate(SIGLAS)}
GRUPOS_TELA = [("Ataque", range(0, 10)), ("Físico", range(10, 17)), ("Defesa", range(17, 20)),
               ("Goleiro", range(20, 25))]
MIN_ATRIB, MAX_ATRIB = 40, 99

POSICOES = ["GK", "CB", "LB", "RB", "DMF", "CMF", "LMF", "RMF", "AMF", "LWF", "RWF", "SS", "CF"]
POSICOES_PT = ["GOL", "ZAG", "LE", "LD", "VOL", "MC", "ME", "MD", "MEI", "PE", "PD", "SA", "CA"]

# Código gravado = índice (0 = nenhum), na ordem da tela do jogo.
ESTILOS = ["-", "Oportunista", "Desmarcador", "Homem de Área", "Pivô", "Armador Criativo", "Ponta Prolífico",
           "Ala Móvel", "Especialista em Cruzamentos", "Camisa 10 Clássico", "Meia Infiltrador", "Box-to-Box",
           "Âncora", "Destruidor", "Maestro", "Lateral Ofensivo", "Lateral Defensivo", "Lateral Finalizador",
           "Atacante Extra", "Construtor", "Goleiro Ofensivo", "Goleiro Defensivo"]

# campo -> (bit, largura, soma na leitura)
CAMPOS_SAVE = {"pos": (269, 4, 0), "estilo": (274, 5, 0), "idade": (263, 6, 0), "altura": (80, 8, 0),
               "peso": (88, 7, 0), "perna": (381, 1, 0), "pe_uso": (126, 2, 1), "pe_prec": (318, 2, 1)}
CAMPOS_BANCO = {"pos": (434, 4, 0), "estilo": (155, 5, 0), "idade": (408, 5, 15), "altura": (216, 7, 100),
                "peso": (256, 7, 30), "perna": (514, 1, 0), "pe_uso": (454, 2, 1), "pe_prec": (462, 2, 1)}


def bits(v, bit, larg):
    return (v >> bit) & ((1 << larg) - 1)


def registro(buf, off):
    return int.from_bytes(buf[off:off + REG], "little")


def escrever_bits(buf, off, bit, larg, valor):
    if not 0 <= valor < (1 << larg):
        raise ValueError(f"valor {valor} não cabe em {larg} bits")
    v = registro(buf, off)
    mask = ((1 << larg) - 1) << bit
    buf[off:off + REG] = ((v & ~mask) | (valor << bit)).to_bytes(REG, "little")


def atributos_save(v):
    return [bits(v, s, 7) for _, _, _, s in ATRIBUTOS]


def atributos_banco(v):
    return [bits(v, b, 6) + 40 for _, _, b, _ in ATRIBUTOS]


def ficha_real(valores):
    """Fichas "de enfeite" do save têm (quase) todos os atributos iguais; aí o jogo usa o banco."""
    return len(set(valores[:20])) > 3


def nome_utf8(raw):
    return raw.split(b"\0")[0].decode("utf-8", "replace")


# ---------------------------------------------------------------- jogadores

def indice_save(data):
    """pid -> offset de cada registro de jogador do save."""
    idx = {}
    o = INICIO_JOGADORES
    while o + REG <= FIM_JOGADORES:
        pid = struct.unpack_from("<I", data, o)[0]
        if pid == 0 and not data[o + 54:o + 115].strip(b"\0"):
            break
        idx[pid] = o
        o += REG
    return idx


def indice_banco(pl):
    return {struct.unpack_from("<I", pl, k * REG + 8)[0]: k * REG for k in range(len(pl) // REG)}


@dataclass
class Jogador:
    id: int
    nome: str
    fonte: str            # "save" ou "banco": qual ficha o jogo usa
    off: int              # offset do registro na fonte
    pos: int
    estilo: int
    idade: int
    altura: int
    peso: int
    perna: int            # 1 = esquerda
    atributos: list       # 25 valores reais, na ordem de ATRIBUTOS (como estão gravados)
    pe_uso: int = 1       # pé fraco: uso e precisão (1-4) — entram no overall
    pe_prec: int = 1

    @property
    def pe(self):
        return self.pe_uso, self.pe_prec

    @property
    def pos_pt(self):
        return POSICOES_PT[self.pos] if self.pos < len(POSICOES_PT) else str(self.pos)

    @property
    def estilo_nome(self):
        return ESTILOS[self.estilo] if self.estilo < len(ESTILOS) else str(self.estilo)


def _campos(v, campos):
    return {k: bits(v, b, w) + s for k, (b, w, s) in campos.items()}


def montar_jogadores(data, pl, idx_save=None, idx_banco=None):
    """Um Jogador por id, com a ficha que o jogo usa (a do save quando é real; senão a do banco)."""
    idx_save = idx_save if idx_save is not None else indice_save(data)
    idx_banco = idx_banco if idx_banco is not None else indice_banco(pl)
    out = {}
    for pid, o in idx_banco.items():
        v = registro(pl, o)
        out[pid] = Jogador(pid, nome_utf8(pl[o + 251:o + 312]), "banco", o, atributos=atributos_banco(v),
                           **_campos(v, CAMPOS_BANCO))
    for pid, o in idx_save.items():
        v = registro(data, o)
        valores = atributos_save(v)
        c = _campos(v, CAMPOS_SAVE)
        nome = nome_utf8(data[o + 54:o + 115])
        j = out.get(pid)
        if j is None or ficha_real(valores):
            out[pid] = Jogador(pid, nome, "save", o, atributos=valores, **c)
        else:  # enfeite: atributos do banco, mas nome/posição/perna do save (é o que o jogo mostra)
            j.nome = nome or j.nome
            j.pos, j.perna = c["pos"], c["perna"]
    return out


def escrever_campo(data, pl, idx_save, idx_banco, pid, campo, valor):
    """Grava um campo simples (idade, altura, peso…) na ficha do save E na do banco, quando existem.
    (Para campos que não são atributo não se sabe ao certo qual ficha o jogo usa quando a do save é "enfeite";
    gravar nas duas deixa as duas iguais.) Valores fora do que o campo guarda geram ValueError."""
    feito = False
    if pid in idx_save:
        b, w, soma = CAMPOS_SAVE[campo]
        escrever_bits(data, idx_save[pid], b, w, valor - soma)
        feito = True
    if pid in idx_banco:
        b, w, soma = CAMPOS_BANCO[campo]
        escrever_bits(pl, idx_banco[pid], b, w, valor - soma)
        feito = True
    if not feito:
        raise ValueError(f"jogador {pid} não existe no save nem no banco")


def escrever_atributos(data, pl, j, valores):
    """Grava os 25 atributos na ficha que o jogo usa (save: 7 bits; banco: 6 bits, valor-40)."""
    for (_, _, b_banco, b_save), val in zip(ATRIBUTOS, valores):
        if not MIN_ATRIB <= val <= MAX_ATRIB:
            raise ValueError(f"{j.nome}: atributo fora de {MIN_ATRIB}-{MAX_ATRIB}: {val}")
        if j.fonte == "save":
            escrever_bits(data, j.off, b_save, 7, val)
        else:
            escrever_bits(pl, j.off, b_banco, 6, val - 40)


def atributos_originais(data0, idx_save0, pl0, idx_banco0, pid):
    """Atributos que o jogo usava antes das edições (ficha real do save original > banco original)."""
    o = idx_save0.get(pid)
    if o is not None:
        valores = atributos_save(registro(data0, o))
        if ficha_real(valores):
            return valores
    o = idx_banco0.get(pid)
    if o is not None:
        return atributos_banco(registro(pl0, o))
    return None


# ---------------------------------------------------------------- times e elencos

def descomprimir_pesdb(raw):
    """Arquivos do pesdb: 16 bytes de cabeçalho + zlib."""
    return zlib.decompress(raw[16:])


def comprimir_pesdb(raw_original, dec):
    """8 bytes originais + u32 tamanho comprimido + u32 tamanho descomprimido + zlib."""
    comp = zlib.compress(bytes(dec), 9)
    novo = raw_original[:8] + struct.pack("<II", len(comp), len(dec)) + comp
    if zlib.decompress(novo[16:]) != bytes(dec):
        raise RuntimeError("falha ao recomprimir o Player.bin")
    return novo


def ler_times(team_dec):
    """tid -> nome curto (892 = português curto, 368 = inglês, 718 = português completo)."""
    times = {}
    for k in range(len(team_dec) // TAM_TIME):
        r = team_dec[k * TAM_TIME:(k + 1) * TAM_TIME]
        tid = struct.unpack_from("<I", r, 8)[0]
        nome = None
        for off in (892, 368, 718, 158):
            s = r[off:off + 70].split(b"\0")[0]
            if s:
                try:
                    nome = s.decode("utf-8")
                except UnicodeDecodeError:
                    nome = s.decode("cp1252")
                break
        times[tid] = nome or f"Time {tid}"
    return times


def ler_elencos(data):
    """tid -> lista de (pid, camisa), na ordem do save. Também devolve tid -> offset do bloco."""
    elencos, offs = {}, {}
    off, anterior = INICIO_ELENCOS, 0
    while off + TAM_ELENCO <= INICIO_TATICAS:
        tid = struct.unpack_from("<I", data, off)[0]
        if not anterior < tid < 0x3FFFF:
            break
        ids = struct.unpack_from("<40I", data, off + 4)
        nums = struct.unpack_from("<40H", data, off + 164)
        elencos[tid] = [(p, n) for p, n in zip(ids, nums) if p]
        offs[tid] = off
        anterior = tid
        off += TAM_ELENCO
    return elencos, offs
