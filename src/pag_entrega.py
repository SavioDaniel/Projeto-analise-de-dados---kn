"""Análise Geral: quadro de entregues x não entregues e mapa interativo do volume entregue."""
import html
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import config, geo, mapa, status_base, tema, ui
from .formato import num

VERDE, VERMELHO, LARANJA, CINZA = "#3DBE8B", "#E5534B", "#FF9F43", "#7B8794"
ENTREGUES = {"entregue", "parcial", "retirado"}


def classificar(notas: pd.DataFrame) -> pd.Series:
    """Cada nota vira 'Entregue', 'Retornou' ou 'Pendente' (inclui reentrega, em trânsito e sem informação)."""
    cat = notas["EntregaCat"] if "EntregaCat" in notas else pd.Series("sem_base", index=notas.index)
    return cat.map(lambda c: "Entregue" if c in ENTREGUES else "Retornou" if c == "retorno" else "Pendente")


def resumo(notas: pd.DataFrame) -> dict:
    g = classificar(notas)
    vol = notas["Volume"] if "Volume" in notas else pd.Series(0.0, index=notas.index)
    out = {}
    for k in ("Entregue", "Retornou", "Pendente"):
        m = g == k
        out[k] = dict(notas=int(m.sum()), cx=float(vol[m].sum()))
    out["tem_base"] = bool((notas["EntregaCat"] != "sem_base").any()) if "EntregaCat" in notas else False
    return out


def _barra(partes: list) -> str:
    """Barra empilhada: [(valor, cor, rótulo)]."""
    total = sum(v for v, _, _ in partes) or 1
    seg = "".join(f'<div title="{html.escape(r)}" style="width:{100 * v / total:.2f}%;background:{c};height:100%"></div>'
                  for v, c, r in partes if v > 0)
    return (f'<div style="display:flex;height:12px;border-radius:8px;overflow:hidden;background:rgba(120,170,190,.18);'
            f'margin:8px 0 10px">{seg}</div>')


def _bloco(titulo: str, icone: str, unidade: str, k: str, r: dict) -> str:
    ent, ret, pen = r["Entregue"][k], r["Retornou"][k], r["Pendente"][k]
    total = ent + ret + pen
    nao = ret + pen
    f = (lambda v: num(v, 0))
    pct = 100 * ent / total if total else 0
    return (
        f'<div style="flex:1;min-width:290px;background:var(--kn-card,rgba(20,45,62,.62));border:1px solid var(--kn-borda,rgba(120,170,190,.22));'
        f'border-radius:16px;padding:16px 18px">'
        f'<div style="display:flex;justify-content:space-between;align-items:baseline"><b style="font-size:1rem">{icone} {titulo}</b>'
        f'<span style="opacity:.75;font-size:.85rem">total {f(total)} {unidade}</span></div>'
        f'<div style="display:flex;gap:26px;margin-top:10px;flex-wrap:wrap">'
        f'<div><div style="font-size:.78rem;opacity:.75">✅ ENTREGUE</div><div style="font-size:2rem;font-weight:800;color:{VERDE};line-height:1.1">{f(ent)}</div>'
        f'<div style="font-size:.8rem;opacity:.8">{pct:.0f}% do total</div></div>'
        f'<div><div style="font-size:.78rem;opacity:.75">⏳ NÃO ENTREGUE</div><div style="font-size:2rem;font-weight:800;color:{LARANJA};line-height:1.1">{f(nao)}</div>'
        f'<div style="font-size:.8rem;opacity:.8">{100 - pct if total else 0:.0f}% do total</div></div></div>'
        f'{_barra([(ent, VERDE, "Entregue"), (pen, LARANJA, "Pendente"), (ret, VERMELHO, "Retornou")])}'
        f'<div style="font-size:.82rem;display:flex;gap:16px;flex-wrap:wrap;opacity:.9">'
        f'<span><span style="color:{VERDE}">●</span> entregue {f(ent)}</span>'
        f'<span><span style="color:{LARANJA}">●</span> pendente {f(pen)}</span>'
        f'<span><span style="color:{VERMELHO}">●</span> retornou {f(ret)}</span></div></div>')


def quadro(notas: pd.DataFrame) -> dict:
    """Quadro de entrega: notas e caixas entregues x não entregues."""
    r = resumo(notas)
    st.markdown("##### 🚚 Situação das entregas")
    if not r["tem_base"]:
        st.info("Ainda não há base de status carregada. Abra as configurações (seta **»** no canto esquerdo) e, em **📥 Base de acompanhamento**, arraste a planilha e clique em "
                "**Atualizar status das entregas** para ver o que já foi entregue e o que falta.")
    st.markdown('<div style="display:flex;gap:14px;flex-wrap:wrap">'
                + _bloco("Notas fiscais", "🧾", "notas", "notas", r) + _bloco("Quantidade (caixas)", "📦", "cx", "cx", r) + "</div>",
                unsafe_allow_html=True)
    return r


