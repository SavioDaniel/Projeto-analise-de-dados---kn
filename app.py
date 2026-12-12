"""KN TrackView – painel de cargas do estado de São Paulo.
Rodar com:  python -m streamlit run app.py     (criado por Sávio Daniel)"""
import io
import math
import os

import pandas as pd
import streamlit as st

from src import arquivos as arq
from src import (alertas, analise, auth, config, geo, graficos, indicadores, leitura, login, mapa, onedrive, pag_criticos,
                 pag_entrega, pag_ocorrencias, pag_retornos, pag_rotas, pag_usuarios, ajuda, prioridade, redes, status_base, tela, tema, tempo, ui, ui_base)

st.set_page_config(page_title="KN TrackView", page_icon=str(config.LOGO), layout="wide", initial_sidebar_state="collapsed")
ui.sem_traducao()   # avisa o navegador para não traduzir a página (evita o erro removeChild)
st.markdown(tela.css_global(), unsafe_allow_html=True)
st.markdown(tema.css(), unsafe_allow_html=True)


@st.cache_resource
def _ligar_nuvem() -> bool:
    """Uma vez por execução: liga o OneDrive (se estiver configurado) e cria o administrador inicial pelos Secrets."""
    nuvem = onedrive.iniciar()
    auth.iniciar_do_segredo()
    return nuvem


_ligar_nuvem()
auth.iniciar_do_segredo()   # de novo a cada execução (barato): se os Secrets foram salvos depois do app subir, o admin é criado agora
pag_ocorrencias.iniciar_vigia()   # lembretes funcionam em segundo plano, mesmo antes do login

# ---------- acesso ----------
if not st.session_state.get("autenticado"):
    login.tela_login()
    st.stop()

PRINCIPAIS = [("Cidade", "Local"), ("Itinerário", "Itinerario"), ("Status", "Status"), ("Ocorrência", "Ocorrencia"),
              ("Cluster", "Cluster"), ("Nível da carga", "NivelCarga")]
EXTRAS = [("Veículo", "Veiculo"), ("Tipo de veículo", "TipoVeiculo"), ("Load", "Load"), ("Cliente", "Cliente"),
          ("Agendamento", "Agendamento"), ("Bairro", "Bairro"), ("Entregas na carga", "FaixaEntregas"),
          ("Limite de recebimento", "Limite"), ("Com ocorrência", "ComOcorrencia"), ("Atraso", "Atraso"),
          ("Faixa de valor", "FaixaValor"), ("Quantidade da carga", "VolumeCarga"), ("Rede preferencial", "RedePreferencial")]
PADROES = [
    dict(tipo="Pizza", dim="Status", medida="Notas", cor="Nenhum", topn=10),
    dict(tipo="Pareto", dim="Ocorrência", medida="Notas", cor="Nenhum", topn=8, outros=False, vazios=False),
    dict(tipo="Barras", dim="Cluster", medida="Notas", cor="Nenhum", topn=12),
    dict(tipo="Barras empilhadas", dim="Cidade", medida="Notas", cor="Status", topn=8),
    dict(tipo="Colunas", dim="Cidade", medida="Quantidade (caixas)", cor="Nenhum", topn=10),
    dict(tipo="Rosca", dim="Nível da carga", medida="Notas", cor="Nenhum", topn=10),
    dict(tipo="Barras", dim="Cliente", medida="Quantidade (caixas)", cor="Nenhum", topn=10),
    dict(tipo="Dispersão", dim="Load", medida="Valor (R$)", cor="Nenhum", topn=21),
]
PLOTLY_CFG = {"displaylogo": False}   # tira a marca do Plotly da barra do gráfico
PAGINAS = ["Análise Geral", "Críticos", "Retornos", "Registro de Ocorrências"]
ICONES = {"Análise Geral": "📊", "Críticos": "🚨", "Retornos": "↩️", "Registro de Ocorrências": "📝", "Usuários": "👥"}
USUARIO = st.session_state.get("usuario", "")
if auth.perfil(USUARIO) == "admin":
    PAGINAS.append("Usuários")


@st.cache_data(show_spinner=False)
def carregar(caminho: str, mtime: float):
    """`mtime` só serve para o cache perceber que o arquivo foi salvo de novo. Devolve (tabela, informações)."""
    return leitura.ler_com_info(caminho)


