# -*- coding: utf-8 -*-
"""Testes do núcleo do editor. Lê o save/banco reais, mas só GRAVA em cópias temporárias.

    python testes\\teste_editor.py
"""
import dataclasses
import json
import math
import os
import random
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from editor import gravacao  # noqa: E402
from editor.config import REFERENCIA, Config  # noqa: E402
from editor.elencos import ErroElenco  # noqa: E402
from editor.formato import IDX, ficha_real, registro, atributos_save  # noqa: E402
from editor.overall import Formula, ajustar, arredondar  # noqa: E402
from editor.sessao import Sessao  # noqa: E402

falhas = 0


def confere(cond, msg):
    global falhas
    print(("  ok   " if cond else "  FALHA ") + msg)
    falhas += not cond


def teste_formula():
    print("fórmula x overall real visto no jogo (obs_reais.json)")
    f = Formula(Config().formula)
    grupo_pos = {"GK": 0, "CB": 1, "FB": 2, "DMF": 4, "CMF": 5, "WM": 6, "AMF": 8, "WF": 9, "SS": 11, "CF": 12}
    obs = json.load(open(os.path.join(REFERENCIA, "obs_reais.json"), encoding="utf-8"))
    erros = [f.conta(a, grupo_pos[g]) - visto for _, g, visto, a in obs]
    media = sum(map(abs, erros)) / len(erros)
    confere(media < 1.0, f"erro médio {media:.2f}")


def teste_ajuste():
    print("ajuste por observação")
    f = Formula(Config().formula)
    # Morientes (CF) visto 84; quer 87
    a = [88, 81, 79, 81, 81, 73, 83, 92, 69, 78, 76, 74, 79, 84, 85, 66, 77, 45, 53, 61, 40, 40, 40, 40, 40]
    r = ajustar(f, a, a, 12, 1, 84, 87)
    confere(r.alcancou and arredondar(r.estimado) == 87, f"subir 84->87 estima {r.estimado:.2f}")
    confere(r.novo[20:] == a[20:], "CA não mexe em goleiro")
    confere(r.novo[IDX["OA"]] > a[IDX["OA"]] and r.novo[IDX["FIN"]] > a[IDX["FIN"]], "Oportunista sobe OA e FIN")
    # descer de volta: desfaz exatamente o que subiu
    r2 = ajustar(f, r.novo, a, 12, 1, 87, 84)
    confere(r2.alcancou and arredondar(r2.estimado) == 84 and all(a[i] <= r2.novo[i] <= r.novo[i] for i in range(25)),
            f"descer 87->84 só desfaz subidas ({r2.estimado:.2f})")
    # descer abaixo do original: bloqueado sem permissão, liberado com
    r3 = ajustar(f, a, a, 12, 1, 84, 82)
    confere(not r3.alcancou and r3.novo == a, "não baixa abaixo do original sem permissão")
    r4 = ajustar(f, a, a, 12, 1, 84, 82, permitir_abaixo_original=True)
    confere(r4.alcancou and arredondar(r4.estimado) == 82, f"baixa com permissão ({r4.estimado:.2f})")
    # goleiro: só atributos de goleiro
    g = [40, 60, 51, 54, 60, 65, 40, 65, 60, 51, 53, 57, 75, 78, 71, 73, 63, 45, 51, 56, 81, 77, 78, 87, 81]
    r5 = ajustar(f, g, g, 0, 0, 73, 78)
    confere(r5.alcancou and r5.novo[:20] == g[:20], f"goleiro 73->78 só GK ({r5.mudancas(g)})")


