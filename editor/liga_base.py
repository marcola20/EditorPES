# -*- coding: utf-8 -*-
"""Liga de base: 10 times da Série B do jogo com os jovens sem clube do site (vitrine do draft).

Regras combinadas com o Marcos (30/11/2026):
  - Jogam os SEM CLUBE do site: todos até IDADE_MAX (a do draft) + zagueiros e laterais até IDADE_MAX_DEFESA.
  - Os 10 PRIMEIROS times da Série B do jogo viram a base; os outros 10 ficam para os veteranos sem clube.
  - Formações de 4 atrás (4-4-2, 4-3-3, 4-1-2-1-2), 14 ou 15 por time; titular = maior overall.
  - Quem estava nos times da base sai: sem clube do site → times dos veteranos; jogadores só do jogo → veteranos
    até QUASE_CHEIO, depois Colômbia e Chile (time com menos gente).

Onde fica no save (descoberto em 30/11/2026):
  - Lista de times de cada liga: blocos de 32 u32 (128 bytes), 262143 = vaga vazia. É ESSA lista que o jogo
    usa (o CompetitionEntry.bin do patch diz outra coisa para a Série B).
  - Tática (628 bytes): 9 conjuntos de formação de 33 bytes em +4, +37, +70, +164, +197, +230, +324, +357, +390
    (11 papéis na ordem das vagas + coordenadas). Trocar formação = copiar +4..+483 de um time do jogo que já
    usa aquela formação nos 9 conjuntos. A ordem da escalação (+484) e capitão/batedores (+524) são do time.
"""
import random
import struct

from . import escalacoes as esc
from .elencos import MAXIMO, ErroElenco, abrir_elencos
from .formato import POSICOES

OFF_LIGAS = {"serie_b": 0xA08ED0, "chile": 0xA08FD0, "colombia": 0xA09050}
VAGA_VAZIA = 262143
TIMES_NA_BASE = 10

IDADE_MAX = 23            # a idade máxima do draft
IDADE_MAX_DEFESA = 25     # zagueiros e laterais podem ser um pouco mais velhos (fecham a defesa)
POR_TIME_MAX = 15         # 11 titulares + até 4 reservas
TROCAS_POR_RODADA = 2     # rodízio: quantos reservas de linha começam jogando em cada rodada, por time
GOLEIRO_A_CADA = 3        # rodízio: o goleiro reserva começa nas rodadas múltiplas disto (3, 6, 9…)
QUASE_CHEIO = MAXIMO - 4  # jogador só do jogo para de entrar num time com isso (sobra vaga para dispensas)

# Papéis na ORDEM DAS VAGAS dos times modelo do jogo (o papel k é o do titular na vaga k).
FORMACOES = {
    "4-4-2": ["GK", "CB", "CB", "RB", "LB", "CMF", "CMF", "RMF", "LMF", "CF", "CF"],
    "4-3-3": ["GK", "CB", "CB", "RB", "LB", "DMF", "CMF", "CMF", "RWF", "LWF", "CF"],
    "4-1-2-1-2": ["GK", "CB", "CB", "RB", "LB", "DMF", "CMF", "CMF", "AMF", "CF", "CF"],
}
CAMISAS = {
    "4-4-2": [1, 4, 3, 2, 6, 5, 8, 7, 11, 9, 10],
    "4-3-3": [1, 4, 3, 2, 6, 5, 8, 10, 7, 11, 9],
    "4-1-2-1-2": [1, 4, 3, 2, 6, 5, 8, 7, 10, 9, 11],
}
CONJUNTOS_FORMACAO = (4, 37, 70, 164, 197, 230, 324, 357, 390)
TATICA_COPIA = (4, 484)   # trecho da tática copiado do time modelo

# Posição do site (positionId) -> posição do PES.
SITE_POS = {1: "GK", 2: "CB", 3: "LB", 4: "RB", 5: "DMF", 6: "CMF", 7: "AMF", 8: "LMF", 9: "LWF", 10: "RMF",
            11: "RWF", 12: "CF", 13: "SS"}
