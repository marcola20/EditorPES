# -*- coding: utf-8 -*-
"""Cliente da API do site Fc25_Draft (só biblioteca padrão).

Leitura pública: GET /api/players (paginado, sem PesId) e GET /api/players/{id} (com atributos e PesId).
Escrita (futuro) exige token de admin em dados/site.json: {"url": "...", "token": "..."} — nunca no código.
"""
import json
import os
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL_PADRAO = "https://cbfv-app.onrender.com"
SEM_TOKEN = "Sem token do site: coloque o token em Configurar… (fica gravado em dados/site.json)."


def ler_site_json(pasta_dados):
    """{"url", "token"} de dados/site.json (vazio se não existe)."""
    try:
        with open(os.path.join(pasta_dados, "site.json"), encoding="utf-8") as f:
            return json.load(f) or {}
    except (OSError, ValueError):
        return {}


def gravar_site_json(pasta_dados, token, url=None):
    """Grava dados/site.json com o token (e o endereço, se veio). O arquivo não vai para o git."""
    atual = ler_site_json(pasta_dados)
    atual["url"] = url or atual.get("url") or URL_PADRAO
    atual["token"] = token
    os.makedirs(pasta_dados, exist_ok=True)
    with open(os.path.join(pasta_dados, "site.json"), "w", encoding="utf-8") as f:
        json.dump(atual, f, ensure_ascii=False, indent=1)


class ErroSite(Exception):
    pass


