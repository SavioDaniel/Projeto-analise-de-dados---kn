"""Página 'Críticos': o foco do painel. Cargas com risco, volume, preferência entre Atacadão/Carrefour,
horário de recebimento das notas (régua do dia + avisos) e o radar de clusters."""
import html
import os

import pandas as pd
import streamlit as st

from . import alertas, analise, andamento, config, entregas, prioridade, recebimento, redes, referencias, risco, rotas, tema, tempo, ui
from .formato import brl, num

COR = {3: tema.VERMELHO, 2: "#F2A33A", 1: tema.AMARELO, 0: tema.VERDE}
CHIP_NIVEL = {3: "vermelho", 2: "laranja", 1: "amarelo", 0: "verde"}
NIVEIS_TELA = {"🔴 Vermelho": 3, "🟠 Laranja": 2, "🟡 Amarelo": 1, "🟢 OK": 0}
POR_PAGINA = 10


# ----------------------------------------------------------------------------- ações dos botões
def _abrir_rota(load) -> None:
    ss = st.session_state
    ss["pagina"] = "Análise Geral"
    ss["modo_mapa"] = "Rota de um veículo (Load)"
    ss["rv_load"] = load


def _bump(load=None) -> None:
    """Força os campos da tela a se refazerem e mantém aberto o cartão onde você clicou."""
    st.session_state["cr_ver"] = st.session_state.get("cr_ver", 0) + 1
    if load is not None:
        st.session_state[f"cr_aberto_{load}"] = True


def _marcar_varias(chaves: list, concluida: bool, load=None) -> None:
    entregas.marcar(chaves, concluida)
    _bump(load)


def _saiu_agora(fonte, load) -> None:
    m = analise.agora_min()
    andamento.marcar_saida(fonte, load, m)
    st.session_state[f"cr_saida_{load}"] = _hora(m)      # o campo mostra a hora marcada
    _bump(load)