DEFESA_SITE = {2, 3, 4}
SIGLA_PT = dict(zip(POSICOES, ["GOL", "ZAG", "LE", "LD", "VOL", "MC", "ME", "MD", "MEI", "PE", "PD", "SA", "CA"]))

# Quem joga em cada papel: primeiro os da posição, depois os improvisos, na ordem.
NATURAL = {"GK": ["GK"], "CB": ["CB"], "LB": ["LB"], "RB": ["RB"], "DMF": ["DMF"], "CMF": ["CMF"],
           "AMF": ["AMF"], "LMF": ["LMF"], "RMF": ["RMF"], "LWF": ["LWF"], "RWF": ["RWF"], "CF": ["CF"]}
IMPROVISO = {"GK": [], "CB": ["DMF", "LB", "RB"], "LB": ["CB", "LMF", "LWF", "DMF", "RB"],
             "RB": ["CB", "RMF", "RWF", "DMF", "LB"], "DMF": ["CMF", "CB"], "CMF": ["DMF", "AMF"],
             "AMF": ["CMF", "SS", "LWF", "RWF"], "LMF": ["LWF", "RWF", "AMF", "CMF", "RMF"],
             "RMF": ["RWF", "LWF", "AMF", "CMF", "LMF"], "LWF": ["LMF", "SS", "RWF", "AMF", "RMF"],
             "RWF": ["RMF", "SS", "LWF", "AMF", "LMF"], "CF": ["SS", "AMF", "LWF", "RWF"]}
# Mais escassos primeiro: um ponta não vira meia-central antes de a ponta ser preenchida.
ORDEM_PAPEIS = ["GK", "LB", "RB", "LMF", "RMF", "LWF", "RWF", "DMF", "AMF", "CB", "CF", "CMF"]


# ------------------------------------------------------------------ ligas do save

def times_da_liga(data, off):
    """Os times de uma liga no save, na ordem da tela de seleção."""
    return [t for t in struct.unpack_from("<32I", data, off) if t != VAGA_VAZIA]


def achar_modelos(data, offs, excluir):
    """formação -> tid de um time do jogo que usa EXATAMENTE essa formação nos 9 conjuntos (não está em
    `excluir`). Falta formação = KeyError na hora de usar."""
    elencos = abrir_elencos(data, offs)
    out = {}
    for tid, e in elencos.items():
        if tid in excluir:
            continue
        t = data[e.off_tatica:e.off_tatica + 628]
        papeis = [[POSICOES[x] if x < len(POSICOES) else "?" for x in t[o:o + 11]] for o in CONJUNTOS_FORMACAO]
        for nome, f in FORMACOES.items():
            if nome not in out and all(p == f for p in papeis):
                out[nome] = tid
        if len(out) == len(FORMACOES):
            break
    return out


# ------------------------------------------------------------------ sorteio

def candidatos(lista_site, aposentados, jogadores, correcoes=None):
    """Quem pode jogar a base. lista_site = /api/admin/pes/ligacoes. Devolve (jogadores, avisos);
    jogador = {site_id, nome, pos (PES), idade, overall, pid}."""
    correcoes = correcoes or {}
    fora = {a.get("playerId") for a in aposentados or []}
    out, avisos = [], []
    for j in lista_site:
        if j.get("teamName") or j.get("cedidoPara") or j.get("playerId") in fora:   # cedido: sobe e desce das academias
            continue
        idade, pos_site = j.get("age"), j.get("positionId")
        if idade is None or pos_site not in SITE_POS:
            continue
        limite = IDADE_MAX_DEFESA if pos_site in DEFESA_SITE else IDADE_MAX
        if idade > limite:
            continue
        pid = j.get("pesId")
        pid = correcoes.get(pid, pid)
        if pid is None or pid not in jogadores:
            avisos.append(f"{j.get('name')} ({idade}, {j.get('overall')}): "
                          + ("sem ID do PES no site" if pid is None else f"o ID do PES {pid} não existe no jogo")
                          + " — ficou fora da base.")
            continue
        out.append({"site_id": j.get("playerId"), "nome": j.get("name"), "pos": SITE_POS[pos_site],
                    "idade": idade, "overall": j.get("overall") or 0, "pid": pid})
    return out, avisos


