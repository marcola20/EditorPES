# -*- coding: utf-8 -*-
"""Overall estimado e ajuste por observação.

Fórmula (referencia/formula_pes21.json), dois formatos:
  v1: linear por posição/grupo: overall = soma(peso·atributo) + c
  v2: por posição, "curva + pé fraco": s = soma(w1·[atributos, pé fraco]) ; overall = soma(w2·[atributos, pé fraco,
      degraus de s]) — a soma ponderada passa por uma curva (fracos e craques ficam abaixo do que a soma linear
      daria) e o pé fraco entra na conta. Ajustada no pesdb.net; no jogo do Marcos acerta ~72% exato.
O overall VISTO no jogo é a verdade; o ajuste parte dele (ver diferenca_jogo).
"""
import json
import math
from dataclasses import dataclass, field

from .formato import IDX, MAX_ATRIB, MIN_ATRIB, POSICOES, SIGLAS

GRUPO_POS = ["GK", "CB", "FB", "FB", "DMF", "CMF", "WM", "WM", "AMF", "WF", "WF", "SS", "CF"]

# Atributos que cada estilo de jogo pede (código = índice em formato.ESTILOS). Vêm primeiro na hora de subir.
ESTILO_ATRIB = {
    1: ["OA", "FIN", "ACC", "SPD"], 2: ["OA", "ACC", "SPD", "BC"], 3: ["FIN", "OA", "HEA", "PHY"],
    4: ["HEA", "PHY", "JMP", "BC"], 5: ["DRI", "LP", "BC", "TIG"], 6: ["SPD", "ACC", "DRI", "FIN"],
    7: ["SPD", "DRI", "ACC", "TIG"], 8: ["LOF", "CUR", "SPD", "STA"], 9: ["BC", "DRI", "LP", "TIG"],
    10: ["OA", "FIN", "BC", "DRI"], 11: ["STA", "BW", "LP", "DA"], 12: ["DA", "BW", "PHY", "HEA"],
    13: ["BW", "AGG", "DA", "STA"], 14: ["LP", "LOF", "BC", "TIG"], 15: ["SPD", "STA", "LOF", "ACC"],
    16: ["DA", "BW", "STA", "SPD"], 17: ["SPD", "STA", "FIN", "OA"], 18: ["DA", "BW", "HEA", "OA"],
    19: ["LP", "LOF", "DA", "BC"], 20: ["GKA", "GKR", "GKRE", "GKC"], 21: ["GKA", "GKR", "GKRE", "GKC"],
}
PESO_RELEVANTE = 0.05   # atributos com peso acima disso entram no ajuste
# Para quando o estimado chega a 0,1 do alvo, ou seja, mira o CENTRO do alvo. O overall visto esconde a fração
# (um "86" no jogo vai de 85,5 a 86,49), então a mudança tem que ser da diferença inteira: com 0,3 de folga
# o Crespo desceu só 0,75 e continuou 86 no jogo.
TOLERANCIA = 0.1


def arredondar(x):
    return math.floor(x + 0.5)


class Formula:
    def __init__(self, caminho):
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
        self.v2 = dados.get("versao") == 2
        if self.v2:
            self.nos = dados["nos"]
            self.modelos = dados["posicoes"]
            self.pe_padrao = tuple(dados.get("pe_padrao", (2, 2)))
        else:
            self.grupos = dados

    # ------------------------------------------------------------ v1
    def _grupo(self, pos):
        """v1: pesos da posição exata (LB, RMF…) quando o arquivo tem; senão, os do grupo (FB, WM…)."""
        return self.grupos.get(POSICOES[pos]) or self.grupos[GRUPO_POS[pos]]

    # ------------------------------------------------------------ v2
    def _pe(self, pe):
        uso, prec = pe or self.pe_padrao
        return [1.0 if uso == k else 0.0 for k in (2, 3, 4)] + [1.0 if prec == k else 0.0 for k in (2, 3, 4)]

    def _soma(self, valores, pos, pe):
        m = self.modelos[POSICOES[pos]]
        x = list(valores) + self._pe(pe) + [1.0]
        return m, x, sum(a * b for a, b in zip(m["w1"], x))

    def conta(self, valores, pos, pe=None):
        """Overall estimado na posição `pos`. pe = (uso, precisão) do pé fraco (só no v2; None = o mais comum)."""
        if not self.v2:
            g = self._grupo(pos)
            return sum(w * x for w, x in zip(g["p"], valores)) + g["c"]
        m, x, soma = self._soma(valores, pos, pe)
        x2 = x[:-1] + [max(0.0, soma - t) for t in self.nos] + [1.0]
        return sum(a * b for a, b in zip(m["w2"], x2))

    def pesos(self, pos, valores=None, pe=None):
        """Quanto 1 ponto em cada atributo mexe no overall (no v2 depende de onde o jogador está na curva)."""
        if not self.v2:
            return self._grupo(pos)["p"]
        m = self.modelos[POSICOES[pos]]
        if valores is None:
            soma = 70.0
        else:
            _, _, soma = self._soma(valores, pos, pe)
        n = len(m["w1"]) - 1
        curva = sum(m["w2"][n + k] for k, t in enumerate(self.nos) if soma > t)
        return [m["w2"][i] + curva * m["w1"][i] for i in range(25)]

    def por_posicao(self, valores, pe=None):
        """Overall estimado em cada uma das 13 posições."""
        return [self.conta(valores, p, pe) for p in range(len(GRUPO_POS))]