def ler_arquivo(caminho, enviado, avisar=True):
    """(tabela, informações, nome) do arquivo escolhido; None se não há arquivo ou não deu para ler (já avisou na tela)."""
    try:
        if enviado is not None:
            df, info = leitura.ler_com_info(io.BytesIO(enviado.getvalue()), enviado.name)
            return df, info, enviado.name
        if caminho:
            if st.session_state.get("usa_nuvem"):
                onedrive.sincronizar_planilhas()          # no máximo 1 vez a cada 5 min
            df, info = carregar(caminho, os.path.getmtime(caminho))
            return df, info, caminho
    except arq.ArquivoNaoSuportado as e:
        if avisar:
            st.error(str(e))
        return None
    except Exception as e:
        if avisar:
            st.error(f"Não consegui ler este arquivo: {e}")
        return None
    if avisar:
        st.info("Escolha a pasta das planilhas (ou conecte o OneDrive) na barra lateral, ou arraste um arquivo.")
    return None


def tema_escuro() -> bool:
    try:
        return st.context.theme.type != "light"
    except Exception:
        return True


cartoes = ui.cartoes


def notas_do_arquivo(caminho, enviado, avisar=True):
    """(tabela por nota com nível da carga e volume, nome do arquivo, prazos de recebimento) ou None."""
    r = ler_arquivo(caminho, enviado, avisar)
    if r is None:
        return None
    notas, pz = analise.preparar(r[0], r[2])
    return notas, r[2], pz


@st.fragment(run_every=config.REFRESH)
def criticos(caminho, enviado, escuro):
    """Atualiza sozinho quando o arquivo é salvo."""
    r = notas_do_arquivo(caminho, enviado)
    if r is not None:
        notas = r[0]
        pag_criticos.pagina(status_base.pendentes(notas), r[1], escuro, r[2], todas=notas)


@st.fragment(run_every="190s")   # intervalo alto de propósito (não pesa em PC fraco); os avisos usam janelas de horário
def faixa_de_avisos(caminho, enviado):
    """Em TODAS as páginas: avisos do horário de recebimento (1º a 35 min e 2º a 15 min do limite) em faixa, aviso rápido,
    notificação do navegador e Telegram. Cada aviso é dado uma vez por entrega."""
    r = notas_do_arquivo(caminho, enviado, avisar=False)
    if r is None:
        return
    notas, fonte, pz = r
    lista, _ = analise.avisos_agora(notas, pz)
    if not lista:
        return
    for a in lista[:4]:
        st.markdown(tema.alerta_html(a, alertas.titulo(a, False), alertas.texto(a)), unsafe_allow_html=True)
    if len(lista) > 4:
        st.caption(f"+ {len(lista) - 4} aviso(s) na página Críticos > Horário de recebimento.")
    ss = st.session_state
    vistos = ss.setdefault("avisos_vistos", set())
    novos_aqui = [a for a in lista if (a["load"], a["parada"], a["tipo"]) not in vistos]
    for a in novos_aqui:
        vistos.add((a["load"], a["parada"], a["tipo"]))
        st.toast(f"{alertas.titulo(a)} — {a['cliente']}", icon="⏱️")
    if novos_aqui and ss.get("avisos_navegador"):
        ui.executar_js(alertas.js_notificacao(novos_aqui), f"kn_n_{len(vistos)}")
    for a in alertas.novos(fonte, lista):          # só o primeiro navegador que vê dispara o Telegram
        alertas.enviar_telegram(alertas.mensagem_telegram(a))


def limpar_filtros():
    for k in [k for k in st.session_state if k.startswith("f_")]:
        del st.session_state[k]


def _passos_valor(v0: float, v1: float) -> list:
    """Valores redondos para o controle de faixa (R$ 0, 500, 1.000...), com o menor e o maior valor reais nas pontas."""
    nice = [0, 100, 250, 500, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 30000, 50000, 100000]
    lo, hi = math.floor(v0), math.ceil(v1)
    return sorted({lo, hi, *[x for x in nice if lo < x < hi]})