def teste_equilibrio_e_historico():
    print("equilíbrio e histórico de observações")
    from editor.overall import calibrado, diferenca_jogo
    f = Formula(Config().formula)
    a = [88, 81, 79, 81, 81, 73, 83, 92, 69, 78, 76, 74, 79, 84, 85, 66, 77, 45, 53, 61, 40, 40, 40, 40, 40]
    fa = f.conta(a, 12)
    b = list(a)
    b[IDX["FIN"]] += 3
    fb = f.conta(b, 12)
    visto_b = math.floor(fa + 0.3 + (fb - fa) + 0.5)   # jogo = fórmula + 0,3
    obs = {"historico": [{"visto": math.floor(fa + 0.3 + 0.5), "pos": 12, "atributos": a},
                         {"visto": visto_b, "pos": 12, "atributos": b}]}
    meio, margem, escala = diferenca_jogo(f, obs, 12)
    confere(margem < 0.5 and meio - margem <= 0.3 < meio + margem,
            f"2 observações apertam a fração: diferença {meio:+.2f} ±{margem:.2f} (real +0,30)")
    confere(arredondar(calibrado(f, obs, b, 12)) == visto_b and escala == 1.0,
            "esperado bate com a última observação")
    # caso Réver: -0,96 na fórmula derrubou 2 no jogo -> escala ~2; para subir 1, mexe em ~metade
    rev_a = [60, 70, 65, 59, 71, 69, 57, 88, 62, 52, 81, 78, 73, 86, 86, 82, 84, 92, 91, 91, 40, 40, 40, 40, 40]
    rev_b = [60, 70, 65, 59, 71, 69, 57, 87, 62, 52, 80, 78, 73, 85, 85, 82, 83, 91, 91, 91, 40, 40, 40, 40, 40]
    obs_r = {"historico": [{"visto": 87, "pos": 1, "atributos": rev_a}, {"visto": 85, "pos": 1, "atributos": rev_b}]}
    d = diferenca_jogo(f, obs_r, 1)
    r = ajustar(f, rev_b, rev_b, 1, 0, 85, 86, diferenca=d[0], escala=d[2])
    subiu = f.conta(r.novo, 1) - f.conta(rev_b, 1)
    queda = f.conta(rev_a, 1) - f.conta(rev_b, 1)
    confere(d[2] > 1.5 and 0.3 * queda < subiu < 0.7 * queda and r.novo != rev_a,
            f"Réver 85->86: escala {d[2]:.2f}, sobe {subiu:.2f} na fórmula (metade de {queda:.2f}), não volta ao 87")
    # equilíbrio: em 300 jogadores reais, com alvos de -3 a +3, o estimado cai perto do centro do alvo
    s = Sessao(Config())
    s.carregar()
    rnd = random.Random(3)
    amostra = rnd.sample([j for j in s.jogadores.values() if j.id in s.times_do], 300)
    fora = 0
    for j in amostra:
        visto = arredondar(s.formula.conta(j.atributos, j.pos))
        alvo = max(45, min(95, visto + rnd.choice([-3, -2, -1, 1, 2, 3])))
        r = ajustar(s.formula, j.atributos, None, j.pos, j.estilo, visto, alvo, permitir_abaixo_original=True)
        if r.alcancou and abs(r.estimado - alvo) > 0.15:
            fora += 1
    confere(fora <= 3, f"equilíbrio: {300 - fora}/300 ficam a até 0,15 do centro do alvo")


def teste_leitura():
    print("leitura do save/banco reais")
    s = Sessao(Config())
    s.carregar()
    confere(len(s.jogadores) == 23744, f"{len(s.jogadores)} jogadores")
    confere(len(s.elencos) >= 700, f"{len(s.elencos)} elencos")
    fontes = sum(j.fonte == "save" for j in s.jogadores.values())
    confere(fontes > 1000, f"{fontes} com ficha real no save")
    achados, total = s.buscar("morientes")
    confere(any("Morientes" in j.nome for j in achados), f"busca 'morientes': {[j.nome for j in achados][:3]}")
    achados, _ = s.buscar("84")
    confere(achados and achados[0].id == 84, f"busca por ID 84: {achados[0].nome if achados else '-'}")
    santos = next(t for t, n in s.times_ordenados() if n == "Santos")
    el = s.elenco(santos)
    confere(len(el) >= 12, f"Santos com {len(el)} jogadores; ex.: {el[0][0].nome} ({s.overall(el[0][0].id):.1f})")
    print("ligações com o site")
    from editor.ligacoes import Regra
    regra = Regra(s)
    pid, _, como = regra.ligar({"name": "Coutinho", "positionId": 7, "age": 17, "teamName": "Cruzeiro"})
    confere(pid == 14433, f"regra do site liga 'Coutinho' ao do Criciúma ({como}) — por isso existe a confirmação")
    confere(s.ligacoes.pes_de(1314) == 42641, "ligação confirmada do Coutinho = Philippe Coutinho (42641)")
    confere(s.alvo_site(42641) is not None, f"alvo do site do Philippe Coutinho: {s.alvo_site(42641)}")
    print("jogador que pula número no jogo (84 -> 86)")
    j = next(p for p in s.jogadores.values() if p.fonte == "save" and p.pos == 5 and p.id in s.times_do)
    f = lambda a: s.formula.conta(a, j.pos, j.pe)
    baixo = list(j.atributos)
    alto = list(j.atributos)
    for k in (IDX["LP"], IDX["BC"], IDX["DRI"]):
        alto[k] = min(99, alto[k] + 1)
    alvo = round(f(baixo)) + 1
    guardado = s.observacoes.get(str(j.id))
    s.observacoes[str(j.id)] = {"visto": alvo + 1, "pos": j.pos, "atributos": alto, "historico": [
        {"visto": alvo - 1, "pos": j.pos, "atributos": baixo, "data": "t1"},
        {"visto": alvo + 1, "pos": j.pos, "atributos": alto, "data": "t2"}]}
    r = s.ajustar(j.id, alvo + 1, alvo, registrar=False)
    meio = (f(baixo) + f(alto)) / 2
    confere(abs(f(r.novo) - meio) < 0.15 and f(baixo) < f(r.novo) < f(alto),
            f"vai para o meio: {f(baixo):.2f} (deu {alvo - 1}) < {f(r.novo):.2f} < {f(alto):.2f} (deu {alvo + 1})")
    s.descartar(j.id)
    if guardado is None:
        s.observacoes.pop(str(j.id), None)
    else:
        s.observacoes[str(j.id)] = guardado
    return s