def escolher_formacoes(pool, n_times, rng):
    """Quantos times de cada formação, conforme o que o elenco tem (pontas, atacantes), embaralhado."""
    conta = lambda *ps: sum(j["pos"] in ps for j in pool)
    esquerda, direita, ataque = conta("LMF", "LWF"), conta("RMF", "RWF"), conta("CF", "SS")
    ideal = (round(n_times * 0.4), round(n_times * 0.3))
    melhor = None
    for x in range(n_times + 1):            # 4-4-2
        for y in range(n_times + 1 - x):    # 4-3-3
            z = n_times - x - y             # 4-1-2-1-2
            falta = (max(0, x + y - esquerda) + max(0, x + y - direita) + max(0, 2 * x + y + 2 * z - ataque))
            desvio = abs(x - ideal[0]) + abs(y - ideal[1]) + abs(z - (n_times - sum(ideal)))
            nota = (falta, desvio)
            if melhor is None or nota < melhor[0]:
                melhor = (nota, x, y, z)
    _, x, y, z = melhor
    lista = ["4-4-2"] * x + ["4-3-3"] * y + ["4-1-2-1-2"] * z
    rng.shuffle(lista)
    return lista


def equilibrar_titulares(plano, voltas=50):
    """Troca titulares do MESMO papel entre dois times sempre que isso aproxima as somas dos titulares (cada
    um continua na vaga que já ocupava no papel). Para quando nenhuma troca melhora."""
    def soma(t):
        return sum(j["overall"] for j in t["titulares"])

    for _ in range(voltas):
        melhorou = False
        for a in plano:
            for b in plano:
                if a is b:
                    continue
                for ka, ja in enumerate(a["titulares"]):
                    for kb, jb in enumerate(b["titulares"]):
                        if ja["papel"] != jb["papel"] or ja["overall"] == jb["overall"]:
                            continue
                        sa, sb = soma(a), soma(b)
                        d = jb["overall"] - ja["overall"]
                        if abs((sa + d) - (sb - d)) < abs(sa - sb):
                            a["titulares"][ka], b["titulares"][kb] = jb, ja
                            melhorou = True
                            break
        if not melhorou:
            break
    for t in plano:
        t["soma"] = soma(t)


