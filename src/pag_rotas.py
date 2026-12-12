"""Seção 'Rota de um veículo (Load)': várias entregas, tempo até cada uma e ordem que você escolhe."""
import os

import pandas as pd
import streamlit as st

import html

from . import config, geo, locais, mapa, redes, rotas, tempo, ui
from .formato import brl, num


def _reordenar(chave_editor: str) -> None:
    """Roda quando você muda o número da coluna 'Ordem': grava a nova ordem desta load."""
    ss = st.session_state
    ids, chave = ss.get("rv_ids", []), ss.get("rv_chave")
    mud = (ss.get(chave_editor) or {}).get("edited_rows", {})
    if ids and chave and mud:
        edicoes = {}
        for pos, campos in mud.items():
            if campos.get("ordem") is not None:
                edicoes[int(pos)] = campos["ordem"]
        if edicoes:
            rotas.salvar_ordem(chave, rotas.nova_ordem(ids, edicoes))
    ss["rv_ver"] = ss.get("rv_ver", 0) + 1


def _procurar_de_novo(paradas: list) -> None:
    locais.esquecer_aproximados(paradas)
    st.session_state["rv_ver"] = st.session_state.get("rv_ver", 0) + 1


def _voltar_sugerida(chave: str) -> None:
    rotas.apagar_ordem(chave)
    st.session_state["rv_ver"] = st.session_state.get("rv_ver", 0) + 1


def secao(todas: pd.DataFrame, fonte: str, usar_osrm: bool, escuro: bool, tam: dict, cfg_plotly: dict) -> None:
    """`todas` = todas as notas do arquivo (a rota de um veículo não depende dos filtros da página)."""
    ss = st.session_state
    av = redes.avaliar_cargas(todas)
    loads = sorted(todas["Load"].dropna().unique())
    cidades = geo.carregar_cidades()
    nomes = sorted(cidades["nome"])
    padrao = cidades.at[config.ORIGEM_PADRAO, "nome"]
    c1, c2, c3 = st.columns([1, 1.3, 1])
    load = c1.selectbox("Veículo (Load)", loads, key="rv_load", format_func=lambda x: f"Load {x}")
    origem_txt = c2.selectbox("Saída do veículo", nomes, index=nomes.index(padrao), accept_new_options=True, key="rv_origem")
    min_parada = c3.slider("Tempo parado em cada entrega (min)", 0, 120, config.MIN_PARADA, 5, key="rv_min",
                           help="Quanto tempo o veículo fica parado em cada cliente (descarregar, conferir, assinar). "
                                "Esse tempo é somado antes de ele seguir para a próxima entrega, então aumenta o tempo "
                                "de chegada das entregas seguintes. A chegada na primeira entrega não muda.")
    origem = geo.localizar(origem_txt or padrao)
    if origem is None:
        st.warning(f"Não encontrei “{origem_txt}” no estado de São Paulo.")
        return
    with st.spinner("Localizando o endereço de cada entrega..."):
        p, sem = rotas.com_coordenadas(rotas.paradas_da_load(todas, load))
    if sem:
        st.warning("Cidades sem coordenada (adicione em data/cidades_sp.csv): " + ", ".join(sem))
    if p.empty:
        st.info("Esta load não tem entregas com cidade conhecida.")
        return

    chave = f"{os.path.basename(fonte)}|{load}"
    salva = rotas.carregar_ordem(chave)
    p = rotas.aplicar_ordem(p, salva or rotas.ordem_sugerida((origem[1], origem[2]), p))
    r = rotas.montar(origem, p, usar_osrm, min_parada)
    tab = r["tabela"]

    info = redes.resumo_da_load(av, load)
    nivel = f"{info['icone']} {info['nivel_nome']}" if info else "-"
    ui.cartoes([("Chegada na última entrega", geo.formatar_tempo(r["chegada_ultima_min"]), config.COR_ROTA),
                ("Distância total", f"{r['km']:.0f} km", config.COR_PETROLEO),
                ("Entregas", len(tab), "#7B8794"),
                ("Valor da carga", brl(float(p["valor"].sum())) if "valor" in p else "-", "#4C78C9"),
                ("Risco de atraso", nivel, config.COR_RETORNO)])
    if info and info["nivel"] >= 1:
        st.caption(f"{info['motivo']}.")
    aprox = tab[tab["precisao"] == "centro da cidade"]
    if len(aprox):
        c1, c2 = st.columns([3, 1])
        c1.caption(f"≈ {len(aprox)} entrega(s) ficaram no centro da cidade (sem internet ou endereço não encontrado), "
                   "então a rota dentro da cidade é aproximada.")
        c2.button("Procurar de novo", on_click=_procurar_de_novo, args=(list(aprox["parada"]),), key="rv_novo")
    if r["estimada"]:
        st.caption("Parte do trajeto é estimativa em linha reta (sem OSRM). Ligue a internet e marque “Rota real” na barra lateral.")

    st.caption(f"📍 Saída: **{origem[0]}** · {config.CD_ENDERECO}" if config.ORIGEM_PADRAO and _e_cd(origem_txt, padrao) else f"📍 Saída: {origem[0]}")
    ss["rv_ids"], ss["rv_chave"] = list(tab["parada"]), chave
    _ordem_cards(tab, p, salva)
    ui.plotly(mapa.montar_mapa_veiculo(origem, tab, r["linha"], escuro, tam["fonte"], tam["mapa"]), "mapa_veiculo", cfg_plotly)
    st.markdown("<div style='height:44px'></div>", unsafe_allow_html=True)   # espaço para o crédito do mapa

    cr = config.CORES_REDE
    st.markdown(f'<span style="color:{config.COR_PARADA}">●</span> entrega &nbsp; <span style="color:{cr["Atacadão"]}">●</span> Atacadão '
                f'&nbsp; <span style="color:{cr["Carrefour"]}">●</span> Carrefour &nbsp; <span style="color:{config.COR_ROTA}">━</span> trajeto',
                unsafe_allow_html=True)
    with st.expander("✏️ Mudar a ordem de entrega (tabela)"):
        _editor_ordem(tab, p, chave, salva)


