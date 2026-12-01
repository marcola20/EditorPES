# -*- coding: utf-8 -*-
"""Escalação ATIVA do site no jogo: formação, quem joga em cada lugar, a ordem do banco, as funções especiais
(capitão, batedores, os 3 que atacam), as instruções (ofensivas, defensivas e avançadas) e as substituições
automáticas.

Vem de GET /api/admin/pes/escalacoes (só a ativa de cada time): para cada lugar, a posição do catálogo do site
(GOL, ZAG, MAT, SA…), o ID do PES do jogador e onde o lugar aparece no campo desenhado do site (x, y em %).

Onde fica no save (descoberto em 01/12/2026, conferido nos 18 times da Série A do site):
  - Tática (628 bytes): os 3 conjuntos de 33 bytes em +4, +37 e +70 são a formação EM USO (os outros 6, em
    +164… e +324…, são outras formações guardadas do time e a partida não usa).
    Conjunto = 11 papéis (posição do PES, 0 = GK … 12 = CF) + 11 pares (profundidade, lado). Profundidade 3 =
    goleiro, ~43 = centroavante; lado 52 = meio, maior = direita. Os lugares vêm agrupados por papel, na ordem
    ORDEM_PAPEIS.
  - +484..: ordem da escalação (lugar k da formação -> vaga do elenco); depois dos 11 vem o banco, na ordem.
  - Capitão e batedores (+524) apontam para VAGAS, que não mudam aqui: continuam valendo.

O PAPEL de cada titular no jogo é o da posição do site no lugar dele (MAT = AMF, SA = SS…). As coordenadas
mudam o mínimo (respeita o que foi ajustado à mão no jogo): papel que continua com a mesma quantidade fica onde
estava no time; papel novo, ou que ganhou/perdeu jogador, vai para os pontos que esse papel usa em algum time do
jogo (todos os times do save), os mais perto de onde o site desenha cada lugar. No mesmo papel, quem está mais à esquerda no campo do site
fica no lugar mais à esquerda do jogo.
"""
from collections import Counter

from .elencos import abrir_elencos
from .formato import POSICOES

CONJUNTOS = (4, 37, 70)
TODOS_CONJUNTOS = (4, 37, 70, 164, 197, 230, 324, 357, 390)
TAM_CONJUNTO = 33
INICIO, FIM = 4, 103      # os 3 conjuntos da formação em uso, juntos

# Funções especiais (+524, 10 vagas do elenco, 255 = o jogo escolhe), na ordem do save (teste de 01/12/2026):
REFS = 524
ORDEM_FUNCOES = ("faltaLonga", "faltaCurta1", "faltaCurta2", "escanteioEsquerdo", "escanteioDireito", "penaltis",
                 "ataque1", "ataque2", "ataque3", "capitao")
AUTOMATICO = 255
# Instruções do 1º grupo da tática (o da formação em uso). Opções de 2 valores do site (1/2) -> byte:
# "menos" = valor - 1; "inverso" = 2 - valor.
INSTRUCOES_SIM_NAO = {"estiloOfensivo": (103, "menos"), "provocador": (104, "menos"), "areaDeAtaque": (105, "inverso"),
                      "posicionamento": (106, "menos"), "estiloDefensivo": (107, "inverso"),
                      "areaDeContencao": (108, "inverso"), "pressao": (109, "inverso")}
INSTRUCOES_NUMERO = {"alcanceDeApoio": 144, "linhaDefensiva": 146, "densidade": 147}   # 1 a 10, como no site
# Instruções avançadas: 4 espaços de 8 bytes a partir de +112 (opção em +0, vaga do jogador em +4).
AVANCADAS = (("ataque1", "jogadorAtaque1", 112), ("ataque2", "jogadorAtaque2", 120),
             ("defesa1", "jogadorDefesa1", 128), ("defesa2", "jogadorDefesa2", 136))
# valor do site -> código no jogo (conferidos nos testes de 01/12/2026). Valor novo no site, fora daqui: o espaço
# fica como está, com aviso.
CODIGO_ATAQUE = {1: 0, 2: 10, 3: 9, 4: 8, 5: 1, 6: 4, 7: 5, 8: 6, 9: 2, 10: 7, 11: 3}
CODIGO_DEFESA = {1: 0, 2: 16, 3: 12, 4: 11, 5: 15, 6: 13}
COM_JOGADOR_ATAQUE, COM_JOGADOR_DEFESA = {2, 4}, {5}   # Ancoragem, Defensivo; Pivô Contra-ataque
SUBSTITUICOES = 534   # substituições automáticas: valor do site - 1 (Desativado 0 … Muito Cedo 3)

