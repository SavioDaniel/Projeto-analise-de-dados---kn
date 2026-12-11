"""Prioridade pela QUANTIDADE de caixas (coluna P da planilha, 'Quantidade').

Mostra, em ordem, quais cargas e quais clientes têm mais caixas, e dentro de cada carga qual cliente
(Atacadão, Pague Menos, Higa, qualquer um) tem a maior quantidade. Funciona na Análise Geral e nos Críticos."""
import html
import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import redes, tempo, tema, ui
from .formato import num

REDE_DESTAQUE = "#FF6B1A"


@st.cache_data(show_spinner=False, max_entries=6)
def calcular(notas: pd.DataFrame, pz: pd.DataFrame | None) -> tuple:
    """(avaliação das cargas, entregas) das notas recebidas (já filtradas, se for o caso)."""
    return redes.avaliar_cargas(notas, pz), redes.paradas(notas)


def ranking_cargas(av: pd.DataFrame, so_risco: bool = False) -> pd.DataFrame:
    """Cargas da que tem mais caixas para a que tem menos, com o cliente prioritário de cada uma."""
    d = av[av["nivel"] >= 1] if so_risco else av
    d = d.sort_values(["volume", "nivel"], ascending=False).reset_index(drop=True)
    total = float(d["volume"].sum()) or 1.0
    return pd.DataFrame({
        "Posição": range(1, len(d) + 1), "Load": d["Load"].astype(str), "Nível": d["icone"] + " " + d["nivel_nome"],
        "Caixas": d["volume"].astype(float), "% do total": (100 * d["volume"] / total).round(1), "Entregas": d["entregas"],
        "Cliente com mais caixas": d["prio_cliente"], "Caixas do cliente": d["prio_qtd"].astype(float),
        "% da carga": d["prio_pct"], "Recebe NF até": d["prio_limite"].map(tempo.hhmm)})


_SUFIXOS = re.compile(r"\b(LTDA|S/?A|EPP|ME|EIRELI)\b\.?", re.I)


def _chave_cliente(nome) -> str:
    """'WMS SUPERMERCADOS DO BRASIL LTDA.' e 'WMS Supermercados do Brasil Ltda' são o mesmo cliente."""
    t = _SUFIXOS.sub(" ", str(nome).upper())
    return re.sub(r"[^A-Z0-9]+", " ", t).strip()


def ranking_clientes(p: pd.DataFrame, loads=None) -> pd.DataFrame:
    """Clientes do que recebe mais caixas para o que recebe menos."""
    d = p if loads is None else p[p["Load"].isin(loads)]
    colunas = ["Posição", "Cliente", "Cluster", "Caixas", "% do total", "Entregas", "Cargas", "Recebe NF até"]
    if d.empty:
        return pd.DataFrame(columns=colunas)
    d = d.assign(_k=d["cliente"].map(_chave_cliente))
    g = d.groupby("_k", as_index=False).agg(cliente=("cliente", "first"), Cluster=("cluster", "first"), Caixas=("volume", "sum"),
                                            Entregas=("parada", "count"), Cargas=("Load", "nunique"), limite=("limite", "min"))
    g = g.sort_values("Caixas", ascending=False).reset_index(drop=True)
    g.insert(0, "Posição", range(1, len(g) + 1))
    g["% do total"] = (100 * g["Caixas"] / (float(g["Caixas"].sum()) or 1.0)).round(1)
    g["Recebe NF até"] = g["limite"].map(tempo.hhmm)
    return g.rename(columns={"cliente": "Cliente"}).drop(columns="limite")[colunas]