def _hora(m: int):
    return pd.Timestamp(2000, 1, 1, m // 60 % 24, m % 60).time()


def _saida_real(fonte, load, chave, atual) -> None:
    """Você mexeu no campo "Saída do CD": só grava se o horário realmente mudou."""
    v = st.session_state.get(chave)
    m = tempo.ler_hhmm(f"{v:%H:%M}") if v else None
    if m is not None and m != atual:
        andamento.marcar_saida(fonte, load, m)
    _bump(load)


def _cheguei(fonte, load, parada) -> None:
    andamento.marcar(fonte, load, parada, "chegou", analise.agora_min())
    _bump(load)


def _entregue(fonte, load, parada) -> None:
    andamento.marcar(fonte, load, parada, "saiu", analise.agora_min())
    entregas.marcar([entregas.chave(fonte, load, parada)], True)
    _bump(load)


def _desfazer(fonte, load, parada) -> None:
    andamento.marcar(fonte, load, parada, "chegou", None)
    entregas.marcar([entregas.chave(fonte, load, parada)], False)
    _bump(load)


def _voltar_plano(fonte, load) -> None:
    andamento.limpar(fonte, load)
    st.session_state.pop(f"cr_saida_{load}", None)
    _bump(load)


def _aplicar_ordem(fonte, load, ids) -> None:
    rotas.salvar_ordem(f"{os.path.basename(str(fonte))}|{load}", ids)
    _bump(load)


# ----------------------------------------------------------------------------- partes do cartão da carga
def _chip_previsto(r: dict):
    if pd.isna(r.get("prev_pct", float("nan"))):
        return None
    nome, cor = risco.NIVEIS[int(r["prev_nivel"])]
    return tema.chip(f"🔮 Risco previsto: {nome.split(' ', 1)[1]} ({r['prev_pct']:.0f}%)", cor)


def _chips(r: dict) -> str:
    cs = [tema.chip(f"{r['icone']} {r['nivel_nome']}", CHIP_NIVEL[r["nivel"]]),
          tema.chip(f"📦 {num(r['volume'], 0)} cx · {num(r['pallets'], 1)} pallets", "rosa" if r["volume_alto"] else "cinza")]
    if r["volume_alto"]:
        cs.append(tema.chip("quantidade alta", "laranja"))
    if pd.notna(r.get("rank_qtd")):
        cs.append(tema.chip(f"🏅 #{int(r['rank_qtd'])} em caixas entre as críticas", "rosa" if r["rank_qtd"] <= 3 else "cinza"))
    if r.get("prio_texto"):
        cs.append(tema.chip(f"⭐ mais caixas: {str(r['prio_cliente']).title()[:22]} ({num(r['prio_qtd'], 0)} cx)", "laranja"))
    for rede in [x for x in str(r["redes"]).split(", ") if x]:
        cs.append(tema.chip(rede, "azul"))
    if r["prazo"]:
        cs.append(tema.chip("⏱️ horário de recebimento", "vermelho" if r["prazo"].startswith("Não") else "amarelo"))
    cp = _chip_previsto(r)
    if cp:
        cs.append(cp)
    return "".join(cs)


def _situacao(r) -> str:
    if r.problema:
        return "🔁 Retorno/reentrega"
    if r.atraso:
        return "⏰ Atraso"
    return "⚠ Ocorrência" if r.ocorr else "✅ Sem problema"


def _bloco_horarios(notas, fonte, load, c, agora, ao_vivo_hoje) -> None:
    """Régua do dia da carga, botões de chegada/entrega e a sugestão de ordem que cabe."""
    d = recebimento.detalhe_load(notas, fonte, load, c["origem"], c["saida"], andamento.carregar())
    if d is None:
        st.caption("Sem coordenadas para calcular o horário desta carga.")
        return
    prog = d["progresso"]
    linhas = recebimento.projetar(d["origem"], d["paradas"], d["saida"], c["parado"], prog, agora)
    saida_real = prog["saida"]
    st.markdown(tema.regua_html(linhas, agora, saida_real if saida_real is not None else d["saida"], mostrar_agora=ao_vivo_hoje),
                unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1.2, 1, 1])
    chave_t = f"cr_saida_{load}"
    base = saida_real if saida_real is not None else d["saida"]
    if saida_real is None or chave_t not in st.session_state:      # sem saída real marcada, o campo segue o plano
        st.session_state[chave_t] = _hora(base)
    c1.time_input("Saída real do CD" if saida_real is not None else f"Saída do CD (plano {tempo.hhmm(d['saida'])})",
                  key=chave_t, step=300, on_change=_saida_real, args=(fonte, load, chave_t, base))
    c2.button("🚚 Saiu agora", key=f"cr_sa_{load}", on_click=_saiu_agora, args=(fonte, load))
    if saida_real is not None or prog["paradas"]:
        c3.button("↩ Voltar ao plano", key=f"cr_vp_{load}", on_click=_voltar_plano, args=(fonte, load))
    for x in linhas:
        a, b, d_, e = st.columns([5, 1.25, 1.25, 0.8])
        cor = tema.COR_SITUACAO.get(x["situacao"], "#7B8794")
        folga = "" if x["folga"] is None or x["situacao"] == "entregue" else f" ({x['folga']:+.0f} min)"
        a.markdown(f'<div style="border-left:4px solid {cor};padding-left:10px"><b>{x["ordem"]}. {html.escape(str(x["cliente"]))}</b> · {x["cidade"].title()}<br>'
                   f'<small>chega {tempo.hhmm(x["eta"])} · recebe NF até {tempo.hhmm(x["limite"])}{folga} · '
                   f'{recebimento.TEXTO[x["situacao"]]} · <i>{html.escape(x["origem_limite"])}</i></small></div>', unsafe_allow_html=True)
        feito = x["situacao"] in ("entregue",)
        b.button("📍 Cheguei", key=f"cr_ch_{load}_{x['parada']}", on_click=_cheguei, args=(fonte, load, x["parada"]),
                 disabled=feito or x["situacao"] == "descarregando")
        d_.button("✅ Entregue", key=f"cr_en_{load}_{x['parada']}", on_click=_entregue, args=(fonte, load, x["parada"]), disabled=feito)
        e.button("↩", key=f"cr_de_{load}_{x['parada']}", on_click=_desfazer, args=(fonte, load, x["parada"]),
                 disabled=not (feito or x["situacao"] == "descarregando"), help="Desfazer chegada/entrega")
    problema = any(x["situacao"] in ("nao_cabe", "apertado") for x in linhas)
    if problema and len(linhas) > 1:
        ids, melhor = recebimento.melhor_ordem(d["origem"], d["paradas"], d["saida"], c["parado"], prog, agora)
        atual = [x["parada"] for x in linhas]
        if ids != atual and recebimento._custo(melhor) < recebimento._custo(linhas):
            nomes = " → ".join(x["cliente"].title()[:22] for x in melhor)
            ruins = sum(x["situacao"] == "nao_cabe" for x in melhor)
            antes = sum(x["situacao"] == "nao_cabe" for x in linhas)
            st.success(f"💡 Sugestão: **{nomes}**. " + ("Nessa ordem todas as entregas chegam dentro do limite." if not ruins
                       else f"Reduz de {antes} para {ruins} entrega(s) fora do limite."))
            st.button("Aplicar esta ordem (vale também no mapa)", key=f"cr_ap_{load}", on_click=_aplicar_ordem, args=(fonte, load, ids))
        elif ids == atual and any(x["situacao"] == "nao_cabe" for x in linhas):
            st.warning("Em nenhuma ordem todas as entregas cabem no limite. Avise o cliente ou antecipe a saída.")