def sortear(pool, times, semente=None, por_time_max=POR_TIME_MAX, formacoes=None, improviso_geral=False):
    """Monta os times. times = [(tid, nome)]. Devolve (plano, avisos).

    plano = {"times": [{tid, nome, formacao, titulares: [jog + papel], reservas: [jog]}], "fora": [jog]}.
    Titulares por papel, do mais escasso ao mais comum: primeiro só quem é da posição, depois improvisos. Cada
    jogador (do melhor para o pior) vai para o time com MENOR soma de overall que ainda tem aquela vaga — é
    isso que equilibra. Reservas: um goleiro por time (enquanto houver), depois o resto, sempre para o time
    com menos gente (e menor soma); no máximo POR_TIME_MAX por time."""
    rng = random.Random(semente)
    avisos = []
    n = len(times)
    restantes = sorted(pool, key=lambda j: (-j["overall"], rng.random()))
    formacoes = list(formacoes) if formacoes else escolher_formacoes(restantes, n, rng)
    plano = [{"tid": tid, "nome": nome, "formacao": f, "titulares": [None] * 11, "reservas": [], "soma": 0}
             for (tid, nome), f in zip(times, formacoes)]

    def vagas_do_papel(papel):
        return [(t, k) for t in plano for k, p in enumerate(FORMACOES[t["formacao"]])
                if p == papel and t["titulares"][k] is None]

    for fase in (NATURAL, IMPROVISO):
        for papel in ORDEM_PAPEIS:
            vagas = vagas_do_papel(papel)
            if not vagas:
                continue
            for pos in fase[papel]:          # nível por nível: posição natural antes do improviso
                if not vagas:
                    break
                da_pos = [j for j in restantes if j["pos"] == pos][:len(vagas)]
                for j in da_pos:             # já do melhor para o pior
                    t, k = min(vagas, key=lambda v: (v[0]["soma"], rng.random()))
                    t["titulares"][k] = dict(j, papel=papel, improvisado=pos != papel)
                    t["soma"] += j["overall"]
                    restantes.remove(j)
                    vagas.remove((t, k))
    if improviso_geral:   # elenco fixo (academia): vaga que sobrou fica com o melhor que sobrou (goleiro só no gol)
        for t in plano:
            for k, papel in enumerate(FORMACOES[t["formacao"]]):
                if t["titulares"][k] is not None:
                    continue
                opcoes = [j for j in restantes if (j["pos"] == "GK") == (papel == "GK")]
                if opcoes:
                    j = opcoes[0]
                    t["titulares"][k] = dict(j, papel=papel, improvisado=j["pos"] != papel)
                    t["soma"] += j["overall"]
                    restantes.remove(j)
    faltando = [(t["nome"], FORMACOES[t["formacao"]][k]) for t in plano for k, j in enumerate(t["titulares"])
                if j is None]
    if faltando:
        raise ErroElenco("Não há jogadores para fechar os titulares: "
                         + ", ".join(f"{n} ({p})" for n, p in faltando[:8]))
    equilibrar_titulares(plano)

    tamanho = lambda t: 11 + len(t["reservas"])
    for g in [j for j in restantes if j["pos"] == "GK"]:     # um goleiro reserva por time, aos mais fracos
        livres = [t for t in plano if not any(r["pos"] == "GK" for r in t["reservas"])]
        if not livres:
            break
        t = min(livres, key=lambda t: (t["soma"], rng.random()))
        t["reservas"].append(g)
        t["soma"] += g["overall"]
        restantes.remove(g)
    fora = []
    for j in list(restantes):
        livres = [t for t in plano if tamanho(t) < por_time_max]
        if not livres:
            fora.append(j)
            continue
        t = min(livres, key=lambda t: (tamanho(t), t["soma"], rng.random()))
        t["reservas"].append(j)
        t["soma"] += j["overall"]
    for t in plano:   # goleiro reserva antes, depois do melhor para o pior
        t["reservas"].sort(key=lambda j: (j["pos"] != "GK", -j["overall"]))
    if fora:
        avisos.append(f"{len(fora)} jogador(es) ficaram de fora: os {n} times já estão com {por_time_max}.")
    return {"times": plano, "fora": fora, "semente": semente}, avisos


# ------------------------------------------------------------------ academias do site

def jogadores_da_academia(itens, jogadores, correcoes=None):
    """Elenco de uma academia (/api/admin/pes/academias-elencos) no formato do sorteio. Devolve (jogadores, avisos)."""
    correcoes = correcoes or {}
    out, avisos = [], []
    for j in itens:
        pos_site = j.get("positionId")
        pid = j.get("pesId")
        pid = correcoes.get(pid, pid)
        if pos_site not in SITE_POS:
            avisos.append(f"{j.get('nome')}: posição do site desconhecida — ficou fora.")
            continue
        if pid is None or pid not in jogadores:
            avisos.append(f"{j.get('nome')} ({j.get('idade')}, {j.get('overall')}): "
                          + ("sem ID do PES no site" if pid is None else f"o ID do PES {pid} não existe no jogo")
                          + " — ficou fora do time.")
            continue
        out.append({"site_id": j.get("playerId"), "nome": j.get("nome"), "pos": SITE_POS[pos_site],
                    "idade": j.get("idade"), "overall": j.get("overall") or 0, "pid": pid})
    return out, avisos


def melhor_formacao(pool, tid, nome, semente=None):
    """Elenco fixo de uma academia: a formação (das 3) que ele fecha com MENOS improvisados (desempate: maior soma
    dos titulares). Se nenhuma fecha só com a posição e os improvisos normais, a vaga que sobra fica com o melhor
    jogador de linha que sobrou. Devolve (plano de 1 time, avisos)."""
    tentativas = []
    for geral in (False, True):
        for f in FORMACOES:
            try:
                p, av = sortear(pool, [(tid, nome)], semente, por_time_max=MAXIMO, formacoes=[f], improviso_geral=geral)
            except ErroElenco:
                continue
            t = p["times"][0]
            tentativas.append(((sum(j["improvisado"] for j in t["titulares"]), -t["soma"]), p, av))
        if tentativas:
            break
    if not tentativas:
        raise ErroElenco(f"{nome}: o elenco não fecha 11 titulares em nenhuma formação (falta goleiro?).")
    _, p, av = min(tentativas, key=lambda x: x[0])
    return p, av