def _e_cd(origem_txt, padrao) -> bool:
    return geo._norm(origem_txt or padrao) == geo._norm(padrao)


def _ordem_cards(tab: pd.DataFrame, p: pd.DataFrame, salva) -> None:
    """Ordem de entrega em cartões: número, cliente, quando chega, caixas (barra), notas e se já foi entregue."""
    vol = [float(x) for x in p["volume"]] if "volume" in p else [0.0] * len(tab)
    ok = [float(x) for x in p["volume_ok"]] if "volume_ok" in p else [0.0] * len(tab)
    nres = [int(x) for x in p["resolvidas"]] if "resolvidas" in p else [0] * len(tab)
    lim = [x for x in p["limite"]] if "limite" in p else [None] * len(tab)
    topo = max(vol) if vol and max(vol) > 0 else 1.0
    total = sum(vol) or 1.0
    cr = config.CORES_REDE
    st.markdown(f"#### 🚚 Ordem de entrega · {'definida por você' if salva else 'sugerida (a mais curta)'}")
    cards = []
    for i, r in enumerate(tab.itertuples()):
        done = nres[i] >= int(r.notas) and int(r.notas) > 0
        cor = cr.get(r.rede, config.COR_PARADA) if r.rede else config.COR_PARADA
        pct = 100 * vol[i] / total
        selo = ('<span style="background:#3DBE8B;color:#06210F;border-radius:10px;padding:1px 9px;font-size:.74rem;font-weight:700">✅ ENTREGUE</span>'
                if done else f'<span style="background:rgba(255,159,67,.2);color:#FF9F43;border-radius:10px;padding:1px 9px;font-size:.74rem;font-weight:700">'
                             f'{"PARCIAL " + str(nres[i]) + "/" + str(int(r.notas)) if nres[i] else "A ENTREGAR"}</span>')
        rede = (f'<span style="border:1px solid {cor};color:{cor};border-radius:10px;padding:0 8px;font-size:.72rem;margin-left:6px">{html.escape(r.rede)}</span>'
                if r.rede else "")
        limtxt = tempo.hhmm(lim[i]) if lim[i] is not None else "-"
        cards.append(
            f'<div style="display:flex;gap:12px;align-items:stretch;margin:0 0 10px">'
            f'<div style="display:flex;flex-direction:column;align-items:center"><div style="width:34px;height:34px;border-radius:50%;background:{cor};'
            f'color:#fff;font-weight:800;display:flex;align-items:center;justify-content:center">{r.ordem}</div>'
            f'<div style="flex:1;width:2px;background:rgba(120,170,190,.35);margin-top:2px"></div></div>'
            f'<div style="flex:1;background:var(--kn-card,rgba(20,45,62,.62));border:1px solid var(--kn-borda,rgba(120,170,190,.22));'
            f'border-left:5px solid {cor};border-radius:14px;padding:10px 14px;{"opacity:.72;" if done else ""}">'
            f'<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><b>{html.escape(str(r.cliente).title()[:44])}{rede}</b>{selo}</div>'
            f'<div style="font-size:.84rem;opacity:.85;margin-top:2px">{html.escape(str(r.cidade))} · chega <b>{r.tempo}</b> · sai {r.saida} · '
            f'recebe NF até <b>{limtxt}</b> · {r.trecho_km:.0f} km no trecho · {int(r.notas)} nota(s)</div>'
            f'<div style="display:flex;align-items:center;gap:10px;margin-top:6px"><span style="font-size:.9rem;min-width:118px">📦 <b>{num(vol[i], 0)} cx</b>'
            f' <small style="opacity:.75">({pct:.0f}%)</small></span>'
            f'<div style="flex:1;height:8px;border-radius:6px;background:rgba(120,170,190,.2);overflow:hidden">'
            f'<div style="height:8px;width:{100 * vol[i] / topo:.0f}%;background:linear-gradient(90deg,#3DBE8B {100 * ok[i] / vol[i] if vol[i] else 0:.0f}%,{cor} 0)"></div></div></div>'
            f'</div></div>')
    st.markdown("".join(cards), unsafe_allow_html=True)
    st.caption("📦 A barra mostra o tamanho da entrega em caixas (verde = parte já entregue pela base de status).")