def teste_gravacao(s_real):
    print("gravação completa em cópias temporárias")
    tmp = tempfile.mkdtemp(prefix="teste_editorpes_")
    try:
        os.makedirs(os.path.join(tmp, "pesdb"))
        shutil.copy2(s_real.cfg.save, os.path.join(tmp, "EDIT00000000"))
        for n in ("Player.bin", "Team.bin", "CompetitionEntry.bin"):
            shutil.copy2(os.path.join(s_real.cfg.pasta_banco, n), os.path.join(tmp, "pesdb", n))
        cfg = dataclasses.replace(Config(), save=os.path.join(tmp, "EDIT00000000"),
                                  banco=os.path.join(tmp, "pesdb", "Player.bin"),
                                  backups=os.path.join(tmp, "backups"), observacoes=os.path.join(tmp, "obs.json"),
                                  ligacoes=os.path.join(tmp, "ligacoes.json"), site_cache=os.path.join(tmp, "sc.json"),
                                  a_conferir=os.path.join(tmp, "a_conferir.json"),
                                  evolucoes=os.path.join(tmp, "evolucoes.json"),
                                  liga_base=os.path.join(tmp, "liga_base.json"),
                                  processos_proibidos=())  # só cópias: pode rodar com o jogo aberto
        s = Sessao(cfg)
        s.carregar()
        do_save = next(j for j in s.jogadores.values() if j.fonte == "save" and j.pos == 12)
        do_banco = next(j for j in s.jogadores.values() if j.fonte == "banco" and j.pos == 5 and j.id in s.times_do)
        vis_s, vis_b = arredondar(s.overall(do_save.id)), arredondar(s.overall(do_banco.id))
        r1 = s.ajustar(do_save.id, vis_s, vis_s + 2)
        r2 = s.ajustar(do_banco.id, vis_b, vis_b + 3)
        esperado = {do_save.id: r1.novo, do_banco.id: r2.novo}
        info = s.gravar()
        confere(info["gravou_save"] and info["gravou_banco"], "gravou save e banco")
        confere(os.path.exists(info["save"]) and os.path.exists(info["banco"]), "backups criados")
        s2 = Sessao(cfg)
        s2.carregar()
        for pid, novo in esperado.items():
            j = s2.jogadores[pid]
            confere(j.atributos == novo, f"{j.nome} ({j.fonte}) relido com os novos atributos")
        confere(s2.jogadores[do_banco.id].fonte == "banco", "jogador do banco continua no banco")
        # só a área de jogadores mudou no save
        ini = 0x9D4648
        confere(s2.data[ini:] == s_real.data[ini:], "elencos/táticas intactos")
        # observação calibrada: visto + diferença
        c = s2.overall_calibrado(do_save.id)
        confere(c is not None and arredondar(c) == vis_s + 2, f"calibrado depois de gravar: {c:.2f}")

        # recusas
        data, banco = bytearray(s2.data), bytearray(s2.banco)
        data[0x9D4648 + 10] ^= 1
        try:
            gravacao.gravar(cfg, s2.save_raw, s2.data, data, s2.banco_raw, s2.banco, banco)
            confere(False, "recusa mudança fora da área de jogadores")
        except gravacao.ErroGravacao as e:
            confere(True, f"recusa mudança fora da área de jogadores ({e})")
        # "grava quando o PES fechar": o jogo grava o save antes do editor
        outro = next(j for j in s2.jogadores.values() if j.fonte == "save" and j.id not in (do_save.id, do_banco.id))
        meu_save = [min(99, v + 1) for v in s2.jogadores[do_save.id].atributos]
        meu_banco = [min(99, v + 1) for v in s2.jogadores[do_banco.id].atributos]
        s2.definir(do_save.id, meu_save)
        s2.definir(do_banco.id, meu_banco)
        jogo = Sessao(cfg)           # faz o papel do jogo
        jogo.carregar()
        do_jogo = [max(40, v - 1) for v in jogo.jogadores[outro.id].atributos]
        jogo.definir(outro.id, do_jogo)
        jogo.definir(do_banco.id, [max(40, v - 1) for v in jogo.jogadores[do_banco.id].atributos])
        jogo.gravar()
        info, conflitos = s2.gravar_reaplicando()
        s4 = Sessao(cfg)
        s4.carregar()
        confere(info is not None and s4.jogadores[do_save.id].atributos == meu_save,
                "gravar depois do jogo: reaplica a alteração do editor")
        confere(s4.jogadores[outro.id].atributos == do_jogo, "gravar depois do jogo: mantém o que o jogo gravou")
        confere(conflitos == [do_banco.id] and s4.jogadores[do_banco.id].atributos != meu_banco,
                "jogador que o jogo também mudou fica de fora (não passa por cima)")

        s2 = s4
        s2.definir(do_save.id, [min(99, v + 1) for v in s2.jogadores[do_save.id].atributos])
        with open(cfg.save, "ab") as f:
            f.write(b"\0")  # simula o jogo regravando o save
        try:
            s2.gravar()
            confere(False, "recusa quando o save mudou no disco")
        except gravacao.ErroGravacao as e:
            confere(True, f"recusa quando o save mudou no disco ({e})")

        teste_evolucoes(cfg)
        teste_transferencias_site(cfg)
        teste_escalacoes(cfg)
        teste_liga_base(cfg)
        teste_liga_base_academias(cfg)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def teste_evolucoes(cfg):
    """Evolução da venda rápida: soma no jogo, grava, avisa o site e não aplica duas vezes."""
    print("evoluções do site (venda rápida)")
    from editor import site_api
    s = Sessao(cfg)
    s.carregar()
    j = next(j for j in s.jogadores.values() if j.fonte == "save" and j.pos == 12 and max(j.atributos) < 95)
    sid = 999999
    s.ligacoes.definir(sid, j.id, "confirmado", "teste")
    mudancas = [0] * 25
    mudancas[IDX["FIN"]], mudancas[IDX["OA"]] = 2, 1
    evo = {"id": 77, "playerId": sid, "pesId": j.id, "nome": j.nome, "motivo": "Venda rápida",
           "overallAntes": 80, "overallDepois": 81, "mudancas": mudancas}
    antes = list(j.atributos)
    aplicadas, avisos = s.aplicar_evolucoes([evo, {**evo, "id": 78, "pesId": None, "nome": "Sem ID"}])
    esperado = [a + d for a, d in zip(antes, mudancas)]
    confere(len(aplicadas) == 1 and s.pendentes.get(j.id) == esperado, "soma as mudanças nos atributos do jogo")
    confere(len(avisos) == 1, "avisa quem não tem ID do PES")
    confere(s.aplicar_evolucoes([evo]) == ([], []), "não aplica a mesma evolução duas vezes")

    enviados = []

    class SiteFalso:
        def sincronizar(self, aplicadas, atributos):
            enviados.append((aplicadas, atributos))
            return {"aplicadas": len(aplicadas), "atualizados": len(atributos), "overalls": []}

    original = site_api.Site.de_config
    site_api.Site.de_config = classmethod(lambda cls, c: SiteFalso())
    try:
        s.gravar()
        confere(s.jogadores[j.id].atributos == esperado, "evolução gravada no save")
        confere(s.aplicar_evolucoes([evo]) == ([], []), "gravada e sem confirmação do site: não aplica de novo")
        s.sincronizar_site()
        confere(enviados and enviados[0][0] == [77], "avisa o site da evolução aplicada")
        confere(enviados and enviados[0][1] == [{"playerId": sid, "atributos": esperado, "posicaoPes": 12,
                                                 "peFracoUso": j.pe_uso, "peFracoPrecisao": j.pe_prec}],
                "manda ao site os atributos que ficaram no jogo")
        confere(s.sincronizar_site() is None, "depois de confirmado, não manda de novo")
    finally:
        site_api.Site.de_config = original


