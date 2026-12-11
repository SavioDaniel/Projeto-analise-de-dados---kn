"""Montagem dos gráficos: o usuário escolhe formato, agrupamento, medida, cores e filtros."""
import pandas as pd

from . import config

DIMENSOES = {"Cidade": "Local", "Itinerário": "Itinerario", "Veículo": "Veiculo", "Status": "Status",
             "Ocorrência": "Ocorrencia", "Load": "Load", "Cliente": "Cliente",
             "Agendamento": "Agendamento", "Bairro": "Bairro",
             "Cluster": "Cluster", "Nível da carga": "NivelCarga", "Entregas na carga": "FaixaEntregas",
             "Tipo de veículo": "TipoVeiculo", "Limite de recebimento": "Limite", "Com ocorrência": "ComOcorrencia",
             "Atraso": "Atraso", "Faixa de valor": "FaixaValor"}
MEDIDAS = {"Notas": ("NF", "count"), "Valor (R$)": ("Valor", "sum"), "Peso (kg)": ("Peso", "sum"),
           "Pallets": ("Pallets", "sum"), "Itens": ("Itens", "sum"), "Quantidade (caixas)": ("Volume", "sum"),
           "Loads": ("Load", "nunique")}
FORMATOS = {"Notas": ",.0f", "Valor (R$)": ",.2f", "Peso (kg)": ",.1f", "Pallets": ",.2f", "Itens": ",.0f", "Quantidade (caixas)": ",.0f", "Loads": ",.0f"}
TIPOS = ["Barras", "Colunas", "Barras empilhadas", "Barras 100%", "Pizza", "Rosca", "Pareto", "Treemap", "Sunburst",
         "Mapa de calor", "Histograma", "Dispersão"]
ESPECIAIS = ("Histograma", "Dispersão")   # desenhados a partir das notas, não do total por grupo
ORDENS = ["Maior primeiro", "Menor primeiro", "A → Z"]
PALETAS = {
    "Padrão": config.PALETA,
    "Vivo": ["#FF6B1A", "#14A3B8", "#F2A33A", "#7A6FD6", "#4FB286", "#E5534B", "#4C78C9", "#C0558A"],
    "Pastel": ["#F6B38A", "#8FD3DE", "#A9BDE8", "#F4D58D", "#D9A6C2", "#A8D8B9", "#C5BDF0", "#F2A7A1"],
    "Frio": ["#0F7C8C", "#14A3B8", "#4C78C9", "#7A6FD6", "#4FB286", "#8FB8DE", "#2E5E8C", "#9CCFD8"],
}
CORES_STATUS = {"Reentrega": config.COR_REENTREGA, "Retorno total": config.COR_RETORNO,
                "Retorno parcial": config.COR_RETORNO_PARCIAL, "Sem retorno/reentrega": config.COR_CIDADE}
SEM = {"Status": "Sem retorno/reentrega", "Ocorrência": "Sem ocorrência"}


def _br(v, fmt) -> str:
    return format(v, fmt).replace(",", "X").replace(".", ",").replace("X", ".")


def rotulo(serie: pd.Series, dim: str) -> pd.Series:
    """Texto de cada nota para a dimensão; vazio vira 'Sem registro'."""
    return serie.astype(object).where(serie.notna(), SEM.get(dim, "Sem registro")).astype(str)


def preparar(notas, dim, medida, cor=None, topn=10, outros=True, ordem="Maior primeiro", vazios=True):
    """Soma/conta a medida por grupo (e por cor). Devolve (tabela, ordem dos grupos).
    O total por grupo (sem repetir loads) fica em tabela.attrs["tot"]."""
    col, (src, como) = DIMENSOES[dim], MEDIDAS[medida]
    agg = "nunique" if como == "nunique" else "sum"
    t = pd.DataFrame({"grupo": rotulo(notas[col], dim), "valor": 1 if como == "count" else notas[src]})
    if cor and cor != "Nenhum" and cor != dim:
        t["cor"] = rotulo(notas[DIMENSOES[cor]], cor)
    if not vazios:   # tira as notas sem informação (ex.: sem ocorrência)
        t = t[~t["grupo"].isin(set(SEM.values()) | {"Sem registro"})]
    tot = t.groupby("grupo")["valor"].agg(agg).sort_values(ascending=False)
    manter = list(tot.index[:topn])
    if outros and len(tot) > topn:
        t["grupo"] = t["grupo"].where(t["grupo"].isin(manter), "Outros")
    else:
        t = t[t["grupo"].isin(manter)]
    g = t.groupby(["grupo"] + (["cor"] if "cor" in t else []), as_index=False)["valor"].agg(agg)
    tg = t.groupby("grupo")["valor"].agg(agg)
    g.attrs["tot"] = tg
    if ordem == "A → Z":
        grupos = sorted(tg.index)
    else:
        grupos = list(tg.sort_values(ascending=(ordem == "Menor primeiro")).index)
    return g, grupos