def _quantidade_por_entrega(stops: pd.DataFrame) -> None:
    """Barras com as caixas de cada cliente da carga (o maior em destaque): dá para bater o olho e ver quem pesa mais."""
    d = stops.sort_values("volume", ascending=False)
    total = float(d["volume"].sum())
    if total <= 0 or len(d) < 1:
        return
    topo = float(d["volume"].max())
    linhas = []
    for i, x in enumerate(d.itertuples()):
        pct = 100 * x.volume / total
        cor = tema.LARANJA if i == 0 and len(d) > 1 else tema.PETROLEO
        lim = f" · NF até {tempo.hhmm(x.limite)}" if pd.notna(x.limite) else ""
        linhas.append(
            f'<div style="margin:3px 0"><div style="display:flex;justify-content:space-between;font-size:.86rem">'
            f'<span>{"⭐ " if i == 0 and len(d) > 1 else ""}<b>{html.escape(str(x.cliente).title()[:38])}</b> · {html.escape(str(x.cidade).title())}{lim}</span>'
            f'<span><b>{num(x.volume, 0)} cx</b> ({pct:.0f}%)</span></div>'
            f'<div style="height:7px;border-radius:5px;background:rgba(120,170,190,.18)"><div style="height:7px;border-radius:5px;'
            f'width:{100 * x.volume / topo:.0f}%;background:{cor}"></div></div></div>')
    st.markdown("**📦 Quantidade de caixas por entrega**" + "".join(linhas), unsafe_allow_html=True)


def _cartao(load, r, stops, marcas, fonte, notas, c, agora, ao_vivo_hoje) -> None:
    chaves = [entregas.chave(fonte, load, p) for p in stops["parada"]]
    feitas = sum(1 for k in chaves if k in marcas)
    n = len(chaves)
    motivo = r["motivo"] if len(r["motivo"]) < 95 else r["motivo"][:94] + "…"
    titulo = f"{r['icone']} Load {load} · {n} entrega(s) {'▰' * feitas}{'▱' * (n - feitas)} {feitas}/{n} · {motivo}"
    with st.expander(titulo + ("  ✅ concluída" if feitas == n else ""), expanded=bool(st.session_state.get(f"cr_aberto_{load}"))):
        st.markdown(_chips(r), unsafe_allow_html=True)
        if r["preferencia"]:    # só existe quando a carga tem Atacadão ou Carrefour
            st.info(f"🏆 **Preferência por quantidade (Atacadão/Carrefour)** · {r['preferencia']}")
        if r.get("prio_texto") and not (r["pref_rede"] and r.get("prio_rede") == r["pref_rede"]):    # qualquer cliente (ex.: Higa)
            st.warning(f"⭐ **Prioridade por quantidade** · {r['prio_texto']}")
        if pd.notna(r.get("prev_pct", float("nan"))):
            (st.warning if r["prev_nivel"] >= 1 else st.success)(
                f"🔮 **Risco previsto pelo histórico: {risco.NIVEIS[int(r['prev_nivel'])][0]}** · cerca de {num(r['prev_cx'], 0)} cx "
                f"({r['prev_pct']:.0f}% da carga) podem dar problema · {r['prev_txt']}")
        _quantidade_por_entrega(stops)
        porque = [x for x in r["motivo"].split("; ") if x and x != "Sem alerta"]
        if porque:
            st.markdown("**Por que está assim:** " + " · ".join(f"_{html.escape(x)}_" for x in porque))
        b1, b2, b3 = st.columns([1.2, 1, 1])
        b1.button("🗺️ Ver rota no mapa", key=f"cr_mapa_{load}", on_click=_abrir_rota, args=(load,), type="primary")
        b2.button("Marcar todas como entregues", key=f"cr_ok_{load}", on_click=_marcar_varias, args=(chaves, True, load))
        b3.button("Desmarcar todas", key=f"cr_nao_{load}", on_click=_marcar_varias, args=(chaves, False, load))
        st.caption(f"Cidades: {r['cidades']} · Clusters: {r['clusters']} · {brl(r['valor'])} · {num(r['peso'], 1)} kg · {r['notas']} notas")
        st.markdown("##### ⏱️ Horário de recebimento das notas")
        _bloco_horarios(notas, fonte, load, c, agora, ao_vivo_hoje)
        with st.expander("Detalhes das entregas (caixas, agendamento, situação na planilha)"):
            tab = pd.DataFrame({
                "cliente": stops["cliente"].values, "cluster": stops["cluster"].values, "cidade": stops["cidade"].values,
                "notas": stops["notas"].values, "volume": stops["volume"].values, "pallets": stops["pallets"].values,
                "agend": stops["agend"].values, "limite": [tempo.hhmm(x) for x in stops["limite"]],
                "situacao": [_situacao(x) for x in stops.itertuples()], "valor": stops["valor"].values if "valor" in stops else 0.0})
            st.dataframe(tab, hide_index=True, column_config={
                "cliente": "Recebedor", "cluster": "Cluster", "cidade": "Cidade", "notas": "Notas",
                "volume": st.column_config.NumberColumn("Caixas", format="%d"),
                "pallets": st.column_config.NumberColumn("Pallets", format="%.2f"), "agend": "Agendamento",
                "limite": "Recebe NF até", "situacao": "Situação na planilha",
                "valor": st.column_config.NumberColumn("Valor (R$)", format="%.2f")}, **ui.largura(st.dataframe))


