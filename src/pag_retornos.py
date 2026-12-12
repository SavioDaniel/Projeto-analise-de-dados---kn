"""Página 'Retornos': caixas que voltaram — por rede, motivo, load e cidade (usa a base de status guardada)."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from . import config, redes, risco, status_base, tema, ui
from .formato import num

VERMELHO = "#E5534B"


def preparar(base: pd.DataFrame, reentrega: bool = False) -> pd.DataFrame:
    """Base de status -> tabela de retornos com a rede, o motivo limpo e as caixas (0 quando não informado)."""
    b = base.copy()
    b["caixas"] = pd.to_numeric(b["caixas"], errors="coerce").fillna(0.0)
    b["rede"] = b["cluster"].fillna("Sem cluster").astype(str)
    b["rede"] = [redes.rede_do_cluster(c) or c for c in b["rede"]]
    b["motivo"] = b["ocorrencia"].fillna("SEM MOTIVO INFORMADO").astype(str).str.strip().str.upper().replace({"": "SEM MOTIVO INFORMADO"})
    b["cidade"] = b["cidade"].fillna("-").astype(str).str.title()
    b["retornou"] = b["categoria"].eq("retorno") | (b["categoria"].eq("reentrega") if reentrega else False)
    return b


def por_grupo(r: pd.DataFrame, col: str) -> pd.DataFrame:
    """Para cada grupo: caixas retornadas, caixas totais, taxa de retorno e notas."""
    g = r.groupby(col).apply(lambda d: pd.Series(dict(
        cx_ret=d.loc[d["retornou"], "caixas"].sum(), cx_total=d["caixas"].sum(), notas_ret=int(d["retornou"].sum()),
        notas=len(d), loads=d.loc[d["retornou"], "load"].nunique())), include_groups=False).reset_index()
    g["taxa"] = (100 * g["cx_ret"] / g["cx_total"]).where(g["cx_total"] > 0, 0.0)
    return g.sort_values("cx_ret", ascending=False)


def _estilo(fig, escuro, altura=380):
    fig.update_layout(template="plotly_dark" if escuro else "plotly_white", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", height=altura, margin=dict(l=0, r=10, t=36, b=0), separators=",.",
                      font=dict(size=12), legend=dict(orientation="h", y=-0.2))
    return fig


def pagina(escuro: bool, plotly_cfg: dict) -> None:
    st.subheader("Retornos · caixas que voltaram")
    base = status_base.carregar()
    if base.empty:
        st.info("Ainda não há base de status guardada. Abra as configurações (seta **»** no canto esquerdo) e, em **📥 Base de acompanhamento**, arraste a base e clique em "
                "**Atualizar status das entregas**. A análise de retornos usa as abas dessa base (Status, Ocorrência, Cluster, Local, Volumes Cxs).")
        return
    f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.4, 1])
    reent = f4.checkbox("Contar reentrega", False, key="rt_reent", help="Reentrega = a mercadoria voltou e será entregue de novo.")
    r = preparar(base, reent)
    datas = r["data"].dropna()
    if len(datas):
        d0, d1 = datas.min().date(), datas.max().date()
        sel = f1.date_input("Período (data da base)", (d0, d1), min_value=d0, max_value=d1, key="rt_per")
        if isinstance(sel, tuple) and len(sel) == 2:
            r = r[r["data"].isna() | ((r["data"].dt.date >= sel[0]) & (r["data"].dt.date <= sel[1]))]
    rede_sel = f2.multiselect("Rede / cluster", sorted(r["rede"].unique()), key="rt_rede", placeholder="Todas")
    cid_sel = f3.multiselect("Cidade", sorted(r["cidade"].unique()), key="rt_cid", placeholder="Todas")
    if rede_sel:
        r = r[r["rede"].isin(rede_sel)]
    if cid_sel:
        r = r[r["cidade"].isin(cid_sel)]
    ret = r[r["retornou"]]
    if ret.empty:
        st.success("Nenhum retorno nesses filtros. 🎉")
        return
    cx_ret, cx_tot = float(ret["caixas"].sum()), float(r["caixas"].sum())
    pr = por_grupo(r, "rede")
    pm = por_grupo(r, "motivo")
    parc = int((r["categoria"] == "parcial").sum())
    st.markdown(tema.cartoes_html([
        ("📦 Caixas retornadas", num(cx_ret, 0), VERMELHO), ("🧾 Notas com retorno", num(len(ret), 0), config.COR_ROTA),
        ("% das caixas da base", f"{100 * cx_ret / cx_tot:.1f}%".replace(".", ",") if cx_tot else "-", config.COR_PETROLEO),
        ("🚚 Loads afetadas", num(ret["load"].nunique(), 0), "#4C78C9"),
        ("🏬 Rede que mais devolveu", f'<span style="font-size:1.05rem">{pr.iloc[0]["rede"]}</span>', "#D94F9B"),
        ("❓ Motivo nº 1", f'<span style="font-size:.95rem">{pm.iloc[0]["motivo"].title()}</span>', "#7A6FD6")]), unsafe_allow_html=True)
    if parc:
        st.caption(f"ℹ️ Há {parc} nota(s) com **entrega parcial**: a base não informa quantas caixas voltaram nelas, então não entram na soma de caixas.")

    t1, t2, t3, t4, t5 = st.tabs(["🏬 Por rede", "❓ Por motivo", "🚚 Por load", "🏙️ Por cidade e tempo", "📈 Padrões"])
    with t1:
        d = pr[pr["cx_ret"] > 0].head(15)
        fig = px.bar(d, x="cx_ret", y="rede", orientation="h", text=d["cx_ret"].map(lambda v: num(v, 0)), color="taxa",
                     color_continuous_scale=["#14A3B8", "#F2A33A", VERMELHO], labels={"cx_ret": "Caixas retornadas", "rede": "", "taxa": "% das caixas da rede"},
                     title="Redes que mais devolveram (cor = % das caixas da própria rede)")
        fig.update_yaxes(autorange="reversed")
        ui.plotly(_estilo(fig, escuro, 80 + 30 * len(d)), "gr_rede", plotly_cfg)
        tm = ret.groupby(["rede", "motivo"], as_index=False)["caixas"].sum()
        fig = px.treemap(tm[tm["caixas"] > 0], path=["rede", "motivo"], values="caixas", color_discrete_sequence=config.PALETA,
                         title="Caminho do retorno: rede → motivo (tamanho = caixas)")
        ui.plotly(_estilo(fig, escuro, 430), "gr_tree", plotly_cfg)
        st.dataframe(pr[["rede", "cx_ret", "cx_total", "taxa", "notas_ret", "loads"]], hide_index=True, column_config={
            "rede": "Rede / cluster", "cx_ret": st.column_config.NumberColumn("Caixas retornadas", format="%d"),
            "cx_total": st.column_config.NumberColumn("Caixas da rede", format="%d"),
            "taxa": st.column_config.ProgressColumn("% retornado", format="%.1f%%", min_value=0, max_value=100),
            "notas_ret": "Notas c/ retorno", "loads": "Loads"}, **ui.largura(st.dataframe))
    with t2:
        d = pm[pm["cx_ret"] > 0].copy()
        d["acum"] = 100 * d["cx_ret"].cumsum() / d["cx_ret"].sum()
        fig = go.Figure(go.Bar(x=d["motivo"].str.title(), y=d["cx_ret"], name="Caixas", marker_color=config.COR_ROTA))
        fig.add_trace(go.Scatter(x=d["motivo"].str.title(), y=d["acum"], name="% acumulado", yaxis="y2", mode="lines+markers",
                                 line=dict(color=config.COR_PETROLEO)))
        fig.update_layout(title="Motivos de retorno (Pareto)", yaxis2=dict(overlaying="y", side="right", range=[0, 105], ticksuffix="%"),
                          xaxis=dict(tickangle=-35))
        ui.plotly(_estilo(fig, escuro, 430), "gr_motivo", plotly_cfg)
        mapa_ = ret.pivot_table(index="rede", columns="motivo", values="caixas", aggfunc="sum", fill_value=0)
        mapa_ = mapa_.loc[mapa_.sum(axis=1).sort_values(ascending=False).head(12).index]
        fig = px.imshow(mapa_.values, x=[c.title() for c in mapa_.columns], y=list(mapa_.index), aspect="auto",
                        color_continuous_scale=["rgba(20,163,184,.08)", "#F2A33A", VERMELHO], labels=dict(color="Caixas"),
                        title="Mapa de calor: onde cada motivo pesa mais (rede × motivo, em caixas)")
        fig.update_xaxes(tickangle=-35)
        ui.plotly(_estilo(fig, escuro, 120 + 30 * len(mapa_)), "gr_calor", plotly_cfg)
    with t3:
        loads = ret[ret["load"].fillna("") != ""].groupby("load", as_index=False).agg(
            notas=("NF", "count"), cx_ret=("caixas", "sum"), cidades=("cidade", lambda s: ", ".join(sorted(set(s))[:3])),
            motivo=("motivo", lambda s: s.value_counts().index[0].title()))
        tot = r[r["load"].fillna("") != ""].groupby("load")["caixas"].sum()
        loads["cx_total"] = loads["load"].map(tot)
        loads["taxa"] = (100 * loads["cx_ret"] / loads["cx_total"]).where(loads["cx_total"] > 0, 0.0)
        loads = loads.sort_values("cx_ret", ascending=False)
        st.markdown(f"**Total geral: {num(cx_ret, 0)} caixas** em {len(loads)} load(s)  ·  média de {num(cx_ret / max(1, len(loads)), 0)} cx por load afetada")
        st.dataframe(loads[["load", "cx_ret", "cx_total", "taxa", "notas", "motivo", "cidades"]], hide_index=True, column_config={
            "load": "Load", "cx_ret": st.column_config.NumberColumn("Caixas retornadas", format="%d"),
            "cx_total": st.column_config.NumberColumn("Caixas da load", format="%d"),
            "taxa": st.column_config.ProgressColumn("% da load que voltou", format="%.0f%%", min_value=0, max_value=100),
            "notas": "Notas", "motivo": "Motivo mais comum", "cidades": "Cidades"}, **ui.largura(st.dataframe))
        top = loads.head(10).assign(load=lambda x: "Load " + x["load"].astype(str))
        fig = px.bar(top, x="cx_ret", y="load", orientation="h", color_discrete_sequence=[VERMELHO], title="10 loads com mais caixas retornadas")
        fig.update_yaxes(autorange="reversed")
        ui.plotly(_estilo(fig, escuro, 80 + 30 * len(top)), "gr_load", plotly_cfg)
    with t4:
        pc = por_grupo(r, "cidade")
        d = pc[pc["cx_ret"] > 0].head(12)
        fig = px.bar(d, x="cidade", y="cx_ret", color="taxa", color_continuous_scale=["#14A3B8", "#F2A33A", VERMELHO],
                     labels={"cx_ret": "Caixas retornadas", "cidade": "", "taxa": "% da cidade"}, title="Cidades que mais devolveram")
        ui.plotly(_estilo(fig, escuro, 380), "gr_cidade", plotly_cfg)
        dia = r.dropna(subset=["data"]).groupby(r["data"].dt.date).apply(lambda x: pd.Series(dict(
            cx_ret=x.loc[x["retornou"], "caixas"].sum(), cx=x["caixas"].sum())), include_groups=False).reset_index()
        if len(dia) > 1:
            dia["taxa"] = (100 * dia["cx_ret"] / dia["cx"]).where(dia["cx"] > 0, 0)
            fig = go.Figure(go.Bar(x=dia["data"].astype(str), y=dia["cx_ret"], name="Caixas retornadas", marker_color=VERMELHO))
            fig.add_trace(go.Scatter(x=dia["data"].astype(str), y=dia["taxa"], name="% retornado", yaxis="y2", mode="lines+markers",
                                     line=dict(color=config.COR_PETROLEO)))
            fig.update_layout(title="Retornos por dia", yaxis2=dict(overlaying="y", side="right", ticksuffix="%", rangemode="tozero"))
            ui.plotly(_estilo(fig, escuro, 340), "gr_dia", plotly_cfg)
        st.download_button("⬇️ Baixar retornos (Excel)", _excel(ret), file_name="retornos.xlsx", on_click="ignore",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with t5:
        _padroes(base, escuro, plotly_cfg)


def _padroes(base: pd.DataFrame, escuro: bool, plotly_cfg: dict) -> None:
    """O que alimenta a previsão de risco: quem mais dá problema, por quê e em que dia da semana."""
    st.caption("Retorno, reentrega e entrega parcial (meio peso) contam como problema. Só entram clientes com pelo menos "
               f"{risco.MIN_NOTAS_MOTIVO} notas no histórico.")
    g = risco.padroes(base)
    if g.empty:
        st.info("Histórico ainda pequeno para mostrar padrões.")
        return
    d = g.head(15)
    fig = px.bar(d, x="taxa", y=d["cliente"].astype(str).str.title().str[:34], orientation="h", color="taxa", text=d["taxa"].map(lambda v: f"{v:.0f}%"),
                 color_continuous_scale=["#14A3B8", "#F2A33A", VERMELHO], labels={"taxa": "% das notas com problema", "y": ""},
                 title="Clientes que mais dão problema")
    fig.update_yaxes(autorange="reversed")
    fig.update_coloraxes(showscale=False)
    ui.plotly(_estilo(fig, escuro, 80 + 30 * len(d)), "gr_padroes", plotly_cfg)
    st.dataframe(g[["cliente", "cluster", "cidade", "notas", "taxa", "cx_ret", "motivo"]], hide_index=True, column_config={
        "cliente": "Cliente", "cluster": "Cluster", "cidade": "Cidade", "notas": "Notas no histórico",
        "taxa": st.column_config.ProgressColumn("% com problema", format="%.0f%%", min_value=0, max_value=100),
        "cx_ret": st.column_config.NumberColumn("Caixas retornadas", format="%d"), "motivo": "Motivo mais comum"}, **ui.largura(st.dataframe))
    b = base[base["categoria"].isin(risco.FINAIS) & base["data"].notna()].copy()
    if len(b) > 30:
        b["problema"] = b["categoria"].map(risco.PESO_PROBLEMA).fillna(0.0)
        nomes = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
        dia = b.groupby(b["data"].dt.dayofweek)["problema"].agg(["mean", "count"]).reindex(range(7)).dropna()
        fig = px.bar(x=[nomes[i] for i in dia.index], y=100 * dia["mean"], labels={"x": "", "y": "% das notas com problema"},
                     title="Problemas por dia da semana (data da base)", color_discrete_sequence=[config.COR_ROTA])
        ui.plotly(_estilo(fig, escuro, 300), "gr_semana", plotly_cfg)


def _excel(ret: pd.DataFrame) -> bytes:
    import io
    buf = io.BytesIO()
    v = ret[["NF", "load", "rede", "recebedor", "cidade", "motivo", "caixas", "valor", "status", "data"]].rename(columns={
        "load": "Load", "rede": "Rede/cluster", "recebedor": "Recebedor", "cidade": "Cidade", "motivo": "Motivo", "caixas": "Caixas",
        "valor": "Valor", "status": "Status", "data": "Data"})
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        v.to_excel(w, index=False, sheet_name="Retornos")
    return buf.getvalue()