def _curtos(nomes, n=30):
    """Nomes longos viram 'Nome compri…' para não encavalar; se isso juntar dois nomes, mantém inteiro."""
    nomes = list(dict.fromkeys(nomes))
    cur = [s if len(s) <= n else s[: n - 1] + "…" for s in nomes]
    return dict(zip(nomes, cur)) if len(set(cur)) == len(nomes) else {s: s for s in nomes}


def figura(g, grupos, tipo, titulo, paleta="Padrão", rotulos=True, escuro=True, dim="", medida="Notas",
           fonte=12, altura=400):
    import plotly.express as px   # import aqui para os testes rodarem sem plotly
    seq, fmt = PALETAS[paleta], FORMATOS.get(medida, ",.0f")   # separators=",." mostra 53.691,39
    kw = dict(color_discrete_sequence=seq, color_discrete_map=CORES_STATUS)
    tot, tem_cor = g.attrs.get("tot"), "cor" in g.columns
    if tipo in ("Barras empilhadas", "Barras 100%", "Mapa de calor") and not tem_cor:
        tipo = "Barras"
    mg = _curtos(grupos)
    g = g.copy()
    g["grupo_full"], g["grupo"] = g["grupo"], g["grupo"].map(mg)
    if tem_cor:
        g["cor"] = g["cor"].map(_curtos(g["cor"].unique()))
    ordem = [mg[x] for x in grupos]
    fundo = "#0B2433" if escuro else "#FFFFFF"
    layout = dict(legend_title_text="", uniformtext_minsize=10, uniformtext_mode="hide")
    margem = dict(l=0, r=20, t=64, b=10)

    if tipo in ("Pizza", "Rosca"):
        if tot is not None:
            base = tot.rename(index=mg).rename("valor").rename_axis("grupo").reset_index()
        else:
            base = g.groupby("grupo", as_index=False)["valor"].sum()
        fig = px.pie(base, names="grupo", values="valor", color="grupo", hole=0.55 if tipo == "Rosca" else 0,
                     category_orders={"grupo": ordem}, **kw)
        # nomes só na legenda; dentro da fatia vai só a %, e fatias pequenas ficam sem texto
        fig.update_traces(textinfo="percent" if rotulos else "none", textposition="inside",
                          hovertemplate=f"%{{label}}<br>%{{value:{fmt}}} · %{{percent}}<extra></extra>",
                          insidetextorientation="horizontal", sort=False,
                          marker=dict(line=dict(color=fundo, width=2)))
        layout["legend"] = dict(orientation="v", x=1.0, y=0.5, font=dict(size=fonte - 1))
    elif tipo == "Pareto":      # barras do maior para o menor + linha do % acumulado: mostra o que mais pesa
        import plotly.graph_objects as go
        base = (tot.rename(index=mg).rename("valor").rename_axis("grupo").reset_index() if tot is not None
                else g.groupby("grupo", as_index=False)["valor"].sum()).sort_values("valor", ascending=False)
        acum = base["valor"].cumsum() / base["valor"].sum() * 100
        fig = go.Figure()
        fig.add_bar(x=base["grupo"], y=base["valor"], marker_color=seq[0], name=medida, cliponaxis=False,
                    text=[_br(v, fmt) for v in base["valor"]] if rotulos else None, textposition="outside")
        fig.add_scatter(x=base["grupo"], y=acum, yaxis="y2", mode="lines+markers", name="% acumulado",
                        line=dict(color=seq[1]), hovertemplate="%{y:.0f}% acumulado<extra></extra>")
        layout.update(yaxis2=dict(overlaying="y", side="right", range=[0, 105], ticksuffix="%", showgrid=False),
                      showlegend=True, legend=dict(orientation="h", x=0, y=-0.3))
        fig.update_xaxes(tickangle=-30, automargin=True)
        margem["b"] = 30
    elif tipo == "Sunburst":
        fig = px.sunburst(g, path=["grupo"] + (["cor"] if tem_cor else []), values="valor", color_discrete_sequence=seq)
    elif tipo == "Treemap":
        fig = px.treemap(g, path=["grupo"] + (["cor"] if tem_cor else []), values="valor",
                         color="cor" if tem_cor else "grupo", **kw)
        fig.update_traces(textinfo="label+value" if rotulos else "label", root_color="rgba(0,0,0,0)")
    elif tipo == "Mapa de calor":
        pv = g.pivot_table(index="grupo", columns="cor", values="valor", aggfunc="sum").reindex(ordem).fillna(0)
        escala = ["#12303B", "#0F7C8C", "#F2A33A", "#FF6B1A"] if escuro else ["#EAF4F6", "#14A3B8", "#F2A33A", "#FF6B1A"]
        fig = px.imshow(pv, text_auto=fmt if rotulos else False, aspect="auto", color_continuous_scale=escala)
        fig.update_xaxes(tickangle=-30, automargin=True)
        fig.update_yaxes(automargin=True)
    else:
        horiz, empil = tipo in ("Barras", "Barras 100%"), tipo in ("Barras empilhadas", "Barras 100%")
        cor_col = "cor" if tem_cor else ("grupo" if dim == "Status" else None)
        fig = px.bar(g, x="valor" if horiz else "grupo", y="grupo" if horiz else "valor", color=cor_col,
                     orientation="h" if horiz else "v", category_orders={"grupo": ordem},
                     hover_name="grupo_full", text_auto=fmt if rotulos else False,
                     hover_data={"valor": ":" + fmt}, labels={"valor": medida}, **kw)
        layout["barmode"] = "stack" if empil else "group"
        if tipo == "Barras 100%":
            layout["barnorm"] = "percent"
            rotulos = False
        layout["showlegend"] = cor_col is not None
        if cor_col is None:
            fig.update_traces(marker_color=seq[0])
        if rotulos:   # valores fora da barra (ou dentro, se empilhada), sem cortar na borda
            fig.update_traces(textposition="inside" if empil else "outside", cliponaxis=False)
        fig.update_xaxes(automargin=True, tickangle=0 if horiz else -30)
        fig.update_yaxes(automargin=True, autorange="reversed" if horiz else True)
        if cor_col is not None:
            layout["legend"] = dict(orientation="h", x=0, y=-0.25 if not horiz else -0.18, font=dict(size=fonte - 1))
            margem["b"] = 30
        margem["r"] = 40
    fig.update_layout(template="plotly_dark" if escuro else "plotly_white",
                      title=dict(text=titulo, x=0, xanchor="left", y=0.96, yanchor="top", font=dict(size=fonte + 4)),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=margem, separators=",.",
                      height=altura, font=dict(size=fonte), xaxis_title=None, yaxis_title=None, **layout)
    return fig