def _aba_risco(av: pd.DataFrame, hist) -> None:
    """Todas as cargas pendentes ordenadas pelo risco previsto (antes de virarem críticas pelo horário)."""
    st.markdown("Estimativa feita **antes** do problema acontecer: o painel olha quem são os clientes e as cidades de cada carga e "
                "o que já aconteceu com eles na base de status (retorno, reentrega e entrega parcial).")
    if hist.vazio:
        st.info("Ainda não há histórico. Abra as configurações (seta **»**), arraste a **Base Completa** em **📥 Base de acompanhamento** "
                "e clique em atualizar. Quanto mais meses na base, mais confiável fica a previsão.")
        return
    d = av.dropna(subset=["prev_pct"])
    if d.empty:
        st.info("Nenhuma carga pendente para avaliar.")
        return
    cont = d["prev_nivel"].value_counts()
    ui.cartoes([("🔴 Risco alto", int(cont.get(2, 0)), COR[3]), ("🟡 Risco médio", int(cont.get(1, 0)), COR[1]),
                ("🟢 Risco baixo", int(cont.get(0, 0)), COR[0]),
                ("📦 Caixas em risco (estimado)", num(d["prev_cx"].sum(), 0), "#D94F9B"),
                ("📚 Notas no histórico", num(hist.n_notas, 0), "#7B8794"),
                ("🎯 Taxa geral de problema", f"{100 * hist.geral:.1f}%".replace(".", ","), "#4C78C9")])
    cob = d["prev_cobertura"].mean()
    if cob < 60:
        st.warning(f"Só {cob:.0f}% das paradas de hoje têm histórico próprio (o resto usa a média do cluster e da cidade). "
                   "Se o número for muito baixo, confira se os nomes dos recebedores da base e do Controle são os mesmos.")
    else:
        st.caption(f"{cob:.0f}% das paradas de hoje têm histórico próprio do cliente.")
    t = d.sort_values(["prev_pct", "volume"], ascending=False)
    tab = pd.DataFrame({"Load": t["Load"].astype(str), "Risco": [risco.NIVEIS[int(n)][0] for n in t["prev_nivel"]],
                        "% esperado": t["prev_pct"], "Caixas em risco": t["prev_cx"], "Caixas": t["volume"],
                        "Nível pelo horário": [f"{i} {n}" for i, n in zip(t["icone"], t["nivel_nome"])], "Por quê": t["prev_txt"]})
    st.dataframe(tab, hide_index=True, column_config={
        "% esperado": st.column_config.ProgressColumn("% esperado com problema", format="%.0f%%", min_value=0, max_value=100),
        "Caixas em risco": st.column_config.NumberColumn(format="%d"), "Caixas": st.column_config.NumberColumn(format="%d")},
        **ui.largura(st.dataframe))
    st.caption("Como ler: 'esperado' é a parte das caixas da carga que, pelo histórico, tende a voltar ou ser reentregue. "
               "Risco alto = pelo menos 1,6× a média geral. É uma estimativa para priorizar a atenção, não uma certeza.")