def painel_filtros(notas: pd.DataFrame) -> pd.DataFrame:
    with st.expander("🔎 Filtros (deixe vazio para ver tudo)", expanded=True):
        ok = pd.Series(True, index=notas.index)
        extras = [(n, c) for n, c in EXTRAS if c in notas]
        escolhidos = st.multiselect("➕ Mais filtros", [n for n, _ in extras], key="f_mais",
                                    placeholder="Escolha outros filtros para mostrar aqui")
        lista = [x for x in PRINCIPAIS if x[1] in notas] + [x for x in extras if x[0] in escolhidos]
        cols = st.columns(3)
        for i, (nome, col) in enumerate(lista):
            ser = graficos.rotulo(notas[col], nome)
            ops, key = sorted(ser.unique()), f"f_{col}"
            if key in st.session_state:   # tira escolhas que não existem mais neste arquivo
                st.session_state[key] = [v for v in st.session_state[key] if v in ops]
            sel = cols[i % 3].multiselect(nome, ops, key=key, placeholder="Todos")
            ok &= ser.isin(sel) if sel else True
        if "Valor" in notas and notas["Valor"].max() > notas["Valor"].min():
            vmin, vmax = float(notas["Valor"].min()), float(notas["Valor"].max())
            passos = _passos_valor(vmin, vmax)
            lo, hi = st.select_slider("Valor da nota fiscal", options=passos, value=(passos[0], passos[-1]),
                                      format_func=lambda v: ui.brl(v, 0), key=f"f_valor_{passos[0]}_{passos[-1]}",
                                      help="Valor de cada nota = soma de todos os itens dela. Arraste as pontas para ver "
                                           "só notas dentro de uma faixa de valor.")
            st.caption(f"Notas de {ui.brl(lo, 0)} a {ui.brl(hi, 0)} · menor nota do arquivo: {ui.brl(vmin)} · maior: {ui.brl(vmax)}")
            ok &= notas["Valor"].between(lo, hi)
        st.button("Limpar filtros", on_click=limpar_filtros)
    return notas[ok]


def bloco_grafico(notas: pd.DataFrame, i: int, p: dict, escuro: bool, tam: dict):
    with st.container(border=True):
        with st.popover(f"⚙️ Configurar gráfico {i + 1}"):
            tipo = st.selectbox("Formato", graficos.TIPOS, graficos.TIPOS.index(p["tipo"]), key=f"g{i}_tipo")
            dim = st.selectbox("Agrupar por", list(graficos.DIMENSOES), list(graficos.DIMENSOES).index(p["dim"]), key=f"g{i}_dim")
            medida = st.selectbox("Medir", list(graficos.MEDIDAS), list(graficos.MEDIDAS).index(p["medida"]), key=f"g{i}_med")
            opcoes = ["Nenhum"] + list(graficos.DIMENSOES)
            cor = st.selectbox("Dividir por (cor)", opcoes, opcoes.index(p["cor"]), key=f"g{i}_cor")
            topn = st.slider("Quantos itens mostrar", 3, 30, p["topn"], key=f"g{i}_top")
            outros = st.checkbox("Juntar o resto em “Outros”", p.get("outros", True), key=f"g{i}_out")
            vazios = st.checkbox("Incluir notas sem informação", p.get("vazios", True), key=f"g{i}_vaz")
            ordem = st.radio("Ordem", graficos.ORDENS, key=f"g{i}_ord", horizontal=True)
            paleta = st.selectbox("Cores", list(graficos.PALETAS), key=f"g{i}_pal")
            rotulos = st.checkbox("Mostrar valores", True, key=f"g{i}_rot")
        if tipo in graficos.ESPECIAIS:
            titulo = f"Distribuição de {medida}" if tipo == "Histograma" else f"Peso x valor por {dim}"
            fig = graficos.figura_notas(notas, tipo, dim, medida, cor, titulo, paleta, escuro, tam["fonte"], tam["graf"], topn)
        else:
            g, grupos = graficos.preparar(notas, dim, medida, cor, topn, outros, ordem, vazios)
            if tipo in ("Barras empilhadas", "Barras 100%", "Mapa de calor") and "cor" not in g:
                st.caption("Este formato precisa de “Dividir por (cor)”. Mostrando barras por enquanto.")
            fig = graficos.figura(g, grupos, tipo, f"{medida} por {dim}", paleta, rotulos, escuro, dim, medida,
                                  fonte=tam["fonte"], altura=tam["graf"])
        ui.plotly(fig, f"g{i}_fig", PLOTLY_CFG)