# id da posição no site (1 = GOL … 13 = SA) -> papel no PES (índice de POSICOES)
SITE_PARA_PES = {1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 8, 8: 6, 9: 9, 10: 7, 11: 10, 12: 12, 13: 11}
# ordem dos papéis dentro de um conjunto (a de todos os times do jogo): GK CB RB LB DMF CMF RMF LMF AMF RWF LWF SS CF
ORDEM_PAPEIS = [0, 1, 3, 2, 4, 5, 7, 6, 8, 10, 9, 11, 12]


def conjuntos(data, e):
    return bytes(data[e.off_tatica + INICIO:e.off_tatica + FIM])


def nomes_papeis(conj):
    return " ".join(POSICOES[x] if x < len(POSICOES) else "?" for x in conj[:11])


def ponto(conj, k):
    """(profundidade, lado) do lugar k do conjunto."""
    return conj[11 + 2 * k], conj[11 + 2 * k + 1]


def ponto_do_site(lugar):
    """Campo do site (x: 0 = esquerda; y: 95 = gol do time, 54 = ataque) -> (profundidade, lado) do PES."""
    return 3 + (95 - lugar["y"]) * 40 / 41, 4 + lugar["x"] * 0.96


def _dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def formacoes_do_save(data, elencos):
    """Todos os conjuntos de formação que existem no save (dos 9 de cada time), sem repetir."""
    vistos = {}
    for e in elencos.values():
        t = data[e.off_tatica:e.off_tatica + 628]
        for o in TODOS_CONJUNTOS:
            c = bytes(t[o:o + TAM_CONJUNTO])
            if all(x < len(POSICOES) for x in c[:11]) and c[0] == 0:
                vistos.setdefault(c, e.tid)
    return list(vistos)


def pontos_por_papel(formacoes):
    out = {}
    for c in formacoes:
        for k in range(11):
            out.setdefault(c[k], set()).add(ponto(c, k))
    return out


def papel_do_lugar(lugar, por_papel):
    """O papel no jogo: o da posição do site; posição criada no admin (sem sigla do PES) = entre quem pode jogar
    nela, o papel que o jogo usa mais perto daquele ponto do campo."""
    if lugar.get("posicaoPes") in SITE_PARA_PES:
        return SITE_PARA_PES[lugar["posicaoPes"]]
    alvo = ponto_do_site(lugar)
    opcoes = [SITE_PARA_PES[p] for p in lugar.get("podemJogar") or [] if p in SITE_PARA_PES] or list(por_papel)
    return min(opcoes, key=lambda r: min((_dist(alvo, p) for p in por_papel.get(r, ())), default=1e9))


def distribuir(conj, papeis, lugares):
    """Lugar do site (índice em `lugares`) -> lugar k do conjunto: mesmo papel, da esquerda para a direita.
    None se o conjunto não tem exatamente esses papéis."""
    if Counter(conj[:11]) != Counter(papeis):
        return None
    out = [None] * 11
    for r in set(papeis):
        do_site = sorted((i for i in range(11) if papeis[i] == r), key=lambda i: (lugares[i]["x"], -lugares[i]["y"]))
        do_jogo = sorted((k for k in range(11) if conj[k] == r), key=lambda k: (ponto(conj, k)[1], ponto(conj, k)[0]))
        for i, k in zip(do_site, do_jogo):
            out[i] = k
    return out