class Site:
    def __init__(self, url=URL_PADRAO, token=None, timeout=90):
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout

    @classmethod
    def de_config(cls, cfg):
        """Usa dados/site.json ({"url", "token"}) quando existe."""
        caminho = os.path.join(os.path.dirname(cfg.ligacoes), "site.json")
        try:
            with open(caminho, encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError):
            c = {}
        return cls(c.get("url") or cfg.site_url, c.get("token"))

    def _pedir(self, metodo, caminho, corpo=None):
        dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
        req = urllib.request.Request(self.url + caminho, data=dados, method=metodo,
                                     headers={"Accept": "application/json", "Content-Type": "application/json"})
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                texto = r.read()
                if texto and "json" not in (r.headers.get("Content-Type") or ""):
                    # rota inexistente cai na página do Blazor (200 + HTML)
                    raise ErroSite(f"{metodo} {caminho}: o site respondeu uma página, não dados — essa parte "
                                   f"ainda não foi publicada no site?")
                return json.loads(texto) if texto else None
        except urllib.error.HTTPError as e:
            if e.code == 404 and metodo == "GET":
                return None
            try:
                msg = json.loads(e.read()).get("message")
            except Exception:  # noqa: BLE001
                msg = None
            raise ErroSite(f"{metodo} {caminho}: HTTP {e.code}" + (f" — {msg}" if msg else "")) from e
        except urllib.error.URLError as e:
            raise ErroSite(f"{metodo} {caminho}: {e.reason}") from e

    def _get(self, caminho):
        return self._pedir("GET", caminho)

    # ------------------------------------------------------------ admin (precisa de token)

    def ligacoes(self):
        """[{playerId, name, positionId, age, overall, teamName, pesId}] — None se o site ainda não tem o endpoint."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._get("/api/admin/pes/ligacoes")

    def aposentados(self):
        """[{playerId, nome, pesId, temporada}] dos aposentados no site. None se o site ainda não tem o endpoint."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._get("/api/admin/pes/aposentados")

    def idade_da_liga(self):
        """{temporadaDasIdades, anosASomar}: quantos anos somar à idade do jogo (2008) para chegar à do site.
        None se o site ainda não tem o endpoint."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._get("/api/admin/pes/idade-da-liga")

    def criar_jogador(self, nome, idade, overall, posicao_site):
        """POST /api/admin/players -> id do jogador novo no site."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        r = self._pedir("POST", "/api/admin/players",
                        {"name": nome, "age": idade, "overall": overall, "positionId": posicao_site})
        if not r or "id" not in r:
            raise ErroSite("O site não devolveu o ID do jogador criado.")
        return int(r["id"])

    def definir_ligacoes(self, itens, atualizar_atributos=False):
        """itens = [{"playerId": .., "pesId": .. ou None}] → {ligados, desligados, iguais, atualizados}.
        atualizar_atributos: quem já está ligado também recebe os atributos da base do PES do site."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        extra = "?atualizarAtributos=true" if atualizar_atributos else ""
        return self._pedir("PUT", "/api/admin/pes/ligacoes" + extra, itens)

    def evolucoes(self):
        """Evoluções feitas no site (venda rápida) que ainda não foram para o save:
        [{id, playerId, pesId, nome, motivo, criadaEmUtc, overallAntes, overallDepois, mudancas[25]}].
        None se o site ainda não tem o endpoint."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._get("/api/admin/pes/evolucoes")

    def sincronizar(self, aplicadas, atributos):
        """Depois de gravar o save: aplicadas = ids das evoluções que foram para o jogo; atributos =
        [{playerId, atributos[25], posicaoPes, peFracoUso, peFracoPrecisao}] como ficaram no jogo.
        -> {aplicadas, atualizados, overalls: [{playerId, nome, antes, depois, formula}]}"""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._pedir("POST", "/api/admin/pes/sincronizar", {"aplicadas": aplicadas, "atributos": atributos})

    def enviar_liga_base(self, times, temporada=None):
        """times = [{"nome", "formacao", "jogadores": [{"playerId", "papel", "titular", "ordem"}]}].
        O site cria os times da base, a liga de base da temporada e o elenco de cada time.
        -> {ligaId, liga, temporada, timesCriados, times, jogadores, avisos}"""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._pedir("PUT", "/api/admin/pes/liga-base", {"times": times, "temporada": temporada})

    def marcar_escalacoes_vistas(self, itens):
        """itens = [{"teamName", "atualizadaEmUtc"}] (como vieram de escalacoes()): o site dá baixa no aviso
        "Mudanças desde a última vez que você viu" dessas versões. -> {marcadas, mudaramDepois, naoAchadas};
        None se o site ainda não tem o endpoint."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._pedir("POST", "/api/admin/pes/escalacoes/vistas", itens)

    def academias_elencos(self):
        """GET /api/admin/pes/academias-elencos -> [{academia, teamName, temEscalacao, jogadores: [{playerId, pesId,
        nome, positionId, idade, overall, complemento}]}] ou None (site sem essa rota)."""
        try:
            return self._get("/api/admin/pes/academias-elencos")
        except ErroSite:
            return None

    def escalacoes(self):
        """Só a escalação ATIVA de cada time: [{teamName, formacao, atualizadaEmUtc, titulares: [{codigo, nome,
        posicao, posicaoPes, podemJogar, x, y, playerId, jogador, pesId}], reservas: [{playerId, nome, pesId}]}].
        None se o site ainda não tem o endpoint."""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._get("/api/admin/pes/escalacoes")

    def enviar_camisas(self, itens):
        """itens = [{"playerId", "numero"}] com as camisas do jogo. O site só preenche quem ainda não tem número
        (nunca troca o que o técnico escolheu). -> {gravados, jaTinham, iguais, conflitos}"""
        if not self.token:
            raise ErroSite(SEM_TOKEN)
        return self._pedir("PUT", "/api/admin/pes/camisas", itens)

    def jogadores(self):
        """Lista resumida de todos os jogadores (paginada de 100 em 100)."""
        todos, pagina = [], 1
        while True:
            r = self._get(f"/api/players?page={pagina}&pageSize=100&sortBy=name")
            todos += r["items"]
            if len(todos) >= r["total"] or not r["items"]:
                return todos
            pagina += 1

    def detalhe(self, player_id):
        return self._get(f"/api/players/{player_id}")

    def detalhes(self, ids, paralelo=4, progresso=None):
        """player_id -> detalhe (com atributos/PesId). Poucas conexões em paralelo para não pesar no Render."""
        out = {}

        def um(pid):
            return pid, self.detalhe(pid)

        with ThreadPoolExecutor(paralelo) as ex:
            for k, (pid, d) in enumerate(ex.map(um, ids), 1):
                out[pid] = d
                if progresso:
                    progresso(k, len(ids))
        return out