# ---------- configurações (barra lateral, fechada por padrão; o menu de páginas fica no ☰ do topo) ----------
with st.sidebar:
    st.markdown("### ⚙️ Configurações")
    nuvem_ligada = onedrive.configurado()
    origem_dados = "📁 Pasta do computador"
    with st.expander("📁 Planilhas", expanded=False):
        if nuvem_ligada:
            origem_dados = st.radio("De onde vêm as planilhas", ["☁️ OneDrive", "📁 Pasta do computador"], horizontal=True, key="origem_dados")
        st.session_state["usa_nuvem"] = nuvem_ligada and origem_dados.startswith("☁️")
        if st.session_state["usa_nuvem"]:
            res = onedrive.sincronizar_planilhas(forcar=st.session_state.pop("forcar_sync", False))
            pasta = str(config.PASTA_NUVEM)
            if res.get("erro"):
                st.error(res["erro"])
            else:
                st.caption(f"☁️ {res.get('arquivos', 0)} planilha(s) · conferido às {res.get('atualizados_em', '')}")
        else:
            pasta = st.text_input("Pasta das planilhas", config.carregar_pasta())
            if pasta != config.carregar_pasta():
                config.salvar_pasta(pasta)
        arquivos = leitura.listar_arquivos(pasta)
        if st.button("🔄 Recarregar dados agora"):
            st.session_state["forcar_sync"] = True
            st.cache_data.clear()
            st.rerun()
        escolhido = st.selectbox("Arquivo em uso", arquivos["relativo"]) if len(arquivos) else None
        enviado = st.file_uploader("Ou arraste a planilha aqui", type=[e.lstrip(".") for e in config.EXTENSOES])
        if enviado is not None:
            st.warning(f"Usando {enviado.name} (não se atualiza). Clique no X para voltar à pasta.")
    ui_base.painel_lateral()
    with st.expander("⏱️ Recebimento das notas"):
        st.time_input("Saída padrão do CD", pd.Timestamp(2000, 1, 1, 6, 0).time(), key=analise.CHAVES["saida"], step=300,
                      help="Hora em que o veículo sai do CD quando você não marcou a saída real (editável em cada carga).")
        st.slider("Minutos parado em cada cliente", 0, 120, config.MIN_PARADA, 5, key=analise.CHAVES["parado"])
        nomes_cidades = sorted(geo.carregar_cidades()["nome"])
        st.selectbox("Ponto de saída (CD)", nomes_cidades, index=nomes_cidades.index(geo.carregar_cidades().at[config.ORIGEM_PADRAO, "nome"]),
                     key=analise.CHAVES["origem"], accept_new_options=True)
        st.checkbox("Avisar também pelo plano (cargas sem marcação)", True, key=analise.CHAVES["plano"],
                    help="Desligado: só avisa cargas em que você marcou a saída ou a chegada em algum cliente.")
        sim = st.checkbox("Simular o horário (teste)", False, key=analise.CHAVES["sim"],
                          help="Finge que agora é outra hora, para ver os avisos de 35 e 15 min sem esperar.")
        if sim:
            st.time_input("Hora simulada", pd.Timestamp(2000, 1, 1, 10, 30).time(), key=analise.CHAVES["sim_hora"], step=300)
    with st.expander("🗺️ Mapa e avisos"):
        usar_osrm = st.checkbox("Rota real pelas ruas (OSRM)", config.USAR_OSRM)
        st.checkbox("🔔 Notificação no navegador", False, key="avisos_navegador",
                    help="Mostra os avisos de recebimento como notificação do navegador (o navegador pede sua permissão uma vez).")
        if st.session_state.get("avisos_navegador"):
            ui.executar_js(alertas.JS_PEDIR_PERMISSAO, "kn_perm")
    with st.expander(f"👤 {USUARIO}"):
        st.caption("Administrador" if auth.perfil(USUARIO) == "admin" else "Usuário")
        with st.popover("Trocar minha senha"):
            pag_usuarios.trocar_minha_senha(USUARIO)


def _ir(pg: str) -> None:
    st.session_state["pagina"] = pg


def _sair() -> None:
    for k in ("autenticado", "usuario"):
        st.session_state.pop(k, None)