def montar(papeis, lugares, por_papel, atual):
    """Conjunto novo com a MENOR mudança: papel que continua com a mesma quantidade fica nos pontos em que já
    estava no time (da esquerda para a direita); papel novo, ou que ganhou/perdeu jogador, vai para os pontos que
    esse papel usa em algum time do jogo mais perto de onde o site desenha cada lugar."""
    pontos = [None] * 11
    for r in set(papeis):
        do_site = sorted((i for i in range(11) if papeis[i] == r), key=lambda i: (lugares[i]["x"], -lugares[i]["y"]))
        meus = sorted((ponto(atual, k) for k in range(11) if atual[k] == r), key=lambda q: (q[1], q[0]))
        if len(meus) == len(do_site):   # papel com a mesma quantidade: fica como estava no time
            for i, q in zip(do_site, meus):
                pontos[i] = q
    usados = set(p for p in pontos if p)
    for i, r in enumerate(papeis):
        if pontos[i]:
            continue
        alvo = ponto_do_site(lugares[i])
        livres = [p for p in por_papel.get(r, ()) if p not in usados]
        if livres:
            p = min(livres, key=lambda q: _dist(alvo, q))
        else:
            p = (max(3, min(45, round(alvo[0]))), max(0, min(100, round(alvo[1]))))
        usados.add(p)
        pontos[i] = p
    ordem = sorted(range(11), key=lambda i: (ORDEM_PAPEIS.index(papeis[i]), -pontos[i][1]))
    conj = bytes([papeis[i] for i in ordem] + [v for i in ordem for v in pontos[i]])
    return conj


def escolher_formacao(atual, papeis, lugares, por_papel):
    """-> (conjunto, mapa lugar do site -> lugar do conjunto, de onde veio)."""
    mapa = distribuir(atual, papeis, lugares)
    if mapa:
        return atual, mapa, "a do próprio time"
    c = montar(papeis, lugares, por_papel, atual)
    return c, distribuir(c, papeis, lugares), "ajustada só nos lugares que mudaram de papel"


def tatica_do_site(x, e, tatica, vaga_de, avisos):
    """Funções especiais, instruções e substituições automáticas do site sobre a tática atual do time.
    `vaga_de(item)` = vaga do elenco do jogador do site (None se não está no elenco). -> (refs, {offset: byte})."""
    time = x["teamName"]
    refs = list(e.refs)
    funcoes = x.get("funcoes")
    if funcoes is not None:
        for k, campo in enumerate(ORDEM_FUNCOES):
            j = funcoes.get(campo)
            v = vaga_de(j) if j else None
            if j and v is None:
                avisos.append(f"{time}: {campo} do site não está no elenco do jogo — ficou automático.")
            refs[k] = AUTOMATICO if v is None else v
    bytes_ = {}
    ins = x.get("instrucoes") or {}
    for campo, (off, jeito) in INSTRUCOES_SIM_NAO.items():
        v = ins.get(campo)
        if v in (1, 2):
            bytes_[off] = v - 1 if jeito == "menos" else 2 - v
    for campo, off in INSTRUCOES_NUMERO.items():
        v = ins.get(campo)
        if isinstance(v, int) and 1 <= v <= 10:
            bytes_[off] = v
    for campo, campo_jog, off in AVANCADAS:
        v = ins.get(campo)
        if v is None:
            continue
        ataque = campo.startswith("ataque")
        codigo = (CODIGO_ATAQUE if ataque else CODIGO_DEFESA).get(v)
        if codigo is None:
            avisos.append(f"{time}: instrução avançada {v} ({campo}) não existe no editor — ficou como estava.")
            continue
        bytes_[off] = codigo
        if v in (COM_JOGADOR_ATAQUE if ataque else COM_JOGADOR_DEFESA):
            j = ins.get(campo_jog)
            vj = vaga_de(j) if j else None
            if vj is None:   # sem jogador no site (ou fora do elenco): fica o que o jogo tinha, se ainda vale
                vj = tatica[off + 4] if tatica[off + 4] < len(e.vagas) else 0
            bytes_[off + 4] = vj
        else:
            bytes_[off + 4] = 0
    sub = x.get("substituicoesAutomaticas")
    if sub in (1, 2, 3, 4):
        bytes_[SUBSTITUICOES] = sub - 1
    return refs, bytes_


def avisos_duplicadas(escalacoes):
    n = Counter(x["teamName"] for x in escalacoes)
    return [f"{t}: {k} escalações ativas no site — não mexi (deixe só uma ativa)." for t, k in sorted(n.items()) if k > 1]