def figura_notas(notas, tipo, dim, medida, cor, titulo, paleta="Padrão", escuro=True, fonte=12, altura=400, topn=15):
    """Histograma (como o valor/peso das notas se distribui) e dispersão (peso x valor, uma bolha por grupo)."""
    import plotly.express as px
    seq = PALETAS[paleta]
    col = {"Valor (R$)": "Valor", "Peso (kg)": "Peso", "Pallets": "Pallets", "Itens": "Itens",
           "Quantidade (caixas)": "Volume"}.get(medida, "Valor")
    nome = {"Valor": "Valor da nota (R$)", "Peso": "Peso (kg)", "Pallets": "Pallets", "Itens": "Itens",
            "Volume": "Quantidade (caixas)"}[col]
    kw = dict(color_discrete_sequence=seq, color_discrete_map=CORES_STATUS)
    if tipo == "Histograma":
        d = notas.assign(_c=rotulo(notas[DIMENSOES[cor]], cor) if cor and cor != "Nenhum" else "Notas")
        fig = px.histogram(d, x=col, color="_c", nbins=20, labels={col: nome, "_c": ""}, **kw)
        fig.update_layout(barmode="stack", bargap=0.05, showlegend=cor not in (None, "Nenhum"), yaxis_title="Notas")
    else:
        d = notas.assign(_g=rotulo(notas[DIMENSOES[dim]], dim))
        top = d["_g"].value_counts().index[:topn]
        d["_g"] = d["_g"].where(d["_g"].isin(top), "Outros")
        agg = d.groupby("_g").agg(Valor=("Valor", "sum"), Peso=("Peso", "sum"), Notas=("NF", "count")).reset_index()
        fig = px.scatter(agg, x="Peso", y="Valor", size="Notas", color="_g", hover_name="_g", size_max=45,
                         labels={"Peso": "Peso (kg)", "Valor": "Valor (R$)", "_g": dim, "Notas": "Notas"}, **kw)
    fig.update_layout(template="plotly_dark" if escuro else "plotly_white", title=dict(text=titulo, x=0, xanchor="left", y=0.96, yanchor="top", font=dict(size=fonte + 4)),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", separators=",.", height=altura,
                      margin=dict(l=0, r=10, t=64, b=10), font=dict(size=fonte), legend_title_text="",
                      legend=dict(orientation="h", x=0, y=-0.22, font=dict(size=fonte - 1)))
    return fig
