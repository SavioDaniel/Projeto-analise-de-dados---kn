"""Página 'Registro de Ocorrências' e o lembrete que aparece em qualquer página."""
import time

import streamlit as st

from . import ocorrencias as oc
from . import redes, ui

SEM_LOAD = "(nenhuma)"
FILTROS_REDE = ["Todas", "Só de redes (Atacadão/Carrefour)", "Atacadão", "Carrefour"]


@st.cache_resource
def iniciar_vigia() -> bool:
    """Liga o vigia dos lembretes uma única vez por execução do painel."""
    oc.iniciar_vigia()
    return True


@st.fragment(run_every="1s")
def lembretes() -> None:
    """Em todas as páginas: mostra por 4 s a caixa do lembrete que o vigia acabou de disparar."""
    ss = st.session_state
    itens, ts = oc.aviso_recente()
    if not itens:
        return
    if ss.get("aviso_ts") != ts:   # o texto só é montado uma vez por aviso, para a animação não reiniciar
        ss["aviso_ts"] = ts
        ss["aviso_html"] = oc.html_aviso(itens, time.time() - ts)
    st.markdown(ss["aviso_html"], unsafe_allow_html=True)


def _registrar() -> None:
    ss = st.session_state
    num, motivo = ss.oc_num.strip(), ss.oc_motivo.strip()
    if not num or not motivo:
        ss["oc_flash"] = ("erro", "Preencha o número e o motivo da ocorrência.")
        return
    load = "" if ss.get("oc_load", SEM_LOAD) == SEM_LOAD else ss.oc_load
    receb = ss.get("oc_receb") or ""
    achadas = set(ss.get("oc_redes_por_load", {}).get(load, []))   # redes da carga escolhida
    r = redes.rede_do_nome(receb)                                   # ou a rede do recebedor digitado
    if r:
        achadas.add(r)
    oc.registrar(num, motivo, receb, ss.oc_int, load, ", ".join(sorted(achadas)))
    marca = f" · relacionada a {', '.join(sorted(achadas))}" if achadas else ""
    ss["oc_flash"] = ("ok", f"OC {num} registrada como Aberto{marca}. Lembrete a cada {ss.oc_int} min.")
    ss.oc_num = ss.oc_motivo = ""
    ss.oc_receb = None


def _salvar_tabela(chave: str) -> None:
    """Roda no instante em que você edita a tabela, ANTES da página ser redesenhada: grava as
    mudanças e troca a chave do editor para ele recomeçar com o que ficou salvo."""
    ss = st.session_state
    vista = ss.get("oc_vista")
    mudancas = (ss.get(chave) or {}).get("edited_rows", {})
    if vista is not None and mudancas:
        ed = vista.astype(object).copy()
        for pos, campos in mudancas.items():
            for col, valor in campos.items():
                if col in ed.columns and int(pos) < len(ed):
                    ed.iat[int(pos), ed.columns.get_loc(col)] = valor
        oc.aplicar_edicoes(ed)
    ss["oc_ed_v"] = ss.get("oc_ed_v", 0) + 1