def teste_transferencias_site(cfg):
    """Conferência de transferências: troca entre times do site, chegada de fora, dispensa; depois de gravar, bate."""
    print("conferência de transferências do site")
    s = Sessao(cfg)
    s.carregar()
    with open(cfg.site_times, encoding="utf-8") as f:
        times = json.load(f)["times"]
    lista = [{"name": s.jogadores[pid].nome, "teamName": nome, "pesId": pid}
             for nome, tid in times.items() for pid, _ in s.elencos[tid]]
    confere(s.conferir_transferencias(lista)[0] == [], "site igual ao jogo: nada a fazer")
    (nome_a, a), (nome_b, b) = [(n, t) for n, t in times.items() if len(s.elencos[t]) >= 14][:2]
    pa = next(p for p, _ in s.elencos[a] if s.jogadores[p].pos != 0)
    pb, pc = [p for p, _ in s.elencos[b] if s.jogadores[p].pos != 0][:2]
    serie_a = set(times.values())
    pd = next(p for p, ts in s.times_do.items() if p in s.jogadores and len(ts) == 1
              and ts[0] not in serie_a | s.selecoes and len(s.elencos[ts[0]]) >= 14)
    clube_d = s.times_do[pd][0]
    for j in lista:
        if j["pesId"] == pa:
            j["teamName"] = nome_b
        elif j["pesId"] == pb:
            j["teamName"] = nome_a
        elif j["pesId"] == pc:
            j["teamName"] = None
    lista += [{"name": s.jogadores[pd].nome, "teamName": nome_a, "pesId": pd},
              {"name": "Sem Ligação", "teamName": nome_a, "pesId": None},
              {"name": "Outro", "teamName": "Time Que Não Existe", "pesId": 1}]
    movs, avisos = s.conferir_transferencias(lista)
    tipos = sorted((m["pid"], m["tipo"]) for m in movs)
    confere(tipos == sorted([(pa, "troca"), (pb, "troca"), (pd, "chegada"), (pc, "dispensa")]),
            f"acha troca, chegada e dispensa ({len(movs)} movimentos)")
    confere(len(avisos) == 2, "avisa quem não tem ID do PES e time do site sem ligação")
    serie_b = s.times_serie_b()
    # Desde 30/11/2026: os 10 times dos veteranos (Série B do save, depois dos 10 da liga de base).
    confere(len(serie_b) == 10 and not set(serie_b) & serie_a and not set(serie_b) & set(s.times_base()),
            f"{len(serie_b)} times da Série B para os dispensados, nenhum do site nem da base")
    dispensa = next(m for m in movs if m["tipo"] == "dispensa")
    pos_c = s.jogadores[pc].pos
    def na_pos(t):
        return sum(s.jogadores[p].pos == pos_c for p, _ in s.elencos[t] if p in s.jogadores)
    confere(dispensa["destino"] in serie_b and na_pos(dispensa["destino"]) == min(map(na_pos, serie_b)),
            f"dispensado vai para a Série B, onde tem menos na posição ({dispensa['para']})")
    n_a, n_b, n_c = len(s.elencos[a]), len(s.elencos[b]), len(s.elencos[dispensa["destino"]])
    s.aplicar_transferencias_do_site(movs)
    s.gravar()
    s2 = Sessao(cfg)
    s2.carregar()
    clubes = {p: [t for t in s2.times_do.get(p, []) if t not in s2.selecoes] for p in (pa, pb, pc, pd)}
    confere(clubes == {pa: [b], pb: [a], pc: [dispensa["destino"]], pd: [a]},
            "cada um no clube do site; dispensado no time da Série B")
    confere(len(s2.elencos[dispensa["destino"]]) == n_c + 1, "time da Série B ganhou o dispensado")
    confere(pd not in [p for p, _ in s2.elencos[clube_d]], "quem chegou saiu do clube antigo")
    confere((len(s2.elencos[a]), len(s2.elencos[b])) == (n_a + 1, n_b - 1), "tamanho dos elencos")
    confere(s2.conferir_transferencias(lista)[0] == [], "depois de gravar, o jogo bate com o site")
    pequeno = [{"name": "x", "teamName": nome_a if k < 11 else None, "pesId": p}
               for k, (p, _) in enumerate(s2.elencos[a])]
    movs, _ = s2.conferir_transferencias(pequeno)
    try:
        s2.aplicar_transferencias_do_site(movs)
        confere(False, "recusa deixar time com menos de 12")
    except ErroElenco as e:
        confere(not s2.transferencias and s2.times[a] in str(e),
                f"recusa deixar time com menos de 12 e não deixa nada pendente ({e})")


