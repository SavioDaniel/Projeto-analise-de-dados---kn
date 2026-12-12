"""Barra lateral: arrastar a base de acompanhamento e clicar em “Atualizar status das entregas”."""
import streamlit as st

from . import status_base, tempo, ui

EXT = ["xlsx", "xlsm", "xls", "xlsb", "csv"]


def _atualizar() -> None:
    ss = st.session_state
    arq = ss.get("base_status_arq")
    if arq is None:
        ss["base_msg"] = ("erro", "Arraste a base primeiro.")
        return
    try:
        novo = status_base.ler(arq.getvalue(), arq.name)
        r = status_base.atualizar(novo, arq.name, tempo.agora())
    except Exception as e:      # arquivo errado, sem as colunas NF/Status etc.
        ss["base_msg"] = ("erro", f"Não consegui ler essa base: {e}")
        return
    ss["base_msg"] = ("ok", f"Status atualizado: {r['notas_base']} notas lidas · {r['novas']} novas · {r['mudaram']} mudaram de status.")
    st.cache_data.clear()


def _limpar() -> None:
    status_base.limpar()
    st.session_state["base_msg"] = ("ok", "Status guardado apagado. Todas as notas voltam a valer como pendentes.")
    st.cache_data.clear()


def painel_lateral() -> None:
    ss = st.session_state
    info = status_base.info()
    with st.expander("📥 Base de acompanhamento (status)", expanded=False):
        st.caption("Arraste a base e clique em atualizar: notas entregues ou retornadas saem dos críticos.")
        st.file_uploader("Base de acompanhamento", type=EXT, key="base_status_arq", label_visibility="collapsed")
        st.button("🔄 Atualizar status das entregas", key="base_atualizar", on_click=_atualizar, type="primary",
                  disabled=ss.get("base_status_arq") is None, **ui.largura(st.button))
        msg = ss.get("base_msg")
        if msg:
            (st.success if msg[0] == "ok" else st.error)(msg[1])
        if info:
            st.caption(f"Última atualização: **{info.get('quando', '-')}** · {info.get('arquivo', '')} · "
                       f"{info.get('notas_guardadas', 0)} notas guardadas")
            b = status_base.carregar()
            if len(b):
                st.caption(" · ".join(f"{k} {v}" for k, v in b["status"].value_counts().items()))
            if st.checkbox("Quero apagar o status guardado", key="base_conf"):
                st.button("Apagar status", on_click=_limpar)