def _top3_quantidade(risco_ord: pd.DataFrame) -> None:
    """Tabela com as 3 cargas críticas que têm mais caixas."""
    if risco_ord.empty:
        return
    t = risco_ord.sort_values("volume", ascending=False).head(3)
    medalha = ["🥇", "🥈", "🥉"]
    linhas = []
    for i, r in enumerate(t.itertuples()):
        cli = f"{str(r.prio_cliente).title()[:30]} ({num(r.prio_qtd, 0)} cx · {r.prio_pct}%)" if r.prio_texto else "-"
        linhas.append({"#": medalha[i], "Load": str(r.Load), "Nível": f"{r.icone} {r.nivel_nome}", "Caixas": float(r.volume),
                       "Entregas": int(r.entregas), "Cliente com mais caixas": cli})
    st.markdown("**📦 As 3 maiores cargas críticas (em caixas)**")
    st.dataframe(pd.DataFrame(linhas), hide_index=True, column_config={
        "Caixas": st.column_config.ProgressColumn("Caixas", format="%d", min_value=0, max_value=float(t["volume"].max()))},
        **ui.largura(st.dataframe))


# ----------------------------------------------------------------------------- abas
def _avisos_tab(pz: pd.DataFrame, avisos: list, motivo_off: str, c: dict) -> None:
    ui.cartoes([("🔴 Não dá tempo", int((pz["situacao"] == "nao_cabe").sum()), tema.VERMELHO, "vermelho" if (pz["situacao"] == "nao_cabe").any() else ""),
                ("🟡 Apertado", int((pz["situacao"] == "apertado").sum()), tema.AMARELO),
                ("🟢 Cabe", int((pz["situacao"] == "cabe").sum()), tema.VERDE),
                ("✅ Já entregues", int((pz["situacao"] == "entregue").sum()), tema.PETROLEO),
                ("⚪ Sem limite", int((pz["situacao"] == "sem_limite").sum()), "#7B8794")])
    if motivo_off:
        st.info(motivo_off)
    st.markdown(f"**Como funciona.** Para cada entrega o painel soma saída do CD ({c['saida']}, ou a hora real que você marcar) + deslocamento "
                f"+ {c['parado']} min parado em cada cliente e compara com o horário em que o cliente para de receber as notas. "
                f"Se **não vai dar tempo**, você recebe **dois avisos**: o 1º **{config.ALERTA_1_MIN} min** e o 2º **{config.ALERTA_2_MIN} min** antes desse limite. "
                "Ajuste saída, tempo parado e horário simulado na barra lateral (“⏱️ Recebimento das notas”).")
    if avisos:
        st.warning(f"⏱️ {len(avisos)} aviso(s) valendo agora (faixa no topo da página): "
                   + "; ".join(f"Load {a['load']} · {a['cliente'].title()[:24]}" for a in avisos[:5]) + ("…" if len(avisos) > 5 else ""))
    elif not motivo_off:
        st.success("Nenhum aviso valendo neste horário.")
    risco = pz[pz["situacao"].isin(["nao_cabe", "apertado"])].sort_values("folga")
    if len(risco):
        v = pd.DataFrame({"Load": risco["Load"], "Cliente": risco["cliente"], "Cidade": risco["cidade"].str.title(),
                          "Chega": risco["eta"].map(tempo.hhmm), "Recebe NF até": risco["limite"].map(tempo.hhmm),
                          "Folga (min)": risco["folga"].round(0), "Situação": risco["situacao"].map(recebimento.TEXTO),
                          "1º aviso às": risco["alerta1"].map(tempo.hhmm), "2º aviso às": risco["alerta2"].map(tempo.hhmm),
                          "De onde vem o limite": risco["origem_limite"]})
        st.dataframe(v, hide_index=True, **ui.largura(st.dataframe))
    st.markdown("**Canais de aviso**")
    st.caption("🖥️ No painel: sempre (faixa no topo de todas as páginas e mensagem rápida) · "
               f"🔔 Navegador: botão na barra lateral · 📱 Telegram: {'ligado' if alertas.telegram_ligado() else 'desligado (veja deploy/GUIA_NUVEM.md)'}")


def _limites_reconhecidos(p: pd.DataFrame) -> None:
    v = (p.groupby(["cliente", "cluster"], as_index=False).agg(limite=("limite", "min"), origem=("limite_origem", "first"), entregas=("parada", "count")))
    v["limite"] = v["limite"].map(tempo.hhmm)
    st.dataframe(v.rename(columns={"cliente": "Recebedor", "cluster": "Cluster", "limite": "Recebe NF até", "origem": "De onde vem", "entregas": "Entregas"}),
                 hide_index=True, **ui.largura(st.dataframe))
    st.caption("Se algum cliente aparecer “sem limite informado”, inclua o nome dele em config.MERCADO_POR_NOME / MERCADO_POR_CLUSTER "
               "ou acrescente o mercado na planilha data/referencias/Horario_Recebimento_NF.xlsx.")