def teste_liga_base(cfg):
    """Liga de base: sorteio com jovens do jogo fingindo ser os sem clube do site; grava e confere no save."""
    print("liga de base (Série B do jogo)")
    from editor import liga_base as lb
    from editor.formato import POSICOES
    s = Sessao(cfg)
    s.carregar()
    base, vet = s.times_base(), s.times_veteranos()
    confere(len(base) == 10 and len(vet) == 10 and not set(base) & set(vet), "10 times da base e 10 dos veteranos")
    site_pos = {v: k for k, v in lb.SITE_POS.items()}
    cota = {"GK": 14, "CB": 26, "LB": 8, "RB": 8, "DMF": 9, "CMF": 20, "AMF": 12, "LMF": 3, "RMF": 3, "LWF": 8,
            "RWF": 8, "CF": 20, "SS": 4}
    intocaveis = s.times_intocaveis()
    rnd = random.Random(7)
    jovens = [p for p, j in s.jogadores.items() if j.idade <= 23 and j.pos < len(POSICOES)
              and p in s.times_do and not any(t in intocaveis for t in s.times_do[p])]
    rnd.shuffle(jovens)
    lista = []
    for p in jovens:
        pos = POSICOES[s.jogadores[p].pos]
        if cota.get(pos, 0) > 0:
            cota[pos] -= 1
            lista.append({"playerId": 900000 + len(lista), "name": s.jogadores[p].nome, "positionId": site_pos[pos],
                          "age": s.jogadores[p].idade, "overall": arredondar(s.overall(p)), "teamName": None,
                          "pesId": p})
    velho = next(p for p, _ in s.elencos[base[0]] if s.jogadores[p].idade > 30)   # veterano do site na base
    lista.append({"playerId": 999999, "name": "veterano", "positionId": 2, "age": 33, "overall": 80,
                  "teamName": None, "pesId": velho})
    plano, movs, avisos = s.sortear_liga_base(lista, [], semente=3)
    tamanhos = [len(t["titulares"]) + len(t["reservas"]) for t in plano["times"]]
    confere(sum(tamanhos) == len(lista) - 1 and not plano["fora"] and all(14 <= n <= 15 for n in tamanhos),
            f"143 jovens nos 10 times ({min(tamanhos)}–{max(tamanhos)} por time), o veterano de fora")
    medias = [sum(j["overall"] for j in t["titulares"]) / 11 for t in plano["times"]]
    confere(max(medias) - min(medias) <= 1.0, f"titulares equilibrados ({min(medias):.1f}–{max(medias):.1f})")
    confere(any(m["pid"] == velho and m["destino"] in vet for m in movs), "veterano do site sai da base para os veteranos")
    s.aplicar_liga_base(plano, movs)
    s.gravar()
    s2 = Sessao(cfg)
    s2.carregar()
    from editor.elencos import abrir_elencos
    el = abrir_elencos(s2.data, s2.offs_elencos)
    certos = 0
    for t in plano["times"]:
        e = el[t["tid"]]
        esperado = [j["pid"] for j in t["titulares"] + t["reservas"]]
        papeis = [POSICOES[x] for x in s2.data[e.off_tatica + 4:e.off_tatica + 15]]
        certos += (e.ids == esperado and e.escalacao == list(range(len(esperado)))
                   and papeis == lb.FORMACOES[t["formacao"]])
    confere(certos == 10, "no save: cada time da base com os sorteados, titulares na ordem e a formação certa")
    confere(max(len(s2.elencos[t]) for t in vet) <= 40, "veteranos dentro do limite")
    confere(s2.ligas_do_save() == s.ligas_do_save(), "lista de times das ligas intacta")
    confere(os.path.exists(cfg.liga_base) and len(json.load(open(cfg.liga_base, encoding="utf-8"))["times"]) == 10,
            "sorteio guardado em liga_base.json")