def _editor_ordem(tab: pd.DataFrame, p: pd.DataFrame, chave: str, salva) -> None:
    ss = st.session_state
    chave_ed = f"rv_ed_{ss.get('rv_ver', 0)}_{chave}"
    mostrar = tab.assign(valor=[float(x) for x in p["valor"]] if "valor" in p else 0.0,
                         conferir=[f"https://www.google.com/maps/search/?api=1&query={a},{b}"
                                   for a, b in zip(tab["lat"], tab["lon"])])[
        ["ordem", "cliente", "loja", "endereco", "cidade", "rede", "notas", "valor", "tempo", "saida", "trecho_km",
         "precisao", "conferir"]]
    st.data_editor(
        mostrar, key=chave_ed, on_change=_reordenar, args=(chave_ed,), hide_index=True, num_rows="fixed",
        disabled=[c for c in mostrar.columns if c != "ordem"],
        column_config={
            "ordem": st.column_config.NumberColumn("Ordem", min_value=1, max_value=len(tab), step=1, format="%d",
                                                   help="Mude o número para mudar a ordem de entrega."),
            "cliente": "Recebedor", "loja": "Loja", "cidade": "Cidade", "rede": "Rede", "notas": "Notas",
            "valor": st.column_config.NumberColumn("Valor (R$)", format="%.2f"),
            "endereco": "Endereço", "tempo": "Chega em", "saida": "Sai em", "precisao": "Ponto no mapa",
            "conferir": st.column_config.LinkColumn("Conferir", display_text="abrir no mapa"),
            "trecho_km": st.column_config.NumberColumn("Trecho (km)", format="%.0f")},
        **ui.largura(st.data_editor))
    st.caption("Escreva na coluna Ordem o número da posição que você quer (1 = primeira entrega). "
               "O mapa e os tempos se atualizam e a ordem fica salva para esta load.")
    if salva:
        st.button("Voltar para a ordem sugerida (mais curta)", on_click=_voltar_sugerida, args=(chave,))