def montar_das_academias(academias, times, jogadores, correcoes=None, semente=None):
    """Cada time da base do jogo fica com o elenco da academia do site de MESMO NOME (o time da base no site tem o
    nome do jogo). Formação e titulares pelo maior overall, como no sorteio; a escalação do site, quando os donos
    salvaram uma, entra por cima nas Escalações. times = [(tid, nome)]. Devolve (plano, avisos)."""
    por_nome = {a.get("teamName"): a for a in academias or []}
    nomes = {n for _, n in times}
    plano_times, fora, avisos = [], [], []
    for tid, nome in times:
        a = por_nome.get(nome)
        if a is None:
            avisos.append(f"{nome}: nenhuma academia do site com esse time — o time ficou como está.")
            continue
        pool, av = jogadores_da_academia(a.get("jogadores") or [], jogadores, correcoes)
        avisos += [f"{a.get('academia')}: {x}" for x in av]
        if len(pool) < 11:
            raise ErroElenco(f"{a.get('academia')} ({nome}): só {len(pool)} jogador(es) no jogo — precisa de 11.")
        p, av = melhor_formacao(pool, tid, nome, semente)
        avisos += [f"{a.get('academia')}: {x}" for x in av]
        for t in p["times"]:
            t["academia"] = a.get("academia")
            t["tem_escalacao_site"] = bool(a.get("temEscalacao"))
        plano_times += p["times"]
        fora += p["fora"]
    sobrando = [a.get("teamName") for a in academias or [] if a.get("teamName") not in nomes]
    if sobrando:
        avisos.append("Academias cujo time não está entre os da base no jogo: " + ", ".join(map(str, sobrando)))
    return {"times": plano_times, "fora": fora, "semente": semente, "academias": True}, avisos


# ------------------------------------------------------------------ movimentos