@dataclass
class ResultadoAjuste:
    novo: list
    estimado: float           # overall que o jogo deve mostrar com os novos atributos
    alcancou: bool
    avisos: list = field(default_factory=list)

    def mudancas(self, atual):
        return {SIGLAS[i]: self.novo[i] - atual[i] for i in range(len(atual)) if self.novo[i] != atual[i]}


def ordem_prioridade(formula, pos, estilo, valores=None, pe=None):
    """Estilo de jogo primeiro, depois os maiores pesos da posição. Goleiro: só atributos de goleiro."""
    w = formula.pesos(pos, valores, pe)
    permitidos = set(range(20, 25)) if pos == 0 else set(range(20))
    por_peso = sorted(range(len(w)), key=lambda i: -w[i])
    lista = [IDX[s] for s in ESTILO_ATRIB.get(estilo, [])] + [i for i in por_peso if w[i] > PESO_RELEVANTE]
    return [i for i in dict.fromkeys(lista) if i in permitidos]


def historico(observacao):
    """Todas as vezes que o overall foi visto no jogo (a mais nova por último)."""
    if not observacao:
        return []
    return observacao.get("historico") or [{k: observacao[k] for k in ("visto", "pos", "atributos", "data")
                                            if k in observacao}]


def _intervalo(pontos, escala):
    """Faixa de `diferenca` em que jogo = escala·fórmula + diferenca explica todas as observações."""
    lo = max(v - 0.5 - escala * f for f, v in pontos)
    hi = min(v + 0.5 - escala * f for f, v in pontos)
    return lo, hi


def diferenca_jogo(formula, observacao, pos, pe=None):
    """Como o jogo difere da fórmula para este jogador: (diferenca, margem, escala), ou None.

    Modelo local: jogo ≈ escala·fórmula + diferenca. Cada observação diz que o valor real estava entre visto-0,5
    e visto+0,5.
      - Se todas cabem com escala 1 (os pesos da fórmula), junta todas e a fração escondida fica apertada.
      - Se não cabem (ex.: Réver: tirar -0,96 na fórmula derrubou 2 no jogo), procura a escala que explica todas
        com mais folga: para este jogador, esses atributos pesam mais (ou menos) do que a fórmula acha.
      - Se nada explica, fica com as observações mais novas que são coerentes entre si.
    """
    hist = [h for h in historico(observacao) if h.get("pos") == pos]
    if not hist:
        return None
    pontos = [(formula.conta(h["atributos"], pos, pe), h["visto"]) for h in hist]
    lo, hi = _intervalo(pontos, 1.0)
    if lo < hi:
        return (lo + hi) / 2, (hi - lo) / 2, 1.0
    melhor = None
    for k in range(50, 301):
        escala = k / 100
        lo, hi = _intervalo(pontos, escala)
        if hi - lo > 1e-6 and (melhor is None or hi - lo > melhor[1] - melhor[0] + 1e-9):
            melhor = (lo, hi, escala)
    if melhor:
        lo, hi, escala = melhor
        return (lo + hi) / 2, (hi - lo) / 2, escala
    lo, hi = -math.inf, math.inf
    for f, v in reversed(pontos):
        a, b = v - 0.5 - f, v + 0.5 - f
        if max(lo, a) >= min(hi, b):
            break
        lo, hi = max(lo, a), min(hi, b)
    return (lo + hi) / 2, (hi - lo) / 2, 1.0