def _radar(notas: pd.DataFrame, stats: pd.DataFrame, escuro: bool = True) -> None:
    import plotly.express as px
    st.caption("Como cada cluster se comportou neste arquivo. “Atenção” = pelo menos "
               f"{config.ATENCAO_MIN_NOTAS} notas e {config.ATENCAO_MIN_PCT}% ou mais delas com ocorrência.")
    v = stats.reset_index().assign(situacao=lambda d: d["atencao"].map({True: "⚠ atenção", False: ""}))
    st.dataframe(v[["Cluster", "notas", "entregas", "loads", "pct_ocorr", "pct_atraso", "pct_agenda", "top_ocorrencia", "situacao"]],
                 hide_index=True, column_config={
                     "notas": "Notas", "entregas": "Entregas", "loads": "Cargas", "pct_ocorr": st.column_config.NumberColumn("% com ocorrência", format="%d%%"),
                     "pct_atraso": st.column_config.NumberColumn("% atrasadas", format="%d%%"),
                     "pct_agenda": st.column_config.NumberColumn("% com agendamento", format="%d%%"),
                     "top_ocorrencia": st.column_config.TextColumn("Ocorrência mais comum", width="large"), "situacao": "Situação"},
                 **ui.largura(st.dataframe))
    top = v[v["notas"] >= 3].head(12).melt(id_vars="Cluster", value_vars=["pct_ocorr", "pct_atraso"], var_name="tipo", value_name="pct")
    top["tipo"] = top["tipo"].map({"pct_ocorr": "% com ocorrência", "pct_atraso": "% atrasadas"})
    fig = px.bar(top, x="pct", y="Cluster", color="tipo", orientation="h", barmode="group",
                 color_discrete_sequence=[config.COR_ROTA, config.COR_PETROLEO], labels={"pct": "%", "tipo": ""})
    fig.update_layout(template="plotly_dark" if escuro else "plotly_white", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", height=420, margin=dict(l=0, r=10, t=10, b=0), legend=dict(orientation="h", y=-0.15))
    fig.update_yaxes(autorange="reversed")
    ui.plotly(fig, "cr_radar", {"displaylogo": False})
    sem = sorted(notas[notas["Cluster"] == referencias.SEM_CLUSTER]["Cliente"].dropna().unique())
    if sem:
        with st.expander(f"Recebedores sem cluster ({len(sem)}) — acrescente em data/referencias/CLuster_e_Redes.xlsx"):
            st.write(", ".join(sem))


def _regras(av: pd.DataFrame) -> None:
    st.markdown(f"""
**Como a carga é classificada** (cada Load é um veículo e cada recebedor/CNPJ é uma entrega):

| Regra | Nível |
|---|---|
| 1 entrega em Atacadão (ATACADAO BB) ou Carrefour (CARREFOUR BB) | 🟢 OK |
| 2 entregas, as duas na mesma rede | 🟡 Amarelo |
| 2 entregas: uma na rede e outra em outro cliente | 🟠 Laranja |
| 3 ou mais entregas e uma delas é Atacadão/Carrefour | 🔴 Vermelho |
| Carrefour e Atacadão na mesma carga | 🔴 Vermelho |
| Duas redes BB na mesma carga (ex.: GPA BB + LASA BB) | 🟠 Laranja |
| Três ou mais redes BB na mesma carga | 🔴 Vermelho |
| Carga com 3+ entregas que tem um cluster “de atenção” (≥ {config.ATENCAO_MIN_NOTAS} notas e ≥ {config.ATENCAO_MIN_PCT}% com ocorrência) | 🟡 Amarelo |
| Entrega sem agendamento em cluster que costuma agendar (≥ {config.AGENDA_NORMAL_PCT}% das notas com agendamento) | 🟡 Amarelo |
| 5 ou mais entregas, ou 3 ou mais cidades na mesma carga | 🟡 Amarelo |
| **Novo — quantidade:** carga com muitas caixas (acima de {config.VOLUME_ALTO_PERCENTIL}% das cargas do arquivo e pelo menos {config.VOLUME_ALTO_MIN_UN} caixas) e 2+ entregas | 🟡 Amarelo (🟠 se tiver Atacadão/Carrefour) |
| **Novo — horário de recebimento:** chega com menos de {config.FOLGA_APERTADA_MIN} min de folga | 🟡 Amarelo |
| **Novo — horário de recebimento:** a chegada prevista passa do limite do cliente | 🟠 Laranja (🔴 se perder por {config.PRAZO_VERMELHO_MIN}+ min) |

**Preferência por quantidade (só em carga com Atacadão ou Carrefour):** a rede com mais caixas na carga tem preferência na entrega.
Se a outra rede fecha o recebimento antes, o painel avisa para conferir a ordem.

**Prioridade por quantidade (qualquer cliente):** em toda carga com 2+ entregas o painel destaca o cliente com mais caixas
(coluna **Quantidade** da planilha), mostra a participação dele na carga e avisa se outro cliente fecha o recebimento antes.
""")
    st.markdown("**A regra funciona?** Para cada regra, quanto das notas das cargas que ela pega teve ocorrência ou atraso "
                "(compare com “Todas as cargas” e com as cargas sem alerta):")
    ev = redes.evidencias(av)
    st.dataframe(ev, hide_index=True, column_config={
        "regra": "Regra", "cargas": "Cargas", "notas": "Notas", "pct_ocorr": st.column_config.NumberColumn("% com ocorrência", format="%d%%"),
        "pct_atraso": st.column_config.NumberColumn("% atrasadas", format="%d%%")}, **ui.largura(st.dataframe))
    st.caption("Amostra pequena (um dia de operação): use como guia. Os limites ficam em src/config.py e os clusters na planilha "
               "data/referencias/CLuster_e_Redes.xlsx; ao mudar a planilha, tudo se recalcula.")


# ----------------------------------------------------------------------------- página
def pagina(notas: pd.DataFrame, fonte: str, escuro: bool = True, pz: pd.DataFrame | None = None,
           todas: pd.DataFrame | None = None) -> None:
    """`notas` = só as notas ainda pendentes (o que a base de status já resolveu sai dos críticos); `todas` = todas as notas."""
    ss = st.session_state
    c = analise.cfg()
    pz = pz if pz is not None else analise.prazos(notas, fonte, c)
    av, p, stats = redes.avaliar_cargas(notas, pz), redes.paradas(notas), redes.estatisticas_clusters(notas)
    hist = risco.carregar()
    av = av.merge(risco.prever(p, hist), on="Load", how="left")
    agora = analise.agora_min(c)
    avisos, motivo_off = analise.avisos_agora(notas, pz, c)
    ao_vivo_hoje = not motivo_off
    marcas, ver = entregas.carregar(), ss.setdefault("cr_ver", 0)
    st.subheader("Críticos")
    t1, tr, tq, t2, t3, t4 = st.tabs(["🚨 Cargas críticas", "🔮 Risco previsto", "📦 Prioridade por quantidade", "⏱️ Horário de recebimento", "📡 Radar de clusters", "📘 Regras e evidências"])
    risco_ord = av[av["nivel"] >= 1].sort_values(["volume", "nivel"], ascending=False)
    av = av.assign(rank_qtd=av["Load"].map({l: i + 1 for i, l in enumerate(risco_ord["Load"])}))
    with t1:
        em_risco = av[av["nivel"] >= 1]
        cont = av["nivel"].value_counts()
        chaves_risco = [entregas.chave(fonte, r.Load, x) for r in em_risco.itertuples() for x in p[p["Load"] == r.Load]["parada"]]
        feitas = sum(1 for k in chaves_risco if k in marcas)
        ui.cartoes([("🔴 Vermelho (crítico)", int(cont.get(3, 0)), COR[3], "vermelho" if cont.get(3, 0) else ""),
                    ("🟠 Laranja (alerta)", int(cont.get(2, 0)), COR[2]), ("🟡 Amarelo (atenção)", int(cont.get(1, 0)), COR[1]),
                    ("📦 Quantidade alta", int(av["volume_alto"].sum()), "#D94F9B"),
                    ("⏱️ Fora do limite", int((pz["situacao"] == "nao_cabe").sum()) if len(pz) else 0, tema.VERMELHO),
                    ("✅ Concluídas (cargas em risco)", f"{feitas} de {len(chaves_risco)}", COR[0])])
        if chaves_risco:
            st.progress(feitas / len(chaves_risco))
        resolvidas = 0 if todas is None else int(todas["Resolvida"].sum()) if "Resolvida" in todas else 0
        if resolvidas:
            ui_cargas = len(set(todas["Load"]) - set(notas["Load"]))
            st.success(f"✅ A base de status já tirou {resolvidas} nota(s) dos críticos"
                       + (f" e encerrou {ui_cargas} carga(s) por completo." if ui_cargas else "."))
        _top3_quantidade(risco_ord)
        busca = st.text_input("🔎 Buscar carga pelo número da Load", key="cr_busca", placeholder="ex.: 101049057 (aceita só parte do número)")
        achadas = []
        if busca.strip():
            q = "".join(ch for ch in busca if ch.isalnum())
            achadas = [l for l in av["Load"] if q and q in str(l)]
            if not achadas:
                if todas is not None and q and any(q in str(l) for l in todas["Load"].unique()):
                    st.info("Essa carga existe, mas já está **resolvida** pela base de status (todas as notas entregues ou retornadas).")
                else:
                    st.warning(f"Nenhuma carga com “{busca}” no arquivo.")
        f1, f2, f3, f4 = st.columns([2, 1.3, 1.2, 1.3])
        niveis = f1.multiselect("Mostrar níveis", list(NIVEIS_TELA), default=["🔴 Vermelho", "🟠 Laranja", "🟡 Amarelo"], key="cr_niveis")
        cluster = f2.selectbox("Cluster", ["Todos"] + sorted(set(p["cluster"])), key="cr_cluster")
        estado_ = f3.radio("Situação", ["Todas", "Pendentes", "Concluídas"], horizontal=True, key="cr_estado")
        ordem = f4.selectbox("Ordenar por", ["Gravidade", "Maior risco previsto", "Maior quantidade (caixas)", "Horário mais apertado"], key="cr_ordem")
        v = av[av["nivel"].isin([NIVEIS_TELA[n] for n in niveis])]
        if cluster != "Todos":
            v = v[v["clusters"].str.contains(cluster, regex=False)]
        if ordem == "Maior risco previsto":
            v = v.assign(_r=v["prev_pct"].fillna(-1)).sort_values(["_r", "nivel"], ascending=False)
        elif ordem == "Maior quantidade (caixas)":
            v = v.sort_values(["volume", "nivel"], ascending=False)
        elif ordem == "Horário mais apertado":
            folga = pz.groupby("Load")["folga"].min() if len(pz) else pd.Series(dtype=float)
            v = v.assign(_f=v["Load"].map(folga).fillna(9999)).sort_values(["_f", "nivel"], ascending=[True, False])
        else:
            v = v.sort_values(["nivel", "volume"], ascending=[False, False])
        if achadas:
            st.markdown(f"**Resultado da busca ({len(achadas)})**")
            for l in achadas[:5]:
                ss[f"cr_aberto_{l}"] = True
                rr = av[av["Load"] == l].iloc[0]
                _cartao(l, rr.to_dict(), p[p["Load"] == l].reset_index(drop=True), marcas, fonte, notas, c, agora, ao_vivo_hoje)
            st.divider()
        lista = []
        for r in v.itertuples():
            if r.Load in achadas[:5]:
                continue
            stops = p[p["Load"] == r.Load].reset_index(drop=True)
            f = sum(1 for x in stops["parada"] if entregas.chave(fonte, r.Load, x) in marcas)
            if (estado_ == "Pendentes" and f == len(stops)) or (estado_ == "Concluídas" and f < len(stops)):
                continue
            lista.append((r, stops))
        limite = ss.setdefault("cr_limite", POR_PAGINA)
        for r, stops in lista[:limite]:
            _cartao(r.Load, r._asdict(), stops, marcas, fonte, notas, c, agora, ao_vivo_hoje)
        if not lista:
            st.success("Nenhuma carga nesses filtros.")
        elif len(lista) > limite:
            st.button(f"Mostrar mais {min(POR_PAGINA, len(lista) - limite)} (faltam {len(lista) - limite})",
                      on_click=lambda: ss.__setitem__("cr_limite", ss["cr_limite"] + POR_PAGINA))
        st.caption("Marque a chegada e a entrega de cada cliente: a previsão dos próximos passa a partir dessas horas reais, "
                   "e os avisos de recebimento ficam mais certeiros. “Ver rota no mapa” abre a rota da carga.")
    with tr:
        _aba_risco(av, hist)
    with tq:
        prioridade.painel(notas, pz, "pq_cr", escuro, so_risco=True)
    with t2:
        _avisos_tab(pz, avisos, motivo_off, c)
        with st.expander("Como cada cliente foi reconhecido (horário limite de recebimento)"):
            _limites_reconhecidos(p)
    with t3:
        _radar(notas, stats, escuro)
    with t4:
        _regras(av)