def pagina(notas=None, pz=None) -> None:
    """`notas` = tabela por nota do arquivo escolhido (para listar as loads e achar as redes)."""
    ss = st.session_state
    st.subheader("Registro de Ocorrências")
    av = redes.avaliar_cargas(notas, pz) if notas is not None and len(notas) else None
    loads = [str(x) for x in sorted(notas["Load"].dropna().unique())] if notas is not None and len(notas) else []
    ss["oc_redes_por_load"] = ({str(r.Load): [x for x in r.redes.split(", ") if x] for r in av.itertuples()}
                               if av is not None else {})
    load = st.selectbox("Load (veículo) relacionada à ocorrência", [SEM_LOAD] + loads, key="oc_load")
    if load != SEM_LOAD:
        info = redes.resumo_da_load(av, load)
        if info and (info["redes"] or info["nivel"] >= 1):
            quem = f"tem {info['redes']} · " if info["redes"] else ""
            st.info(f"{info['icone']} {info['nivel_nome']}: Load {load} {quem}{info['entregas']} entrega(s). {info['motivo']}.")
        else:
            st.caption(f"Load {load} não tem entrega em Atacadão nem Carrefour e está sem alerta.")
    receb_opcoes = (sorted(notas[notas["Load"].astype(str) == load]["Cliente"].dropna().unique())
                    if notas is not None and load != SEM_LOAD else
                    (sorted(notas["Cliente"].dropna().unique()) if notas is not None else []))
    with st.form("nova_oc"):
        c1, c2 = st.columns(2)
        c1.text_input("Número do registro da ocorrência", key="oc_num")
        c2.selectbox("Nome do recebedor", receb_opcoes, index=None, placeholder="Escolha ou digite o nome",
                     accept_new_options=True, key="oc_receb")
        st.text_area("Motivo da ocorrência", key="oc_motivo", height=90)
        st.number_input("Lembrar a cada (minutos)", min_value=1, max_value=720, value=15, step=1, key="oc_int")
        st.form_submit_button("Registrar ocorrência (entra como Aberto)", on_click=_registrar)
    flash = ss.pop("oc_flash", None)
    if flash:
        (st.success if flash[0] == "ok" else st.error)(flash[1])

    df = oc.carregar()
    nivel_por_load = ({str(r.Load): f"{r.icone} {r.nivel_nome}" for r in av.itertuples() if r.nivel >= 0}
                      if av is not None else {})
    df["nivel"] = df["load"].map(lambda x: nivel_por_load.get(str(x), ""))
    abertas = int((df["status"] == "Aberto").sum())
    st.markdown(f"**{abertas}** aberta(s) · {len(df)} no total")
    c1, c2 = st.columns(2)
    ver = c1.radio("Mostrar", ["Abertas", "Todas"], horizontal=True, key="oc_ver")
    rede = c2.selectbox("Rede", FILTROS_REDE, key="oc_rede")
    vista = df if ver == "Todas" else df[df["status"] == "Aberto"]
    if rede == FILTROS_REDE[1]:
        vista = vista[vista["redes"] != ""]
    elif rede != FILTROS_REDE[0]:
        vista = vista[vista["redes"].str.contains(rede, regex=False)]
    if vista.empty:
        st.info("Nenhuma ocorrência para mostrar.")
    else:
        vista = (vista.assign(_o=vista["status"] != "Aberto").sort_values(["_o", "criado_em"], ascending=[True, False])
                 .drop(columns="_o").set_index("id"))
        ss["oc_vista"] = vista                      # o que está na tela agora (o callback precisa disso)
        chave = f"oc_ed_{ss.setdefault('oc_ed_v', 0)}_{ver}_{rede}"
        cfg = {
            "oc": st.column_config.TextColumn("OC"),
            "load": st.column_config.TextColumn("Load"),
            "redes": st.column_config.TextColumn("Rede"),
            "nivel": st.column_config.TextColumn("Nível da carga"),
            "motivo": st.column_config.TextColumn("Motivo da OC", width="large"),
            "recebedor": st.column_config.TextColumn("Recebedor"),
            "status": st.column_config.SelectboxColumn("Status", options=oc.STATUS, required=True),
            "intervalo_min": st.column_config.NumberColumn("Lembrar a cada (min)", min_value=1, max_value=720,
                                                            step=1, format="%d"),
            "criado_em": st.column_config.TextColumn("Registrada em"),
        }
        st.data_editor(vista, key=chave, on_change=_salvar_tabela, args=(chave,), num_rows="fixed", hide_index=True,
                       column_order=["oc", "load", "redes", "nivel", "motivo", "recebedor", "status",
                                     "intervalo_min", "criado_em"],
                       column_config=cfg, disabled=["oc", "load", "redes", "nivel", "criado_em"],
                       **ui.largura(st.data_editor))
    st.caption("Mude o Status para parar os lembretes daquela ocorrência. Só as ocorrências “Aberto” geram lembrete, "
               "a cada tempo que você definir em cada uma.")
    if oc.STATUS_NOTIF["ok"] is False:
        st.warning(f"O aviso do Windows (com o navegador minimizado) está desligado: {oc.STATUS_NOTIF['erro']}")
    elif oc.STATUS_NOTIF["ok"]:
        st.caption("🔔 Os lembretes também aparecem como notificação do Windows, mesmo com o navegador minimizado.")