def ajustar(formula, atual, original, pos, estilo, visto, alvo, permitir_abaixo_original=False, diferenca=None,
            escala=1.0, pe=None):
    """Sobe/desce atributos para o jogo passar a mostrar `alvo`, sabendo que hoje mostra `visto`.

    atual     = atributos gravados hoje (os que o jogo usou quando mostrou `visto`)
    original  = atributos antes de qualquer edição (None = desconhecido; aí vale `atual`)
    diferenca, escala = jogo ≈ escala·fórmula + diferenca (do histórico de observações);
                        padrão: escala 1 e diferenca = visto - fórmula
    Subir: atributos do estilo + maiores pesos da posição, 1 ponto por vez em rodízio.
    Descer: primeiro desfaz o que foi subido em relação ao original (maior peso primeiro);
            só desce abaixo do original se `permitir_abaixo_original`.
    No fim, "equilibra": trocas de +1 num atributo e -1 em outro para cair no centro do alvo.
    """
    original = original or atual
    w = [escala * x for x in formula.pesos(pos, atual, pe)]   # quanto 1 ponto mexe no overall DESTE jogador
    if diferenca is None:
        diferenca = visto - escala * formula.conta(atual, pos, pe)

    def estimado(x):
        return escala * formula.conta(x, pos, pe) + diferenca

    novo = list(atual)
    avisos = []
    permitidos = set(range(20, 25)) if pos == 0 else set(range(20))
    prio = ordem_prioridade(formula, pos, estilo, atual, pe)

    def rodizio(indices, passo, limite, parar):
        while not parar():
            mexeu = False
            for i in indices:
                if parar():
                    break
                if (passo > 0 and novo[i] < limite(i)) or (passo < 0 and novo[i] > limite(i)):
                    novo[i] += passo
                    mexeu = True
            if not mexeu:
                return False
        return True

    ok = True
    subindo = estimado(novo) < alvo
    if estimado(novo) < alvo - TOLERANCIA:
        ok = rodizio(prio, +1, lambda i: MAX_ATRIB, lambda: estimado(novo) >= alvo - TOLERANCIA)
        if not ok:
            avisos.append(f"Os atributos da posição chegaram a {MAX_ATRIB}; não dá para passar de "
                          f"{arredondar(estimado(novo))}.")
    elif estimado(novo) > alvo + TOLERANCIA:
        parar = lambda: estimado(novo) <= alvo + TOLERANCIA
        subidos = sorted([i for i in range(len(novo)) if novo[i] > original[i] and w[i] > 0], key=lambda i: -w[i])
        ok = rodizio(subidos, -1, lambda i: original[i], parar)
        if not ok:
            if permitir_abaixo_original:
                descer = [i for i in sorted(range(len(w)), key=lambda i: -w[i])
                          if w[i] > PESO_RELEVANTE and i in permitidos]
                ok = rodizio(descer, -1, lambda i: MIN_ATRIB, parar)
                if not ok:
                    avisos.append(f"Atributos da posição já estão em {MIN_ATRIB}.")
            else:
                avisos.append("Já voltei tudo o que tinha sido subido; para baixar mais, marque "
                              "\"permitir baixar abaixo do original\".")

    if ok and novo != atual:
        # Equilibrar: quem pode subir (subindo: prioridade até 99; descendo: devolver o que desceu agora) e quem
        # pode descer (até o original, ou 40 com permissão). Aceita a troca que mais aproxima do centro do alvo.
        if subindo:
            sobe = {i: MAX_ATRIB for i in prio}
        else:
            sobe = {i: atual[i] for i in range(len(novo)) if novo[i] < atual[i]}
        piso = (lambda i: MIN_ATRIB) if permitir_abaixo_original else (lambda i: original[i])
        desce = {i: piso(i) for i in range(len(novo)) if i in permitidos and w[i] > 0 and (i in prio or novo[i] != atual[i])}
        for _ in range(40):
            erro = abs(estimado(novo) - alvo)
            if erro <= TOLERANCIA:
                break  # já está no centro: não mexe em mais atributos à toa
            melhor, troca = erro, None
            ups = [i for i, lim in sobe.items() if novo[i] < lim]
            downs = [i for i, lim in desce.items() if novo[i] > lim]
            def erro_com(mudancas):
                teste = list(novo)
                for i, passo in mudancas:
                    teste[i] += passo
                return abs(estimado(teste) - alvo)

            for i in ups:
                e = erro_com(((i, +1),))
                if e < melhor - 1e-9:
                    melhor, troca = e, ((i, +1),)
            for j in downs:
                e = erro_com(((j, -1),))
                if e < melhor - 1e-9:
                    melhor, troca = e, ((j, -1),)
            for i in ups:
                for j in downs:
                    if i != j:
                        e = erro_com(((i, +1), (j, -1)))
                        if e < melhor - 1e-9:
                            melhor, troca = e, ((i, +1), (j, -1))
            if troca is None:
                break
            for i, passo in troca:
                novo[i] += passo
    return ResultadoAjuste(novo, estimado(novo), not avisos, avisos)


def calibrado(formula, observacao, valores, pos, pe=None):
    """Overall esperado no jogo pelas observações ({visto, pos, atributos[, historico]}). None se não se aplica."""
    d = diferenca_jogo(formula, observacao, pos, pe)
    return None if d is None else d[2] * formula.conta(valores, pos, pe) + d[0]
