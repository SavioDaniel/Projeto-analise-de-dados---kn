"""Seção 'Rota de um veículo (Load)': várias entregas, tempo até cada uma e ordem que você escolhe."""
import os

import pandas as pd
import streamlit as st

from . import config, geo, locais, mapa, redes, rotas, ui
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

    ui.plotly(mapa.montar_mapa_veiculo(origem, tab, r["linha"], escuro, tam["fonte"], tam["mapa"]), "mapa_veiculo", cfg_plotly)
    st.markdown("<div style='height:44px'></div>", unsafe_allow_html=True)   # espaço para o crédito do mapa

    cr = config.CORES_REDE
    st.markdown(f'<span style="color:{config.COR_PARADA}">●</span> entrega &nbsp; <span style="color:{cr["Atacadão"]}">●</span> Atacadão '
                f'&nbsp; <span style="color:{cr["Carrefour"]}">●</span> Carrefour &nbsp; <span style="color:{config.COR_ROTA}">━</span> trajeto',
                unsafe_allow_html=True)
    st.markdown("**Ordem de entrega**  ·  " + ("definida por você" if salva else "sugerida (a mais curta)"))
    ss["rv_ids"], ss["rv_chave"] = list(tab["parada"]), chave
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