def planejar(data, offs, escalacoes, tid_do_time, pes_de, nome_do_pid=str):
    """O que muda em cada time para ficar igual ao site. Não grava nada. `escalacoes` = /api/admin/pes/escalacoes
    (só as ativas). Devolve (mudancas, avisos, iguais); mudanca = {tid, time, formacao, conjuntos, escalacao,
    troca_formacao, origem, papeis_antes, papeis_depois, entram, saem}."""
    elencos = abrir_elencos(data, offs)
    formacoes = formacoes_do_save(data, elencos)
    por_papel = pontos_por_papel(formacoes)
    mudancas, avisos, iguais = [], avisos_duplicadas(escalacoes), []
    repetidos = {t for t, k in Counter(x["teamName"] for x in escalacoes).items() if k > 1}
    for x in escalacoes:
        time, nome = x["teamName"], x["formacao"]
        if time in repetidos:
            continue
        tid = tid_do_time(time)
        if tid is None or tid not in elencos:
            avisos.append(f"{time}: não achei o time no jogo.")
            continue
        e = elencos[tid]
        lugares = x["titulares"]
        vaga_do_pid = {v[0]: k for k, v in enumerate(e.vagas)}
        vagas, faltam = [], []
        for l in lugares:
            pid = pes_de(l) if l.get("playerId") is not None else None
            if l.get("playerId") is None:
                faltam.append(f"{l['codigo']} vazio")
            elif pid is None:
                faltam.append(f"{l.get('jogador') or l['codigo']} sem ID do PES")
            elif pid not in vaga_do_pid:
                faltam.append(f"{nome_do_pid(pid)} não está no elenco do jogo")
            else:
                vagas.append(vaga_do_pid[pid])
        if len(lugares) != 11 or faltam or len(set(vagas)) != 11:
            avisos.append(f"{time}: não mexi — " + ("; ".join(faltam) or "titulares incompletos no site") + ".")
            continue

        papeis = [papel_do_lugar(l, por_papel) for l in lugares]
        atual = conjuntos(data, e)
        conj, mapa, origem = escolher_formacao(atual[:TAM_CONJUNTO], papeis, lugares, por_papel)
        titulares = [None] * 11
        for i, k in enumerate(mapa):
            titulares[k] = vagas[i]

        banco = []
        for r in x.get("reservas") or []:
            v = vaga_do_pid.get(pes_de(r))
            if v is not None and v not in titulares and v not in banco:
                banco.append(v)
        resto = [v for v in e.escalacao if v not in titulares and v not in banco]
        nova_escalacao = titulares + banco + resto

        novo = atual if conj == atual[:TAM_CONJUNTO] else conj * len(CONJUNTOS)
        tatica = bytes(data[e.off_tatica:e.off_tatica + 628])
        refs, extras = tatica_do_site(x, e, tatica, lambda j: vaga_do_pid.get(pes_de(j)), avisos)
        extras = {o: b for o, b in extras.items() if tatica[o] != b}
        muda_funcoes = refs != e.refs
        if nova_escalacao == e.escalacao and novo == atual and not muda_funcoes and not extras:
            iguais.append(time)
            continue
        antes = {e.vagas[v][0] for v in e.escalacao[:11]}
        depois = {e.vagas[v][0] for v in titulares}
        mudancas.append({"tid": tid, "time": time, "formacao": nome, "conjuntos": novo,
                         "escalacao": nova_escalacao, "troca_formacao": novo != atual, "origem": origem,
                         "papeis_antes": nomes_papeis(atual), "papeis_depois": nomes_papeis(novo),
                         "refs": refs, "extras": extras, "troca_funcoes": muda_funcoes,
                         "troca_instrucoes": bool(extras),
                         "troca_lugares": nova_escalacao != e.escalacao,
                         "entram": [nome_do_pid(p) for p in depois - antes],
                         "saem": [nome_do_pid(p) for p in antes - depois]})
    return mudancas, avisos, iguais


def aplicar(data, offs, mudancas):
    """Escreve no `data` (bytearray) formação, ordem, funções especiais e instruções de cada mudança."""
    elencos = abrir_elencos(data, offs)
    for m in mudancas:
        e = elencos[m["tid"]]
        e.escalacao = list(m["escalacao"])
        e.refs = list(m["refs"])
        e.gravar(data)
        data[e.off_tatica + INICIO:e.off_tatica + FIM] = m["conjuntos"]
        for off, b in m["extras"].items():
            data[e.off_tatica + off] = b