# ------------------------------------------------------------------ mapa
AGRUPAR = {"Cidade": "Local", "Recebedor": "Cliente", "Rede / cluster": "Cluster", "Load (veículo)": "Load"}


def pontos(notas: pd.DataFrame, por: str) -> tuple:
    """Uma bolha por (grupo, cidade): caixas totais, entregues e % entregue. Devolve (tabela, cidades sem coordenada)."""
    col = AGRUPAR[por]
    t = notas.assign(_g=notas[col].astype(str), _c=classificar(notas), _v=notas["Volume"] if "Volume" in notas else 0.0)
    t["_ent"] = t["_v"].where(t["_c"] == "Entregue", 0.0)
    t["_ret"] = t["_v"].where(t["_c"] == "Retornou", 0.0)
    g = t.groupby(["_g", "Local"], as_index=False).agg(
        notas=("NF", "nunique"), cx=("_v", "sum"), cx_ent=("_ent", "sum"), cx_ret=("_ret", "sum"),
        n_ent=("_c", lambda s: int((s == "Entregue").sum())), loads=("Load", "nunique"))
    achadas = {c: geo.localizar(c) for c in g["Local"].unique()}
    faltam = sorted(c for c, v in achadas.items() if v is None)
    g = g[g["Local"].map(lambda c: achadas[c] is not None)].copy()
    g["lat"] = g["Local"].map(lambda c: achadas[c][1])
    g["lon"] = g["Local"].map(lambda c: achadas[c][2])
    g["cx_pen"] = g["cx"] - g["cx_ent"] - g["cx_ret"]
    g["pct"] = (100 * g["cx_ent"] / g["cx"]).where(g["cx"] > 0, 0.0)
    # bolhas na mesma cidade ganham um pequeno afastamento em círculo para não ficarem uma em cima da outra
    g = g.sort_values(["Local", "cx"], ascending=[True, False]).reset_index(drop=True)
    pos = g.groupby("Local").cumcount()
    n = g.groupby("Local")["_g"].transform("count")
    ang = 2 * math.pi * pos / n.clip(lower=1)
    raio = (0.045 * (n > 1)).where(pos > 0, 0.0) + 0.0
    g["lat"] = g["lat"] + raio * ang.map(math.sin) * (1 + 0.15 * (pos // 8))
    g["lon"] = g["lon"] + raio * ang.map(math.cos) * (1 + 0.15 * (pos // 8))
    if por == "Cidade":
        g["lat"], g["lon"] = g["lat"].round(4), g["lon"].round(4)
    return g, faltam


def figura(g: pd.DataFrame, por: str, escuro: bool, fonte: int, altura: int, mostrar_nomes: bool) -> go.Figure:
    texto_cor = "#E6EDF3" if escuro else "#12263A"
    fig = go.Figure()
    lat, lon = mapa._contorno_sp()
    if lat:
        fig.add_trace(go.Scattermap(lat=lat, lon=lon, mode="lines", hoverinfo="skip", showlegend=False,
                                    line=dict(color="#5C6B7A" if escuro else "#9AA7B4", width=1.5)))
    if len(g):
        mx = max(1.0, float(g["cx"].max()))
        nome = g["_g"] if por != "Cidade" else g["Local"]
        fig.add_trace(go.Scattermap(
            lat=g["lat"], lon=g["lon"], mode="markers+text" if mostrar_nomes else "markers",
            text=[(x if len(x) <= 22 else x[:21] + "…") for x in nome] if mostrar_nomes else None, textposition="top right",
            textfont=dict(size=fonte, color=texto_cor), showlegend=False,
            marker=dict(size=10 + 34 * (g["cx"] / mx) ** 0.5, opacity=0.88, color=g["pct"], cmin=0, cmax=100,
                        colorscale=[[0, VERMELHO], [0.5, LARANJA], [1, VERDE]],
                        colorbar=dict(title=dict(text="% entregue", font=dict(color=texto_cor, size=11)), thickness=10, len=0.4,
                                      x=0.01, y=0.2, xanchor="left", ticksuffix="%", tickfont=dict(color=texto_cor))),
            customdata=g[["_g", "Local", "cx", "cx_ent", "cx_pen", "cx_ret", "notas", "pct", "loads"]].to_numpy(),
            hovertemplate=("<b>%{customdata[0]}</b> · %{customdata[1]}<br>📦 %{customdata[2]:,.0f} cx no total"
                           "<br>✅ %{customdata[3]:,.0f} cx entregues (%{customdata[7]:.0f}%)<br>⏳ %{customdata[4]:,.0f} cx pendentes"
                           "<br>↩ %{customdata[5]:,.0f} cx retornaram<br>🧾 %{customdata[6]} notas · %{customdata[8]} load(s)<extra></extra>")))
    fig.add_trace(go.Scattermap(lat=[config.CD_LAT], lon=[config.CD_LON], mode="markers+text", text=["CD Guarulhos"],
                                textposition="bottom left", textfont=dict(size=fonte, color=texto_cor),
                                marker=dict(size=14, color=config.COR_ROTA), hoverinfo="skip", showlegend=False))
    fig.update_layout(
        map=dict(style="carto-darkmatter" if escuro else "carto-positron", center=dict(lat=-22.6, lon=-48.5), zoom=6.2,
                 bounds=dict(west=-54.5, east=-42.5, south=-26.5, north=-18.5)),
        margin=dict(l=0, r=0, t=0, b=0), height=altura, separators=",.", paper_bgcolor="rgba(0,0,0,0)",
        uirevision=f"entrega|{por}")
    return fig


def mapa_volume(notas: pd.DataFrame, escuro: bool, tam: dict, cfg_plotly: dict) -> None:
    """Mapa do volume entregue com agrupamento e filtros que se refletem nas bolhas."""
    st.markdown("##### 🗺️ Volume entregue no mapa")
    c1, c2, c3, c4 = st.columns([1.1, 1.3, 1.3, 1.3])
    por = c1.radio("Agrupar por", list(AGRUPAR), key="me_por", horizontal=True, help="Cada bolha é um grupo dentro de uma cidade. "
                   "Tamanho = caixas; cor = % já entregue.")
    sit = c2.multiselect("Situação", ["Entregue", "Pendente", "Retornou"], key="me_sit", placeholder="Todas")
    receb = c3.multiselect("Recebedor", sorted(notas["Cliente"].dropna().astype(str).unique()), key="me_receb", placeholder="Todos")
    rede = c4.multiselect("Rede / cluster", sorted(notas["Cluster"].dropna().astype(str).unique()), key="me_rede", placeholder="Todas")
    c5, c6 = st.columns([1.3, 2])
    loads = c5.multiselect("Load", sorted(notas["Load"].dropna().astype(str).unique()), key="me_load", placeholder="Todas")
    nomes = c6.checkbox("Mostrar o nome em cada bolha", True, key="me_nomes")
    v = notas
    if sit:
        v = v[classificar(v).isin(sit)]
    if receb:
        v = v[v["Cliente"].astype(str).isin(receb)]
    if rede:
        v = v[v["Cluster"].astype(str).isin(rede)]
    if loads:
        v = v[v["Load"].astype(str).isin(loads)]
    if v.empty:
        st.warning("Nenhuma nota com esses filtros.")
        return
    r = resumo(v)
    k = tema.cartoes_html([("Caixas no mapa", num(sum(r[x]["cx"] for x in ("Entregue", "Pendente", "Retornou")), 0), config.COR_PETROLEO),
                           ("✅ Caixas entregues", num(r["Entregue"]["cx"], 0), VERDE),
                           ("⏳ Caixas pendentes", num(r["Pendente"]["cx"], 0), LARANJA),
                           ("↩ Caixas que retornaram", num(r["Retornou"]["cx"], 0), VERMELHO)])
    st.markdown(k, unsafe_allow_html=True)
    g, faltam = pontos(v, por)
    if faltam:
        st.warning("Cidades sem coordenada (adicione em data/cidades_sp.csv): " + ", ".join(faltam))
    ui.plotly(figura(g, por, escuro, tam["fonte"], tam["mapa"], nomes), "mapa_entrega", cfg_plotly)
    st.markdown("<div style='height:44px'></div>", unsafe_allow_html=True)
    with st.expander("Ver os números do mapa em tabela"):
        tab = g.sort_values("cx", ascending=False)[["_g", "Local", "cx", "cx_ent", "cx_pen", "cx_ret", "pct", "notas", "loads"]]
        st.dataframe(tab, hide_index=True, column_config={
            "_g": por, "Local": "Cidade", "cx": st.column_config.NumberColumn("Caixas", format="%d"),
            "cx_ent": st.column_config.NumberColumn("Entregues", format="%d"),
            "cx_pen": st.column_config.NumberColumn("Pendentes", format="%d"),
            "cx_ret": st.column_config.NumberColumn("Retornaram", format="%d"),
            "pct": st.column_config.ProgressColumn("% entregue", format="%.0f%%", min_value=0, max_value=100),
            "notas": "Notas", "loads": "Loads"}, **ui.largura(st.dataframe))
