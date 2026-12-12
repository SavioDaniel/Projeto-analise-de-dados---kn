"""Risco previsto: a partir do histórico da base (notas entregues x retornadas/reentregues), estima o quanto cada carga
de hoje tende a dar problema, ANTES de acontecer. É estatística simples e explicável (nada de caixa-preta):

  taxa do cliente  = parte das notas dele que deu problema (retorno, reentrega ou entrega parcial), puxada para a taxa
                     da rede/cluster quando ele tem pouco histórico (suavização), e a da rede puxada para a taxa geral;
  taxa da cidade   = o mesmo, para a cidade;
  risco da parada  = 65% cliente + 35% cidade;  risco da carga = média das paradas ponderada pelas caixas.
"""
import pandas as pd

from . import config, prioridade, status_base

K_SUAVIZACAO = 10            # "quantas notas de histórico valem para confiar 50% na taxa própria"
PESO_CLIENTE, PESO_CIDADE = 0.65, 0.35
MIN_NOTAS_MOTIVO = 5         # só cita um cliente como "histórico ruim" com pelo menos isso de notas
FINAIS = {"entregue", "parcial", "retirado", "retorno", "reentrega"}      # situações que já terminaram a história da nota
PESO_PROBLEMA = {"retorno": 1.0, "reentrega": 1.0, "parcial": 0.5}
NIVEIS = {0: ("🟢 Baixo", "verde"), 1: ("🟡 Médio", "amarelo"), 2: ("🔴 Alto", "vermelho")}


def _chave(s: pd.Series) -> pd.Series:
    return s.fillna("").map(prioridade._chave_cliente)


class Historico:
    """Taxas de problema por cliente, cluster e cidade, aprendidas da base de status."""

    def __init__(self, base: pd.DataFrame):
        b = base[base["categoria"].isin(FINAIS)].copy() if len(base) else base
        self.vazio = b.empty
        if self.vazio:
            self.geral = 0.0
            self.n_notas = 0
            return
        b["_p"] = b["categoria"].map(PESO_PROBLEMA).fillna(0.0)
        b["_cli"], b["_cid"], b["_clu"] = _chave(b["recebedor"]), _chave(b["cidade"]), _chave(b["cluster"])
        self.b = b
        self.n_notas = len(b)
        self.geral = float(b["_p"].mean())
        self.cluster = self._taxas("_clu", {None: self.geral})
        self.cidade = self._taxas("_cid", {None: self.geral})
        # cliente é suavizado em direção à taxa do próprio cluster
        mapa_cluster = b.groupby("_cli")["_clu"].agg(lambda s: s.value_counts().index[0])
        base_cli = {c: self.cluster.get(k, (self.geral, 0))[0] for c, k in mapa_cluster.items()}
        self.cliente = self._taxas("_cli", base_cli)
        self.motivo_cli = (b[b["_p"] > 0].groupby("_cli")["ocorrencia"].agg(lambda s: s.dropna().value_counts().index[0] if s.notna().any() else None).to_dict())

    def _taxas(self, col: str, a_priori: dict) -> dict:
        g = self.b.groupby(col)["_p"].agg(["sum", "count"])
        out = {}
        for k, (soma, n) in g.iterrows():
            prior = a_priori.get(k, a_priori.get(None, self.geral))
            out[k] = ((soma + K_SUAVIZACAO * prior) / (n + K_SUAVIZACAO), int(n), float(soma))
        return out

    def parada(self, cliente, cluster, cidade) -> dict:
        """Risco (0-1) de uma parada + o que se sabe do histórico dela."""
        if self.vazio:
            return dict(p=0.0, n_cli=0, taxa_cli=None, motivo=None, conhecido=False)
        kc, kk, kd = prioridade._chave_cliente(cliente), prioridade._chave_cliente(cluster), prioridade._chave_cliente(cidade)
        rede = self.cluster.get(kk, (self.geral, 0, 0))[0]
        cli = self.cliente.get(kc)
        # cliente sem histórico próprio herda a taxa do cluster
        t_cli, n_cli, s_cli = cli if cli else (rede, 0, 0.0)
        t_cid = self.cidade.get(kd, (self.geral, 0, 0))[0]
        return dict(p=PESO_CLIENTE * t_cli + PESO_CIDADE * t_cid, n_cli=n_cli, taxa_cli=(s_cli / n_cli if n_cli else None),
                    motivo=self.motivo_cli.get(kc), conhecido=cli is not None)