def planejar_movimentos(plano, elencos, times_do, selecoes, veteranos, colombia, chile, sem_clube_site,
                        pids_site=None, clube_site=None):
    """Transferências para deixar cada time da base só com os sorteados.

    elencos = tid -> [(pid, camisa)]; times_do = pid -> [tids]; sem_clube_site = pids do PES dos sem clube do
    site; pids_site = pids do PES de TODOS os jogadores do site (quem não está aqui é "só do jogo").
    Devolve (movimentos, avisos); movimento = {pid, destino, tipo} com tipo "entra" (para a base), "veterano"
    (sem clube do site saindo da base) ou "jogo" (só do jogo, para Colômbia/Chile).

    clube_site = pid -> tid do clube do jogo onde ele joga pelo site: quem sai da base e tem clube no site (voltou
    do sobe e desce, ou subiu da academia) vai para ele (tipo "clube").

    Os times dos veteranos são para os sem clube do site: eles entram até lotar, e quem é só do jogo SAI de lá
    (para Colômbia/Chile) até o time voltar a QUASE_CHEIO — sobra vaga para os próximos dispensados."""
    pids_site = set(pids_site or ()) | set(sem_clube_site)
    base = {t["tid"]: [j["pid"] for j in t["titulares"] + t["reservas"]] for t in plano["times"]}
    tamanho = {tid: len(v) for tid, v in elencos.items()}
    movimentos, avisos = [], []

    def ida(pid, destino):
        for t in times_do.get(pid, []):
            if t != destino and t not in selecoes and t in tamanho:
                tamanho[t] -= 1
        if destino is not None and destino not in times_do.get(pid, []):
            tamanho[destino] = tamanho.get(destino, 0) + 1

    vai_para_base = {pid: tid for tid, pids in base.items() for pid in pids}
    for pid, tid in vai_para_base.items():          # quem entra na base sai de onde estiver
        clubes = [t for t in times_do.get(pid, []) if t not in selecoes]
        if clubes != [tid]:
            movimentos.append({"pid": pid, "destino": tid, "tipo": "entra"})
            ida(pid, tid)

    def destino_para(lista, limite):
        livres = [t for t in lista if t in tamanho and tamanho[t] < limite]
        return min(livres, key=lambda t: (tamanho[t], lista.index(t)), default=None)

    clube_site = clube_site or {}
    sai_veterano, sai_jogo = [], []
    for tid, pids in base.items():
        for pid, _ in elencos.get(tid, []):
            if pid in vai_para_base:
                continue
            if clube_site.get(pid) is not None and clube_site[pid] not in base:   # tem clube no site: vai para ele
                movimentos.append({"pid": pid, "destino": clube_site[pid], "tipo": "clube"})
                ida(pid, clube_site[pid])
                continue
            (sai_veterano if pid in sem_clube_site else sai_jogo).append(pid)
    for pid in sai_veterano:                        # sem clube do site: times dos veteranos (até lotar)
        destino = destino_para(veteranos, MAXIMO)
        if destino is None:
            avisos.append(f"PES {pid}: times dos veteranos lotados — ficou sem clube no jogo.")
        movimentos.append({"pid": pid, "destino": destino, "tipo": "veterano"})
        ida(pid, destino)
    # Times dos veteranos acima de QUASE_CHEIO: os só do jogo saem (os de trás da lista primeiro). A saída já
    # é descontada aqui; ida() desconta pelos clubes de times_do, então tiro o time de lá (cópia local).
    times_do = dict(times_do)
    for tid in veteranos:
        so_do_jogo = [p for p, _ in reversed(elencos.get(tid, [])) if p not in pids_site]
        while tamanho.get(tid, 0) > QUASE_CHEIO and so_do_jogo:
            pid = so_do_jogo.pop(0)
            sai_jogo.append(pid)
            tamanho[tid] -= 1
            times_do[pid] = [t for t in times_do.get(pid, []) if t != tid]
    for pid in sai_jogo:                            # só do jogo: Colômbia, depois Chile
        destino = destino_para(colombia, QUASE_CHEIO) or destino_para(chile, QUASE_CHEIO)
        if destino is None:
            avisos.append(f"PES {pid}: sem vaga na Colômbia nem no Chile — ficou sem clube no jogo.")
        movimentos.append({"pid": pid, "destino": destino, "tipo": "jogo"})
        ida(pid, destino)
    return movimentos, avisos


# ------------------------------------------------------------------ escalação e formação

def _camisas_do_time(t):
    camisas = list(CAMISAS[t["formacao"]])
    livres = iter(n for n in [12] + list(range(13, 100)) if n not in camisas)
    return camisas + [next(livres) for _ in t["reservas"]]


def camisas_do_plano(plano):
    """pid -> camisa do sorteio (titulares pela formação, reservas do 12 em diante). No rodízio cada um fica
    com a SUA camisa, mesmo começando no banco."""
    out = {}
    for t in plano["times"]:
        jogadores = t["titulares"] + t["reservas"]
        # camisa gravada no plano (time ajustado à mão no jogo) vale mais que a da formação
        out.update((j["pid"], j.get("camisa") or n) for j, n in zip(jogadores, _camisas_do_time(t)))
    return out


def ordem_no_jogo(plano):
    """tid -> pids na ordem que aplicar_escalacoes grava (titulares nas vagas, reservas depois)."""
    return {t["tid"]: [j["pid"] for j in t["titulares"]] + [j["pid"] for j in t["reservas"]]
            for t in plano["times"]}


