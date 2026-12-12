"""Perguntas rápidas da janela ❓: respostas calculadas na hora com os números que o painel tem agora (sem IA, nada sai do painel)."""
import pandas as pd

from . import pag_entrega, prioridade, redes, risco, status_base, tempo
from .formato import num

PROBLEMA_HORARIO = {"nao_cabe": "não dá tempo de chegar antes do limite de recebimento", "apertado": "horário apertado"}


class Contexto:
    """Tudo que as perguntas precisam, calculado uma vez quando a janela abre."""

    def __init__(self, todas: pd.DataFrame, pz: pd.DataFrame):
        self.todas = todas
        self.pz = pz if pz is not None else pd.DataFrame()
        self.pend = status_base.pendentes(todas)
        self.base = status_base.carregar()
        self.ret = self.base[self.base["categoria"] == "retorno"].copy()
        self.ret["caixas"] = pd.to_numeric(self.ret["caixas"], errors="coerce").fillna(0.0)
        d = self.base["data"].dropna()
        self.periodo = f"{d.min():%d/%m} a {d.max():%d/%m}" if len(d) else "sem data"

    @property
    def tem_base(self) -> bool:
        return not self.base.empty


def _sem_base():
    return "Ainda não há base de status guardada. Abra as configurações (seta **»**) e arraste a base em **📥 Base de acompanhamento**.", None


def _sem_retorno(ctx):
    return f"Não há nenhum **retorno total** na base carregada ({ctx.periodo}). 🎉", None


def _top(df: pd.DataFrame, col: str, n: int = 5) -> pd.DataFrame:
    g = df.groupby(col, dropna=False).agg(Caixas=("caixas", "sum"), Notas=("NF", "count")).reset_index()
    return g.sort_values("Caixas", ascending=False).head(n)


def maior_retorno_load(ctx):
    if not ctx.tem_base:
        return _sem_base()
    r = ctx.ret[ctx.ret["load"].fillna("") != ""]
    if r.empty:
        return _sem_retorno(ctx)
    g = _top(r, "load").rename(columns={"load": "Load"})
    t = r.groupby("load")["cluster"].agg(lambda s: s.value_counts().index[0]).to_dict()
    g["Rede/cluster"] = g["Load"].map(t)
    p = g.iloc[0]
    return (f"A **Load {p['Load']}** teve o maior retorno: **{num(p['Caixas'], 0)} caixas** em {int(p['Notas'])} nota(s) "
            f"(base de {ctx.periodo}).", g)


def maior_retorno_rede(ctx):
    if not ctx.tem_base:
        return _sem_base()
    if ctx.ret.empty:
        return _sem_retorno(ctx)
    r = ctx.ret.assign(rede=[redes.rede_do_cluster(c) or c for c in ctx.ret["cluster"].fillna("Sem cluster")])
    g = _top(r, "rede").rename(columns={"rede": "Rede/cluster"})
    p = g.iloc[0]
    return f"**{p['Rede/cluster']}** é a rede que mais devolveu: **{num(p['Caixas'], 0)} caixas** ({int(p['Notas'])} notas).", g


def motivo_principal(ctx):
    if not ctx.tem_base:
        return _sem_base()
    if ctx.ret.empty:
        return _sem_retorno(ctx)
    r = ctx.ret.assign(motivo=ctx.ret["ocorrencia"].fillna("SEM MOTIVO INFORMADO"))
    g = _top(r, "motivo").rename(columns={"motivo": "Motivo"})
    g["Motivo"] = g["Motivo"].str.title()
    p = g.iloc[0]
    return f"O principal motivo de retorno é **{p['Motivo']}**: {num(p['Caixas'], 0)} caixas em {int(p['Notas'])} notas.", g


def cliente_que_mais_devolve(ctx):
    if not ctx.tem_base:
        return _sem_base()
    g = risco.padroes(ctx.base)
    if g.empty:
        return f"Ainda há pouco histórico: preciso de clientes com pelo menos {risco.MIN_NOTAS_MOTIVO} notas na base.", None
    t = g.head(5)[["cliente", "notas", "taxa", "cx_ret", "motivo"]].rename(columns={
        "cliente": "Cliente", "notas": "Notas", "taxa": "% com problema", "cx_ret": "Caixas retornadas", "motivo": "Motivo mais comum"})
    t["% com problema"] = t["% com problema"].round(0)
    p = g.iloc[0]
    return f"**{str(p['cliente']).title()}** é o cliente com mais problema: **{p['taxa']:.0f}%** das {int(p['notas'])} notas.", t