def menu_topo(caminho, enviado) -> str:
    """Botão ☰: abre a lista de páginas. Devolve a página escolhida."""
    if st.session_state.get("pagina") not in PAGINAS:
        st.session_state["pagina"] = PAGINAS[0]
    atual = st.session_state["pagina"]
    c1, cj, c2 = st.columns([1, 1, 14], vertical_alignment="center")
    if cj.button("❓", key="btn_ajuda", help="Tirar uma dúvida"):
        ajuda.janela(lambda: (lambda r: (r[0], r[2]) if r else None)(notas_do_arquivo(caminho, enviado, False)))
    with c1.popover("☰", help="Menu"):
        for pg in PAGINAS:
            st.button(f"{ICONES[pg]}  {pg}", key=f"menu_{pg}", on_click=_ir, args=(pg,), type="primary" if pg == atual else "secondary",
                      **ui.largura(st.button))
        st.divider()
        st.button("↪ Sair", key="menu_sair", on_click=_sair, **ui.largura(st.button))
    c2.markdown(f"<span style='opacity:.8'>{ICONES[atual]} <b>{atual}</b></span>", unsafe_allow_html=True)
    return atual


def rota_de_para(notas, usar_osrm, escuro, tam):
    nomes = sorted(geo.carregar_cidades()["nome"])
    c1, c2 = st.columns(2)
    de_txt = c1.selectbox("De", nomes, index=None, placeholder="Digite a cidade de saída",
                          accept_new_options=True, key="rota_de")
    para_txt = c2.selectbox("Para", nomes, index=None, placeholder="Digite a cidade de destino",
                            accept_new_options=True, key="rota_para")
    de = para = rotas = None
    if de_txt and para_txt:
        with st.spinner("Buscando a melhor rota..."):
            de, para = geo.localizar(de_txt), geo.localizar(para_txt)
            for txt, achou in ((de_txt, de), (para_txt, para)):
                if achou is None:
                    st.warning(f"Não encontrei “{txt}” no estado de São Paulo.")
            if de and para:
                rotas = geo.melhor_rota(de[1:], para[1:], usar_osrm)
    if rotas:
        r = rotas[0]
        alt = " · ".join(f'{x["tempo"]} ({x["km"]:.0f} km)' for x in rotas[1:]) or "nenhuma"
        cartoes([(f"Tempo estimado · {de[0]} → {para[0]}", r["tempo"], config.COR_ROTA),
                 ("Distância", f'{r["km"]:.0f} km', config.COR_PETROLEO),
                 ("Rotas alternativas", alt, "#7B8794")])
        if r["estimada"]:
            st.caption("Estimativa em linha reta (sem OSRM). Ligue a internet e marque “Rota real” na barra lateral.")
    pontos, faltam = geo.pontos_por_cidade(notas)
    if faltam:
        st.warning("Cidades sem coordenada (adicione em data/cidades_sp.csv): " + ", ".join(faltam))
    ui.plotly(mapa.montar_mapa(pontos, rotas, de, para, escuro, tam["fonte"], tam["mapa"]), "mapa", PLOTLY_CFG)
    st.markdown("<div style='height:44px'></div>", unsafe_allow_html=True)   # espaço para o crédito do mapa não encostar no título