def _grafico(rc: pd.DataFrame, destaque: set, escuro: bool, topn: int = 10) -> go.Figure:
    d = rc.head(topn).iloc[::-1]
    cores = [REDE_DESTAQUE if c in destaque else tema.PETROLEO for c in d["Cliente"]]
    texto = "#EEF6F9" if escuro else "#1B2A33"
    fig = go.Figure(go.Bar(x=d["Caixas"], y=[str(c).title()[:34] for c in d["Cliente"]], orientation="h", marker_color=cores,
                           text=[num(v) for v in d["Caixas"]], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}<br>%{x:,.0f} caixas<extra></extra>"))
    fig.update_layout(height=max(260, 34 * len(d) + 70), margin=dict(l=10, r=50, t=10, b=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color=texto), xaxis=dict(visible=False), yaxis=dict(automargin=True),
                      bargap=0.28)
    return fig


def painel(notas: pd.DataFrame, pz: pd.DataFrame | None, chave: str, escuro: bool = True, so_risco: bool = False,
           plotly_cfg: dict | None = None) -> None:
    """Quadro completo: números principais, ranking de cargas e ranking de clientes."""
    av, p = calcular(notas, pz)
    if av.empty:
        st.info("Sem cargas para mostrar.")
        return
    if so_risco:
        escolha = st.radio("Quais cargas", ["Só as críticas (🟡🟠🔴)", "Todas as cargas"], horizontal=True, key=f"{chave}_quais")
        so_risco = escolha.startswith("Só")
    rc_ = ranking_cargas(av, so_risco)
    if rc_.empty:
        st.success("Nenhuma carga crítica com esses filtros.")
        return
    loads = av[av["nivel"] >= 1]["Load"] if so_risco else av["Load"]
    rcl = ranking_clientes(p, loads)
    topc, topl = rcl.iloc[0], rc_.iloc[0]
    def _sub(txt):
        return f'<small style="display:block;font-size:.48em;font-weight:600;opacity:.85;line-height:1.2">{html.escape(txt)}</small>'
    ui.cartoes([("📦 Caixas (total)", num(rc_["Caixas"].sum()), tema.PETROLEO),
                ("🥇 Carga com mais caixas", f'{_sub("Load " + str(topl["Load"]))}{num(topl["Caixas"])} cx', REDE_DESTAQUE),
                ("🥇 Cliente com mais caixas", f'{_sub(str(topc["Cliente"]).title()[:30])}{num(topc["Caixas"])} cx', "#D94F9B"),
                ("🚚 Cargas", len(rc_), tema.VERDE)])
    destaque = {r.cliente for r in p.itertuples() if isinstance(r.rede, str) and r.rede}

    st.markdown("#### 🏁 Ordem de prioridade das cargas (mais caixas primeiro)")
    st.caption("Quantidade = coluna P da planilha (caixas). “Cliente com mais caixas” é quem mais pesa dentro da carga, seja qual for a rede.")
    ver = len(rc_)
    if len(rc_) > 5:
        ver = st.slider("Quantas cargas mostrar", 5, min(60, len(rc_)), min(15, len(rc_)), key=f"{chave}_n") if len(rc_) > 5 else len(rc_)
    st.dataframe(rc_.head(ver), hide_index=True, column_config={
        "Caixas": st.column_config.ProgressColumn("Caixas da carga", format="%d", min_value=0, max_value=float(rc_["Caixas"].max()) or 1.0),
        "% do total": st.column_config.NumberColumn("% do total", format="%.1f%%"),
        "Caixas do cliente": st.column_config.NumberColumn("Caixas do cliente", format="%d"),
        "% da carga": st.column_config.NumberColumn("% da carga", format="%d%%")}, **ui.largura(st.dataframe))

    st.markdown("#### 🏢 Clientes com mais caixas")
    c1, c2 = st.columns([3, 2])
    with c1:
        ui.plotly(_grafico(rcl, destaque, escuro), f"{chave}_graf", plotly_cfg)
        st.caption("🟧 Atacadão/Carrefour · 🟦 demais clientes")
    with c2:
        st.dataframe(rcl.head(15), hide_index=True, column_config={
            "Caixas": st.column_config.NumberColumn("Caixas", format="%d"),
            "% do total": st.column_config.NumberColumn("% do total", format="%.1f%%")}, **ui.largura(st.dataframe))