def maior_risco(ctx):
    """Cargas com maior risco de não entregar tudo: risco previsto pelo histórico + horário de recebimento."""
    if ctx.pend.empty:
        return "Não há cargas pendentes agora.", None
    p = redes.paradas(ctx.pend)
    hist = risco.carregar()
    prev = risco.prever(p, hist).set_index("Load") if not hist.vazio else pd.DataFrame()
    pz = ctx.pz
    hor = {}
    if len(pz):
        for load, g in pz.groupby("Load"):
            nc, ap = int((g["situacao"] == "nao_cabe").sum()), int((g["situacao"] == "apertado").sum())
            hor[load] = (nc, ap)
    linhas = []
    for load, g in p.groupby("Load", sort=False):
        nc, ap = hor.get(load, (0, 0))
        pct = float(prev.at[load, "prev_pct"]) if len(prev) and load in prev.index else 0.0
        motivos = []
        if nc:
            motivos.append(f"{nc} parada(s) {PROBLEMA_HORARIO['nao_cabe']}")
        if ap:
            motivos.append(f"{ap} com {PROBLEMA_HORARIO['apertado']}")
        if len(prev) and load in prev.index and prev.at[load, "prev_nivel"] >= 1:
            motivos.append(prev.at[load, "prev_txt"])
        linhas.append(dict(Load=str(load), score=pct + 30 * nc + 12 * ap, **{"Risco pelo histórico (%)": round(pct), "Caixas": float(g["volume"].sum()),
                           "Por quê": "; ".join(motivos) or "sem sinal de problema"}))
    t = pd.DataFrame(linhas).sort_values(["score", "Caixas"], ascending=False).head(5).drop(columns="score")
    top = t.iloc[0]
    aviso = "" if not hist.vazio else " (sem base de histórico: só considerei o horário de recebimento)"
    return f"A carga com maior risco de não entregar tudo é a **Load {top['Load']}**: {top['Por quê']}{aviso}.", t


def mais_caixas_pendentes(ctx):
    if ctx.pend.empty:
        return "Não há cargas pendentes agora.", None
    g = ctx.pend.groupby("Load").agg(Caixas=("Volume", "sum"), Notas=("NF", "nunique"), Cidades=("Local", lambda s: ", ".join(sorted(set(s.astype(str)))[:3]))).reset_index()
    g = g.sort_values("Caixas", ascending=False).head(5)
    g["Load"] = g["Load"].astype(str)
    return f"A **Load {g.iloc[0]['Load']}** tem mais caixas pendentes: **{num(g.iloc[0]['Caixas'], 0)}** em {int(g.iloc[0]['Notas'])} notas.", g


def situacao_entrega(ctx):
    r = pag_entrega.resumo(ctx.todas)
    if not r["tem_base"]:
        if ctx.tem_base:
            return "A base de status está carregada, mas **nenhuma NF dela aparece nesta planilha** (outro dia ou outro arquivo?).", None
        return "Sem base de status, não sei o que já foi entregue. Arraste a base nas configurações (seta **»**).", None
    t = pd.DataFrame([{"Situação": k, "Notas": v["notas"], "Caixas": v["cx"]} for k, v in
                      (("✅ Entregue", r["Entregue"]), ("⏳ Pendente", r["Pendente"]), ("↩ Retornou", r["Retornou"]))])
    tot = t["Caixas"].sum() or 1
    return (f"Já foram entregues **{num(r['Entregue']['cx'], 0)} caixas** ({100 * r['Entregue']['cx'] / tot:.0f}%). "
            f"Faltam **{num(r['Pendente']['cx'], 0)}** pendentes e **{num(r['Retornou']['cx'], 0)}** retornaram.", t)


def nao_cabe_no_horario(ctx):
    pz = ctx.pz
    if pz is None or pz.empty:
        return "Não há paradas pendentes com horário para avaliar.", None
    d = pz[pz["situacao"] == "nao_cabe"]
    if d.empty:
        return "Nenhuma parada está fora do limite de recebimento agora. 🟢", None
    t = d.sort_values("folga")[["Load", "cliente", "cidade", "eta", "limite", "folga"]].head(8).copy()
    t["Load"] = t["Load"].astype(str)
    t["cliente"] = t["cliente"].astype(str).str.title().str[:32]
    t["cidade"] = t["cidade"].astype(str).str.title()
    t["eta"], t["limite"] = t["eta"].map(tempo.hhmm), t["limite"].map(tempo.hhmm)
    t["folga"] = t["folga"].round(0)
    t.columns = ["Load", "Cliente", "Cidade", "Chega", "Recebe NF até", "Folga (min)"]
    return f"**{len(d)} parada(s)** não chegam a tempo. A mais crítica é da **Load {t.iloc[0]['Load']}** ({t.iloc[0]['Cliente']}).", t


def cidade_mais_pendente(ctx):
    if ctx.pend.empty:
        return "Não há cargas pendentes agora.", None
    g = ctx.pend.groupby("Local").agg(Caixas=("Volume", "sum"), Notas=("NF", "nunique")).reset_index().sort_values("Caixas", ascending=False).head(5)
    g["Local"] = g["Local"].astype(str).str.title()
    return f"**{g.iloc[0]['Local']}** é a cidade com mais caixas pendentes: **{num(g.iloc[0]['Caixas'], 0)}**.", g.rename(columns={"Local": "Cidade"})