def aplicar_escalacoes(data, offs, plano, modelos, camisas=None):
    """Depois das transferências: cada time da base com os titulares na ordem da formação, reservas depois,
    camisas novas (ou as de `camisas`, pid -> número) e a formação copiada do time modelo (ou a do próprio time
    na rodada, `conjuntos`, quando alguém foi escolhido para outro papel). Os capitães/batedores voltam ao
    automático."""
    elencos = abrir_elencos(data, offs)
    for t in plano["times"]:
        e = elencos[t["tid"]]
        ordem = [j["pid"] for j in t["titulares"]] + [j["pid"] for j in t["reservas"]]
        if sorted(e.ids) != sorted(ordem):
            raise ErroElenco(f"{t['nome']}: o elenco no jogo não bate com o sorteio depois das transferências")
        numeros = [camisas[p] for p in ordem] if camisas else _camisas_do_time(t)
        e.vagas = [[pid, num, 1] for pid, num in zip(ordem, numeros)]
        e.escalacao = list(range(len(ordem)))
        e.refs = [255] * 10
        e.gravar(data)
        modelo = elencos[modelos[t["formacao"]]]
        a, b = TATICA_COPIA
        data[e.off_tatica + a:e.off_tatica + b] = data[modelo.off_tatica + a:modelo.off_tatica + b]
        if t.get("conjuntos"):
            data[e.off_tatica + esc.INICIO:e.off_tatica + esc.FIM] = bytes.fromhex(t["conjuntos"])


def formacao_esperada(data, elencos, modelos, t):
    """Os 3 conjuntos da formação em uso que o time da base deve ter no save."""
    if t.get("conjuntos"):
        return bytes.fromhex(t["conjuntos"])
    return esc.conjuntos(data, elencos[modelos[t["formacao"]]])


def ajustar_formacao(t, conj_modelo, por_papel):
    """Titular escolhido para outro papel (ex.: MAT no lugar de um MC): a formação do modelo muda só no que
    precisa (escalacoes.montar: papel que mudou de quantidade vai aos pontos que o jogo usa para ele, os outros
    ficam onde estavam) e os titulares vão na ordem dos lugares novos. -> time (com `conjuntos` em hex)."""
    papeis = [POSICOES.index(j["papel"]) for j in t["titulares"]]
    atual = conj_modelo[:esc.TAM_CONJUNTO]
    if list(atual[:11]) == papeis:
        return t
    lugares = []
    for k in range(11):   # o lugar de cada titular, no campo do site, a partir do ponto do modelo
        prof, lado = esc.ponto(atual, k)
        lugares.append({"x": (lado - 4) / 0.96, "y": 95 - (prof - 3) * 41 / 40})
    conj = esc.montar(papeis, lugares, por_papel, atual)
    mapa = esc.distribuir(conj, papeis, lugares)
    titulares = [None] * 11
    for i, k in enumerate(mapa):
        titulares[k] = t["titulares"][i]
    return dict(t, titulares=titulares, conjuntos=(conj * len(esc.CONJUNTOS)).hex())


def ajustar_formacoes(plano, data, offs, modelos):
    """ajustar_formacao em todos os times do plano da rodada (formação do modelo lida do save)."""
    elencos = abrir_elencos(data, offs)
    por_papel = None
    times = []
    for t in plano["times"]:
        # formação montada à mão no jogo (plano com `conjuntos`) fica; senão, a do time modelo
        conj = (bytes.fromhex(t["conjuntos"]) if t.get("conjuntos")
                else esc.conjuntos(data, elencos[modelos[t["formacao"]]]))
        if [POSICOES[x] for x in conj[:11]] != [j["papel"] for j in t["titulares"]] and por_papel is None:
            por_papel = esc.pontos_por_papel(esc.formacoes_do_save(data, elencos))
        times.append(ajustar_formacao(t, conj, por_papel))
    return dict(plano, times=times)


# ------------------------------------------------------------------ rodízio por rodada

def inicios_antes(plano, historico, rodada):
    """pid -> quantas vezes começou jogando nas rodadas anteriores a `rodada`. historico = {"N": {"tid": [pids
    dos 11]}} (o que foi gravado no save a cada rodada); a rodada 1 sem registro conta os titulares do sorteio."""
    conta = {}
    for k in range(1, rodada):
        rod = (historico or {}).get(str(k))
        if rod is None and k == 1:
            rod = {str(t["tid"]): [j["pid"] for j in t["titulares"]] for t in plano["times"]}
        for pids in (rod or {}).values():
            for p in pids:
                conta[p] = conta.get(p, 0) + 1
    return conta


def _nivel(pos, papel):
    """0 = posição do papel, 1.. = improviso (na ordem de IMPROVISO), None = não joga ali."""
    if pos == papel:
        return 0
    lista = IMPROVISO.get(papel, [])
    return lista.index(pos) + 1 if pos in lista else None