def teste_liga_base_academias(cfg):
    """Liga de base pelas academias do site: cada time da base fica com o elenco da academia de mesmo nome."""
    print("liga de base pelas academias do site")
    from editor import liga_base as lb
    from editor.elencos import abrir_elencos
    from editor.formato import POSICOES
    s = Sessao(cfg)
    s.carregar()
    base = s.times_base()
    site_pos = {v: k for k, v in lb.SITE_POS.items()}
    intocaveis = s.times_intocaveis()
    rnd = random.Random(11)
    pool = [p for p, j in s.jogadores.items() if j.idade <= 27 and j.pos < len(POSICOES)
            and p in s.times_do and not any(t in intocaveis for t in s.times_do[p])]
    rnd.shuffle(pool)
    por_pos = {}
    for p in pool:
        por_pos.setdefault(POSICOES[s.jogadores[p].pos], []).append(p)
    # 10 academias de 16: 2 GK, 5 defesa, 5 meio, 4 ataque (o que o sorteio do site entrega)
    molde = ["GK", "GK", "CB", "CB", "CB", "LB", "RB", "DMF", "CMF", "CMF", "AMF", "CMF", "CF", "CF", "LWF", "RWF"]
    academias, lista = [], []
    for k, tid in enumerate(base):
        jogs = []
        for pos in molde:
            p = por_pos[pos].pop()
            item = {"playerId": 800000 + len(lista), "pesId": p, "nome": s.jogadores[p].nome,
                    "positionId": site_pos[pos], "idade": s.jogadores[p].idade,
                    "overall": arredondar(s.overall(p)), "complemento": False}
            jogs.append(item)
            lista.append({"playerId": item["playerId"], "name": item["nome"], "positionId": item["positionId"],
                          "age": item["idade"], "overall": item["overall"], "teamName": None, "pesId": p})
        academias.append({"academia": f"Academia {k}", "teamName": s.times[tid], "temEscalacao": k == 0,
                          "jogadores": jogs})
    plano, movs, avisos = s.liga_base_das_academias(lista, [], academias, semente=1)
    certo = all(sorted(j["pid"] for j in t["titulares"] + t["reservas"])
                == sorted(j["pesId"] for j in next(a for a in academias if a["teamName"] == t["nome"])["jogadores"])
                for t in plano["times"])
    confere(len(plano["times"]) == 10 and certo and not plano["fora"],
            f"10 times, cada um com os 16 da sua academia ({avisos[:3]})")
    confere(plano["times"][0].get("tem_escalacao_site") and plano["times"][0].get("academia") == "Academia 0",
            "marca o time com escalação no site")
    s.aplicar_liga_base(plano, movs)
    s.gravar()
    s2 = Sessao(cfg)
    s2.carregar()
    el = abrir_elencos(s2.data, s2.offs_elencos)
    confere(all(el[t["tid"]].ids == [j["pid"] for j in t["titulares"] + t["reservas"]] for t in plano["times"]),
            "no save: cada time da base com o elenco da academia, titulares na frente")
    mapa = s2._clubes_dos_times_do_site([])
    confere(all(mapa.get(s2.times[tid]) == tid for tid in base), "escalação do site acha o time da base pelo nome")
    nome0 = plano["times"][0]["nome"]
    da_rodada, _, _ = s2.rodizio_da_rodada(1, pular={nome0})
    confere(nome0 not in [t["nome"] for t in da_rodada["times"]] and len(da_rodada["times"]) == 9,
            "time com escalação no site fica fora do rodízio")