@st.fragment(run_every=config.REFRESH)
def painel(caminho, enviado, usar_osrm, escuro, modo):
    """Reexecuta sozinho: se o arquivo for salvo no Excel, os números mudam aqui."""
    tam = tela.TAMANHOS[modo]
    r = ler_arquivo(caminho, enviado)
    if r is None:
        return
    df, info, fonte = r
    if enviado is None:
        salvo = pd.Timestamp.fromtimestamp(os.path.getmtime(caminho)).strftime("%d/%m %H:%M:%S")
        st.caption(f"Arquivo salvo em {salvo} · conferido às {tempo.agora():%H:%M:%S}")
    st.caption(f"Fonte: {fonte}")
    with st.expander("Conferir a leitura do arquivo"):
        pq = " · arquivo com Power Query (lendo o resultado da última atualização)" if info["power_query"] else ""
        st.write(f"Formato {info['formato']} · aba “{info['aba'] or '-'}” · cabeçalho na linha {info['linha'] + 1}{pq}")
        st.write("Valores lidos na coluna Status2 (por linha):")
        st.dataframe(df[config.COL_STATUS].value_counts(dropna=False).rename("linhas"))

    todas, _pz = analise.preparar(df, fonte)
    notas = painel_filtros(todas)
    c_info, c_baixar = st.columns([3, 1])
    c_info.caption(f"Mostrando {len(notas)} de {len(todas)} notas")
    if notas.empty:
        st.warning("Nenhuma nota com esses filtros.")
        return
    c_baixar.download_button("⬇️ Baixar notas filtradas (Excel)", indicadores.exportar_excel(notas),
                             file_name=f"notas_filtradas_{tempo.agora():%Y%m%d_%H%M}.xlsx",
                             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             on_click="ignore")

    cores = ["#7B8794", config.COR_PETROLEO, config.COR_RETORNO, config.COR_RETORNO_PARCIAL, config.COR_REENTREGA, "#4C78C9", "#D94F9B"]
    cartoes([(nome, f'<span title="{ui.brl(valor)}">{ui.brl_curto(valor)}</span>' if nome == "Valor total" else ui.num(valor, 0) if nome.startswith("Quantidade") else valor, cor)
             for cor, (nome, valor) in zip(cores, indicadores.kpis(notas).items())])

    # ----- entregues x não entregues (base de status) -----
    pag_entrega.quadro(notas)

    # ----- quantidade de caixas (coluna Quantidade) -----
    st.subheader("Quantidade de caixas")
    with st.expander("📦 Quem tem mais caixas: cargas e clientes em ordem de prioridade", expanded=True):
        prioridade.painel(status_base.pendentes(notas), _pz, "pq_ag", escuro, so_risco=False, plotly_cfg=PLOTLY_CFG)

    # ----- mapa + rota De → Para -----
    st.subheader("Mapa e rota")
    modo_mapa = st.radio("Mostrar no mapa", ["Volume entregue", "Rota De → Para", "Rota de um veículo (Load)"], horizontal=True,
                         key="modo_mapa", label_visibility="collapsed")
    if modo_mapa.startswith("Volume"):
        pag_entrega.mapa_volume(notas, escuro, tam, PLOTLY_CFG)
    elif modo_mapa.startswith("Rota de um"):
        pag_rotas.secao(todas, fonte, usar_osrm, escuro, tam, PLOTLY_CFG)
    else:
        rota_de_para(notas, usar_osrm, escuro, tam)

    # ----- gráficos -----
    st.subheader("Gráficos")
    n = st.slider("Quantos gráficos mostrar", 1, len(PADROES), 5, key="n_graficos")
    por_linha = tam["por_linha"]   # 1 no celular, 2 no tablet/computador, 3 na TV
    for linha in range(0, n, por_linha):
        for col, i in zip(st.columns(por_linha), range(linha, min(linha + por_linha, n))):
            with col:
                bloco_grafico(notas, i, PADROES[i], escuro, tam)


caminho = str(arquivos.loc[arquivos["relativo"] == escolhido, "caminho"].iloc[0]) if escolhido else None
modo = tela.modo_atual("Automática")   # reconhece celular, tablet, computador e TV sozinho
pagina = menu_topo(caminho, enviado)
faixa_de_avisos(caminho, enviado)      # avisos de horário de recebimento: aparecem em qualquer página
if pagina == "Análise Geral":
    painel(caminho, enviado, usar_osrm, tema_escuro(), modo)
elif pagina == "Críticos":
    criticos(caminho, enviado, tema_escuro())
elif pagina == "Registro de Ocorrências":
    r_oc = notas_do_arquivo(caminho, enviado)
    pag_ocorrencias.pagina(status_base.pendentes(r_oc[0]) if r_oc else None, r_oc[2] if r_oc else None)
elif pagina == "Retornos":
    pag_retornos.pagina(tema_escuro(), PLOTLY_CFG)
else:
    pag_usuarios.pagina(USUARIO)
st.markdown(f'<div class="kn-credito">KN TrackView · v{config.VERSAO} · Criado por {config.AUTOR}</div>',
            unsafe_allow_html=True)
st.markdown(tela.css_modo(modo), unsafe_allow_html=True)
pag_ocorrencias.lembretes()   # por último: roda em qualquer página e mostra os lembretes
