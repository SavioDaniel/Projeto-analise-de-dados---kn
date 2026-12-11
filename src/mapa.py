"""Mapa interativo (Plotly + MapLibre): cidades com entregas e a rota De → Para."""
import json
import math

import plotly.graph_objects as go

from . import config


def _contorno_sp():
    if not config.ARQ_GEOJSON_SP.exists():
        return [], []
    gj = json.loads(config.ARQ_GEOJSON_SP.read_text(encoding="utf-8"))
    lat, lon = [], []
    for f in gj.get("features", [gj]):
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for anel in poly:
                lon += [p[0] for p in anel] + [None]
                lat += [p[1] for p in anel] + [None]
    return lat, lon


def montar_mapa(pontos, rotas=None, de=None, para=None, escuro=True, fonte=12, altura=620) -> go.Figure:
    """pontos = geo.pontos_por_cidade; rotas = geo.melhor_rota; de/para = (nome, lat, lon)."""
    texto_cor = "#E6EDF3" if escuro else "#12263A"
    fig = go.Figure()
    lat, lon = _contorno_sp()
    if lat:
        fig.add_trace(go.Scattermap(lat=lat, lon=lon, mode="lines", hoverinfo="skip", showlegend=False,
                                    line=dict(color="#5C6B7A" if escuro else "#9AA7B4", width=1.5)))
    if len(pontos):   # bolhas: tamanho = nº de notas, cor = % com retorno/reentrega
        mx = max(1, pontos["notas"].max())
        fig.add_trace(go.Scattermap(
            lat=pontos["lat"], lon=pontos["lon"], mode="markers+text", text=pontos["nome"],
            textposition="top right", textfont=dict(size=fonte, color=texto_cor), showlegend=False,
            marker=dict(size=10 + 28 * (pontos["notas"] / mx) ** 0.5, opacity=0.85, color=pontos["pct"],
                        colorscale=[[0, config.COR_PETROLEO], [0.5, config.COR_REENTREGA], [1, config.COR_RETORNO]],
                        cmin=0, cmax=max(1, pontos["pct"].max()),
                        colorbar=dict(thickness=10, len=0.4, x=0.01, y=0.2, xanchor="left",
                                      ticksuffix="%", tickformat=".0f", tickfont=dict(color=texto_cor))),
            customdata=pontos[["notas", "problemas", "valor", "pct"]],
            hovertemplate="<b>%{text}</b><br>%{customdata[0]} notas<br>%{customdata[1]} com ocorrência (%{customdata[3]:.0f}%)"
                          "<br>R$ %{customdata[2]:,.2f}<extra></extra>"))
    centro, zoom = dict(lat=-22.6, lon=-48.5), 6.2
    if rotas and de and para:
        for r in rotas[1:]:   # alternativas, discretas
            fig.add_trace(go.Scattermap(lat=[p[1] for p in r["linha"]], lon=[p[0] for p in r["linha"]],
                                        mode="lines", line=dict(color="#7B8794", width=3),
                                        hovertemplate=f'Alternativa · {r["tempo"]}<extra></extra>', showlegend=False))
        b = rotas[0]
        xs, ys = [p[0] for p in b["linha"]], [p[1] for p in b["linha"]]
        for cor, larg in (("#0E1620" if escuro else "#FFFFFF", 9), (config.COR_ROTA, 5)):   # contorno + linha
            fig.add_trace(go.Scattermap(lat=ys, lon=xs, mode="lines", line=dict(color=cor, width=larg),
                                        hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scattermap(
            lat=[de[1], para[1]], lon=[de[2], para[2]], mode="markers+text",
            text=[f"De · {de[0]}", f"Para · {para[0]} · {b['tempo']}"], textposition="bottom right",
            textfont=dict(size=fonte + 1, color=texto_cor), marker=dict(size=15, color=config.COR_PARADA),
            hoverinfo="skip", showlegend=False))
        vao = max(max(xs) - min(xs), (max(ys) - min(ys)) * 1.2, 0.05)
        centro = dict(lat=(max(ys) + min(ys)) / 2, lon=(max(xs) + min(xs)) / 2)
        zoom = min(10, max(5.2, math.log2(360 / vao) - 0.9))
    fig.update_layout(
        map=dict(style="carto-darkmatter" if escuro else "carto-positron", center=centro, zoom=zoom,
                 bounds=dict(west=-54.5, east=-42.5, south=-26.5, north=-18.5)),
        margin=dict(l=0, r=0, t=0, b=0), height=altura, separators=",.", paper_bgcolor="rgba(0,0,0,0)",
        uirevision=f"{de and de[0]}|{para and para[0]}")
    return fig


CORES_REDE = config.CORES_REDE
POSICOES = ["top right", "bottom right", "top left", "bottom left"]   # nomes alternam de lado para não se encavalar


def montar_mapa_veiculo(origem, tabela, linha, escuro=True, fonte=12, altura=620) -> go.Figure:
    """Rota de um veículo: saída, paradas numeradas na ordem de entrega e o tempo até cada uma.
    origem = (nome, lat, lon); tabela = rotas.montar()['tabela']; linha = lista de (lon, lat)."""
    texto_cor = "#E6EDF3" if escuro else "#12263A"
    fig = go.Figure()
    lat, lon = _contorno_sp()
    if lat:
        fig.add_trace(go.Scattermap(lat=lat, lon=lon, mode="lines", hoverinfo="skip", showlegend=False,
                                    line=dict(color="#5C6B7A" if escuro else "#9AA7B4", width=1.5)))
    xs, ys = [p[0] for p in linha] + [origem[2]], [p[1] for p in linha] + [origem[1]]
    if len(linha) > 1:   # o trajeto inteiro: da saída até a última entrega
        for cor, larg in (("#0E1620" if escuro else "#FFFFFF", 9), (config.COR_ROTA, 5)):
            fig.add_trace(go.Scattermap(lat=[p[1] for p in linha], lon=[p[0] for p in linha], mode="lines",
                                        line=dict(color=cor, width=larg), hoverinfo="skip", showlegend=False))
    # posição de cada marcador: duas entregas no mesmo ponto ganham um pequeno deslocamento para não se esconderem
    vistos, pos = {}, []
    for r in tabela.itertuples():
        k = (round(r.lat, 4), round(r.lon, 4))
        d = vistos.get(k, 0)
        vistos[k] = d + 1
        pos.append((r.lat + 0.004 * d, r.lon + 0.004 * d))
    # trechos entre entregas no mesmo ponto não têm estrada: ligados com uma linha pontilhada, para mostrar a ordem
    anterior = (origem[1], origem[2])
    for r, (la, lo) in zip(tabela.itertuples(), pos):
        if r.trecho_km == 0 and anterior != (la, lo):
            fig.add_trace(go.Scattermap(lat=[anterior[0], la], lon=[anterior[1], lo], mode="lines", hoverinfo="skip",
                                        showlegend=False, line=dict(color=config.COR_ROTA, width=3)))
        anterior = (la, lo)
    grupos = {p: ([], [], [], [], []) for p in POSICOES}
    for n, (r, (la, lo)) in enumerate(zip(tabela.itertuples(), pos)):
        curto = r.cliente if len(r.cliente) <= 24 else r.cliente[:23] + "…"
        aprox = r.precisao == "centro da cidade"
        g = grupos[POSICOES[n % 4]]
        g[0].append(la), g[1].append(lo)
        g[2].append(f"{r.ordem}. {'≈ ' if aprox else ''}{curto} · {r.tempo}")
        g[3].append(CORES_REDE.get(r.rede, config.COR_PARADA))
        g[4].append(f"<b>{r.ordem}. {r.cliente}</b><br>{r.loja}<br>{r.endereco}<br>{r.cidade}<br>Chega em {r.tempo} · sai em {r.saida}"
                    + (f"<br>Rede: {r.rede}" if r.rede else "")
                    + f"<br>Ponto no mapa: {r.precisao}" + (" (aproximado)" if aprox else ""))
        xs.append(lo), ys.append(la)
    for posicao, (las, los, textos, cores, dicas) in grupos.items():
        if las:
            fig.add_trace(go.Scattermap(lat=las, lon=los, mode="markers+text", text=textos, textposition=posicao,
                                        textfont=dict(size=fonte, color=texto_cor), marker=dict(size=16, color=cores),
                                        hovertext=dicas, hoverinfo="text", showlegend=False))
    fig.add_trace(go.Scattermap(lat=[origem[1]], lon=[origem[2]], mode="markers+text", text=[f"Saída · {origem[0]}"],
                                textposition="bottom left", textfont=dict(size=fonte + 1, color=texto_cor),
                                marker=dict(size=14, color=texto_cor), hoverinfo="skip", showlegend=False))
    vao = max(max(xs) - min(xs), (max(ys) - min(ys)) * 1.2, 0.05)
    fig.update_layout(
        map=dict(style="carto-darkmatter" if escuro else "carto-positron",
                 center=dict(lat=(max(ys) + min(ys)) / 2, lon=(max(xs) + min(xs)) / 2),
                 zoom=min(14, max(5.2, math.log2(360 / vao) - 0.9)),
                 bounds=dict(west=-54.5, east=-42.5, south=-26.5, north=-18.5)),
        margin=dict(l=0, r=0, t=0, b=0), height=altura, separators=",.", paper_bgcolor="rgba(0,0,0,0)",
        uirevision=f"veiculo|{origem[0]}|{hash(tuple(pos))}|{hash(tuple(linha[:1] + linha[-1:]))}")
    return fig