def teste_escalacoes(cfg):
    print("escalações do site no jogo (formação, lugares e banco)")
    from editor import escalacoes as esc
    from editor.elencos import abrir_elencos
    s = Sessao(cfg)
    s.carregar()
    st = json.load(open(cfg.site_times, encoding="utf-8"))["times"]
    el = abrir_elencos(s.data, s.offs_elencos)
    fla, cru = el[st["Flamengo"]], el[st["Cruzeiro"]]
    pes_para_site = {v: k for k, v in esc.SITE_PARA_PES.items()}

    def ids(e, vagas):
        return [e.vagas[v][0] for v in vagas]

    def escalacao(time, molde, titulares, reservas, posicao_pes=None):
        """Como o /api/admin/pes/escalacoes: o lugar k tem o papel e o ponto do lugar k do `molde` (conjunto do
        jogo); o ID do site é o próprio ID do PES."""
        lugares = []
        for k, pid in enumerate(titulares):
            prof, lado = esc.ponto(molde, k)
            lugares.append({"codigo": f"S{k}", "posicaoPes": pes_para_site[molde[k]], "podemJogar": [],
                            "x": (lado - 4) / 0.96, "y": 95 - (prof - 3) * 41 / 40,
                            "playerId": pid, "pesId": pid, "jogador": str(pid)})
        if posicao_pes:
            lugares[posicao_pes[0]].update(posicaoPes=None, podemJogar=posicao_pes[1])
        return {"teamName": time, "formacao": "F", "titulares": lugares,
                "reservas": [{"playerId": p, "pesId": p, "nome": str(p)} for p in reservas]}

    conj_fla, conj_cru = esc.conjuntos(s.data, fla), esc.conjuntos(s.data, cru)
    t_fla, b_fla = ids(fla, fla.escalacao[:11]), ids(fla, fla.escalacao[11:])
    t_cru, b_cru = ids(cru, cru.escalacao[:11]), ids(cru, cru.escalacao[11:])
    ligacoes = [{"playerId": p, "pesId": p} for e in (fla, cru) for p in e.ids]
    dados = {"escalacoes": [escalacao("Flamengo", conj_fla, t_fla, b_fla), escalacao("Cruzeiro", conj_cru, t_cru, b_cru)],
             "ligacoes": ligacoes}
    mud, avisos, iguais = s.conferir_escalacoes(dados)
    confere(not mud and len(iguais) == 2, f"site igual ao jogo: não muda nada ({len(mud)} mudança(s), {avisos})")

    duas = dict(dados, escalacoes=dados["escalacoes"] + [escalacao("Flamengo", conj_cru, t_fla, b_fla)])
    mud, avisos, _ = s.conferir_escalacoes(duas)
    confere(not any(m["time"] == "Flamengo" for m in mud) and any("2 escalações ativas" in a for a in avisos),
            "duas ativas no mesmo time: não mexe e avisa")

    # Flamengo passa a jogar com os papéis do Cruzeiro, 2 reservas entrando e o banco invertido
    novos_tit = b_fla[:2] + t_fla[2:]
    novo_banco = list(reversed(t_fla[:2] + b_fla[2:]))
    dados["escalacoes"][0] = escalacao("Flamengo", conj_cru, novos_tit, novo_banco)
    refs_antes = list(fla.refs)
    cru_antes = bytes(s.data[cru.off_tatica:cru.off_tatica + 628])
    s.pedir_escalacoes(dados)
    info = s.gravar()
    confere([m["time"] for m in info["escalacoes"]] == ["Flamengo"], "grava só o time que mudou")
    s2 = Sessao(cfg)
    s2.carregar()
    e2 = abrir_elencos(s2.data, s2.offs_elencos)[fla.tid]
    c2 = esc.conjuntos(s2.data, e2)
    papel_de = {e2.vagas[e2.escalacao[k]][0]: c2[k] for k in range(11)}
    confere(all(papel_de.get(p) == conj_cru[k] for k, p in enumerate(novos_tit)),
            "cada titular no papel da posição do site")
    confere(sorted(c2[:11]) == sorted(conj_cru[:11]) and c2[:33] == c2[33:66] == c2[66:99],
            f"formação com os papéis do site nos 3 conjuntos ({esc.nomes_papeis(c2)})")
    lado_de = {e2.vagas[e2.escalacao[k]][0]: esc.ponto(c2, k)[1] for k in range(11)}
    ordem_ok = all(lado_de[novos_tit[a]] <= lado_de[novos_tit[b]]
                   for a in range(11) for b in range(11)
                   if conj_cru[a] == conj_cru[b] and esc.ponto(conj_cru, a)[1] < esc.ponto(conj_cru, b)[1])
    confere(ordem_ok, "no mesmo papel, quem está à esquerda no site fica à esquerda no jogo")
    confere(ids(e2, e2.escalacao[11:11 + len(novo_banco)]) == novo_banco, "banco na ordem do site")
    confere(e2.refs == refs_antes and sorted(e2.ids) == sorted(fla.ids), "elenco, capitão e batedores intactos")
    confere(bytes(s2.data[cru.off_tatica:cru.off_tatica + 628]) == cru_antes, "outro time intacto")
    mud, _, _ = s2.conferir_escalacoes(dados)
    confere(not mud, "rodar de novo não muda mais nada")

    # posição criada no admin (sem sigla do PES): papel entre quem pode jogar nela, pelo ponto do campo
    k_cf = next(k for k in range(11) if conj_cru[k] == 12)
    dados["escalacoes"][0] = escalacao("Flamengo", conj_cru, novos_tit, novo_banco, posicao_pes=(k_cf, [1, 12]))
    mud, _, _ = s2.conferir_escalacoes(dados)
    confere(not mud, "posição sem sigla do PES vira o papel mais perto entre os permitidos (CA, não GOL)")

    # jogador do site que não está no elenco do jogo: o time fica como está, com aviso
    fora = next(p for p in s2.jogadores if p not in set(fla.ids) | set(cru.ids))
    dados["escalacoes"][0] = escalacao("Flamengo", conj_cru, [fora] + novos_tit[1:], novo_banco)
    mud, avisos, _ = s2.conferir_escalacoes(dados)
    confere(not mud and any("não está no elenco" in a for a in avisos), "titular fora do elenco do jogo: só avisa")

    # funções especiais, instruções e substituições automáticas (mapa dos testes no jogo de 01/12/2026)
    esc_fla = escalacao("Flamengo", conj_cru, novos_tit, novo_banco)
    ref = lambda p: {"playerId": p, "pesId": p}  # noqa: E731
    esc_fla["funcoes"] = {"capitao": ref(novos_tit[1]), "faltaCurta1": ref(novos_tit[7]), "faltaCurta2": None,
                          "faltaLonga": ref(novos_tit[8]), "penaltis": ref(novos_tit[10]),
                          "escanteioEsquerdo": ref(novos_tit[9]), "escanteioDireito": None,
                          "ataque1": ref(novos_tit[2]), "ataque2": None, "ataque3": None}
    esc_fla["instrucoes"] = {"estiloOfensivo": 1, "provocador": 2, "areaDeAtaque": 1, "posicionamento": 2,
                             "alcanceDeApoio": 3, "estiloDefensivo": 2, "areaDeContencao": 1, "pressao": 2,
                             "linhaDefensiva": 9, "densidade": 2, "ataque1": 4, "jogadorAtaque1": ref(novos_tit[5]),
                             "ataque2": 9, "jogadorAtaque2": None, "defesa1": 5, "jogadorDefesa1": ref(novos_tit[10]),
                             "defesa2": 6, "jogadorDefesa2": None}
    esc_fla["substituicoesAutomaticas"] = 4
    dados["escalacoes"][0] = esc_fla
    s2.pedir_escalacoes(dados)
    info = s2.gravar()
    confere([m["time"] for m in info["escalacoes"]] == ["Flamengo"] and info["escalacoes"][0]["troca_funcoes"]
            and info["escalacoes"][0]["troca_instrucoes"], "grava funções e instruções")
    s3 = Sessao(cfg)
    s3.carregar()
    e3 = abrir_elencos(s3.data, s3.offs_elencos)[fla.tid]
    t3 = s3.data[e3.off_tatica:e3.off_tatica + 628]
    vaga = {p: k for k, p in enumerate(e3.ids)}
    A = esc.AUTOMATICO
    confere(e3.refs == [vaga[novos_tit[8]], vaga[novos_tit[7]], A, vaga[novos_tit[9]], A, vaga[novos_tit[10]],
                        vaga[novos_tit[2]], A, A, vaga[novos_tit[1]]],
            "funções especiais nas vagas certas; \"Melhor na função\" = automático")
    confere(list(t3[103:110]) == [0, 1, 1, 1, 0, 1, 0] and (t3[144], t3[146], t3[147]) == (3, 9, 2),
            "instruções ofensivas e defensivas")
    confere(list(t3[112:144:4]) == [8, vaga[novos_tit[5]], 2, 0, 15, vaga[novos_tit[10]], 13, 0],
            "instruções avançadas com o jogador de cada uma")
    confere(t3[534] == 3, "substituições automáticas (Muito Cedo)")
    mud, _, _ = s3.conferir_escalacoes(dados)
    confere(not mud, "rodar de novo não muda mais nada")


if __name__ == "__main__":
    teste_formula()
    teste_ajuste()
    teste_equilibrio_e_historico()
    s = teste_leitura()
    teste_gravacao(s)
    print("\nTUDO OK" if not falhas else f"\n{falhas} FALHA(S)")
    sys.exit(1 if falhas else 0)