def prever(p: pd.DataFrame, hist: Historico) -> pd.DataFrame:
    """Uma linha por Load: prev_pct (% esperado das caixas com problema), prev_nivel (0/1/2), prev_cx, prev_txt, prev_cobertura."""
    cols = ["Load", "prev_pct", "prev_nivel", "prev_cx", "prev_txt", "prev_cobertura"]
    if hist.vazio or p.empty:
        return pd.DataFrame(columns=cols)
    linhas = []
    for load, g in p.groupby("Load", sort=False):
        itens = [(r, hist.parada(r.cliente, r.cluster, r.cidade)) for r in g.itertuples()]
        vol = [max(float(getattr(r, "volume", 0) or 0), 0.0) for r, _ in itens]
        tot = sum(vol)
        pesos = vol if tot > 0 else [1.0] * len(itens)
        pct = sum(x["p"] * w for (_, x), w in zip(itens, pesos)) / sum(pesos)
        cx = sum(x["p"] * v for (_, x), v in zip(itens, vol))
        rel = hist.geral if hist.geral > 0 else 0.01
        nivel = 2 if pct >= max(1.6 * rel, 0.2) else 1 if pct >= max(1.15 * rel, 0.1) else 0
        piores = sorted(((x["p"], r, x) for r, x in itens), key=lambda t: -t[0])[:2]
        partes = []
        for pr, r, x in piores:
            if pr < 1.15 * rel:
                continue
            nome = str(r.cliente).title()[:30]
            if x["n_cli"] >= MIN_NOTAS_MOTIVO and x["taxa_cli"] is not None:
                t = f"{nome}: {100 * x['taxa_cli']:.0f}% das {x['n_cli']} notas anteriores deram problema"
                t += f" (motivo mais comum: {str(x['motivo']).title()})" if x["motivo"] else ""
            else:
                t = f"{nome}: pouco histórico, usa a média do cluster/cidade ({100 * pr:.0f}%)"
            partes.append(t)
        conhecidas = sum(1 for _, x in itens if x["conhecido"])
        linhas.append(dict(Load=load, prev_pct=100 * pct, prev_nivel=nivel, prev_cx=cx,
                           prev_txt="; ".join(partes) if partes else "histórico dos clientes e cidades sem sinal de problema",
                           prev_cobertura=100 * conhecidas / len(itens)))
    return pd.DataFrame(linhas, columns=cols)


_CACHE: dict = {}


def carregar() -> Historico:
    """Histórico pronto; só é recalculado quando a base de status guardada muda (evita refazer a conta a cada clique)."""
    try:
        marca = config.ARQ_STATUS.stat().st_mtime_ns
    except OSError:
        marca = None
    if _CACHE.get("marca") != marca or "hist" not in _CACHE:
        _CACHE.update(marca=marca, hist=Historico(status_base.carregar()))
    return _CACHE["hist"]


def padroes(base: pd.DataFrame, minimo: int = MIN_NOTAS_MOTIVO) -> pd.DataFrame:
    """Clientes ordenados pela taxa de problema (usada na aba Padrões da página Retornos)."""
    b = base[base["categoria"].isin(FINAIS)].copy()
    if b.empty:
        return pd.DataFrame()
    b["_p"] = b["categoria"].map(PESO_PROBLEMA).fillna(0.0)
    b["_cx_ret"] = pd.to_numeric(b["caixas"], errors="coerce").fillna(0.0).where(b["categoria"] == "retorno", 0.0)
    b["_k"] = _chave(b["recebedor"])
    g = b.groupby("_k").agg(cliente=("recebedor", "first"), cluster=("cluster", "first"), cidade=("cidade", "first"), notas=("NF", "count"),
                            problemas=("_p", "sum"), cx_ret=("_cx_ret", "sum"),
                            motivo=("ocorrencia", lambda s: s.dropna().value_counts().index[0] if s.notna().any() else "-"))
    g = g[g["notas"] >= minimo].copy()
    g["taxa"] = 100 * g["problemas"] / g["notas"]
    return g.sort_values(["taxa", "notas"], ascending=False).reset_index(drop=True)