def rodizio(plano, historico, rodada, trocas=TROCAS_POR_RODADA, goleiro_a_cada=GOLEIRO_A_CADA, escolhidas=None):
    """Escalação da rodada: parte dos titulares do sorteio e, em cada time, põe para começar os `trocas`
    reservas de linha que MENOS começaram, cada um no lugar (da posição dele ou de um improviso aceitável) do
    titular que MAIS começou. O goleiro reserva começa nas rodadas múltiplas de `goleiro_a_cada`. Mesmo
    histórico + mesma rodada = mesma escalação (desempate sorteado com semente fixa).

    `escolhidas` = {"tid": [{"entra": pid, "sai": pid, "papel": "AMF" (opcional)}]}: trocas escolhidas à mão
    para ESTA rodada. Time com trocas escolhidas fica só com elas (sem o rodízio automático); sem `papel`, quem
    entra joga no papel de quem sai.

    Devolve (plano da rodada, trocas [(time, entra, sai, papel)])."""
    inicios = inicios_antes(plano, historico, rodada)
    rng = random.Random(f"{plano.get('semente')}-{rodada}")
    novo = {k: v for k, v in plano.items() if k != "times"}
    novo["times"], feitas = [], []
    for t in plano["times"]:
        tit = [dict(j) for j in t["titulares"]]
        res = [dict(j) for j in t["reservas"]]
        mexidos = set()

        def trocar(k, r, papel=None):
            sai = tit[k]
            papel = papel or sai["papel"]
            tit[k] = dict(r, papel=papel, improvisado=r["pos"] != papel)
            res.remove(r)
            res.append({c: v for c, v in sai.items() if c not in ("papel", "improvisado")})
            mexidos.add(k)
            feitas.append((t["nome"], r["nome"], sai["nome"], papel))

        pedidas = (escolhidas or {}).get(str(t["tid"]))
        if pedidas:
            for p in pedidas:
                k = next((k for k, j in enumerate(tit) if j["pid"] == p["sai"]), None)
                r = next((r for r in res if r["pid"] == p["entra"]), None)
                if k is None or r is None:
                    raise ErroElenco(f"{t['nome']}: troca escolhida da rodada {rodada} não fecha "
                                     f"(entra {p['entra']}, sai {p['sai']}: um não está no banco ou o outro "
                                     f"não é titular)")
                if p.get("papel") and p["papel"] not in POSICOES:
                    raise ErroElenco(f"{t['nome']}: papel {p['papel']} não existe")
                trocar(k, r, p.get("papel"))
            res.sort(key=lambda j: (j["pos"] != "GK", -j["overall"]))
            novo["times"].append(dict(t, titulares=tit, reservas=res))
            continue

        goleiros = [r for r in res if r["pos"] == "GK"]
        if goleiro_a_cada and rodada % goleiro_a_cada == 0 and goleiros:
            k = next((k for k, j in enumerate(tit) if j["papel"] == "GK"), None)
            if k is not None:
                trocar(k, min(goleiros, key=lambda r: (inicios.get(r["pid"], 0), -r["overall"])))

        sorteio = {r["pid"]: rng.random() for r in res}
        candidatos = sorted((r for r in res if r["pos"] != "GK"),
                            key=lambda r: (inicios.get(r["pid"], 0), -r["overall"], sorteio[r["pid"]]))
        feitas_aqui = 0
        for r in candidatos:
            if feitas_aqui >= trocas:
                break
            ini = inicios.get(r["pid"], 0)
            opcoes = []
            for k, j in enumerate(tit):
                if k in mexidos or j["papel"] == "GK":
                    continue
                nivel = _nivel(r["pos"], j["papel"])
                if nivel is None or inicios.get(j["pid"], 0) < ini:
                    continue   # não troca por quem começou menos que ele
                opcoes.append((nivel, -inicios.get(j["pid"], 0), j["overall"], rng.random(), k))
            if opcoes:
                trocar(min(opcoes)[-1], r)
                feitas_aqui += 1
        res.sort(key=lambda j: (j["pos"] != "GK", -j["overall"]))
        novo["times"].append(dict(t, titulares=tit, reservas=res))
    return novo, feitas