def cliente_mais_caixas(ctx):
    if ctx.pend.empty:
        return "Não há cargas pendentes agora.", None
    rc = prioridade.ranking_clientes(redes.paradas(ctx.pend))
    if rc.empty:
        return "Sem dados.", None
    t = rc.head(5)[["Cliente", "Caixas", "% do total", "Entregas", "Recebe NF até"]].copy()
    t["Cliente"] = t["Cliente"].astype(str).str.title()
    return f"**{t.iloc[0]['Cliente']}** é quem mais recebe caixas: **{num(t.iloc[0]['Caixas'], 0)}** ({t.iloc[0]['% do total']}% do total pendente).", t


def cargas_vermelhas(ctx):
    if ctx.pend.empty:
        return "Não há cargas pendentes agora.", None
    av = redes.avaliar_cargas(ctx.pend, ctx.pz)
    v = av[av["nivel"] == 3]
    if v.empty:
        return "Nenhuma carga em nível vermelho agora. 🟢", None
    t = v.sort_values("volume", ascending=False)[["Load", "volume", "entregas", "motivo"]].head(8).rename(
        columns={"volume": "Caixas", "entregas": "Entregas", "motivo": "Por quê"})
    t["Load"] = t["Load"].astype(str)
    return f"**{len(v)} carga(s)** em nível vermelho. A maior em caixas é a **Load {t.iloc[0]['Load']}** ({num(t.iloc[0]['Caixas'], 0)} cx).", t


def taxa_retorno(ctx):
    if not ctx.tem_base:
        return _sem_base()
    b = ctx.base[ctx.base["categoria"].isin(risco.FINAIS)]
    cx = pd.to_numeric(b["caixas"], errors="coerce").fillna(0.0)
    tot, ret = float(cx.sum()), float(cx[b["categoria"] == "retorno"].sum())
    pct = f"{100 * ret / tot:.1f}".replace(".", ",") if tot else "0"
    return (f"Na base de {ctx.periodo}, **{num(ret, 0)} de {num(tot, 0)} caixas** retornaram: **{pct}%**. "
            f"São {int((b['categoria'] == 'retorno').sum())} notas de {len(b)}.", None)


# (rótulo curto do botão, pergunta completa, palavras extras para a busca, função)
PERGUNTAS = [
    ("Load com mais retorno", "Qual load teve maior retorno de caixas?", "carga veiculo devolveu retornou caixas maior", maior_retorno_load),
    ("Carga com maior risco", "Qual carga tem maior risco de não entregar tudo?", "risco atrasar falhar entregar tudo problema previsto", maior_risco),
    ("Rede que mais devolve", "Qual rede teve mais caixas retornadas?", "rede cluster atacadao carrefour devolveu retorno", maior_retorno_rede),
    ("Motivo nº 1 de retorno", "Qual o principal motivo de retorno?", "motivo ocorrencia causa porque retorno", motivo_principal),
    ("Cliente que mais devolve", "Qual cliente mais dá problema?", "cliente recebedor devolve problema", cliente_que_mais_devolve),
    ("Falta entregar quanto?", "Quantas caixas já foram entregues e quantas faltam?", "entregue entregues faltam pendente quanto resumo situacao", situacao_entrega),
    ("Maior carga pendente", "Qual carga tem mais caixas pendentes?", "maior carga pendente volume caixas load", mais_caixas_pendentes),
    ("Quem não chega a tempo", "Quais paradas não chegam a tempo no recebimento?", "horario limite atraso nao cabe recebimento chega tempo", nao_cabe_no_horario),
    ("Cidade com mais pendência", "Qual cidade tem mais caixas pendentes?", "cidade local municipio pendente", cidade_mais_pendente),
    ("Quem recebe mais caixas", "Qual cliente recebe mais caixas hoje?", "cliente recebedor maior quantidade higa atacadao pague menos", cliente_mais_caixas),
    ("Cargas vermelhas", "Quais cargas estão em nível vermelho?", "vermelho critico critica gravidade", cargas_vermelhas),
    ("Taxa de retorno", "Qual a taxa de retorno geral?", "taxa percentual porcentagem geral retorno indice", taxa_retorno),
]
_PARADAS = {"de", "da", "do", "das", "dos", "a", "o", "as", "os", "um", "uma", "que", "como", "para", "por", "e", "em", "no", "na", "eu", "meu", "minha",
            "qual", "quais", "quem", "onde", "tem", "teve", "esta", "estao", "foi", "sao", "ser", "mais", "hoje", "agora"}


def _norm(t):
    from .ajuda import _norm as n
    return n(t)


def achar(consulta: str, limite: int = 2) -> list:
    """Índices das perguntas rápidas mais parecidas com o texto digitado (pelo menos 2 pontos)."""
    palavras = [w for w in _norm(consulta).split() if w not in _PARADAS and len(w) > 2]
    pts = []
    for i, (rot, perg, extra, _) in enumerate(PERGUNTAS):
        nq, ne = _norm(rot + " " + perg), _norm(extra)
        s = sum(3 * (w in nq) + 2 * (w in ne) for w in palavras)
        if s >= 3:
            pts.append((s, i))
    pts.sort(reverse=True)
    return [i for _, i in pts[:limite]]
