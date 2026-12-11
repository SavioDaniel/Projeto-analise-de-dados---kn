"""Página 'Usuários' (só administradores): cadastrar, redefinir senha e remover, com as regras de senha."""
import streamlit as st

from . import auth, ui

REGRAS = [f"mínimo de {auth.MIN_SENHA} caracteres", "pelo menos uma letra maiúscula", "pelo menos um caractere especial (@ # ! %)",
          "sem espaços e sem o nome do usuário"]


def _regras() -> None:
    st.caption("Regras da senha: " + " · ".join(REGRAS) + ".")


def _sugerir() -> None:
    st.session_state["nu_sugestao"] = auth.gerar_senha()


def _cadastrar(admin: str) -> None:
    ss = st.session_state
    try:
        if ss["nu_senha"] != ss["nu_senha2"]:
            raise ValueError("As duas senhas não são iguais.")
        auth.cadastrar(admin, ss["nu_nome"], ss["nu_senha"], ss["nu_perfil"])
        ss["nu_msg"] = ("ok", f"Usuário “{ss['nu_nome'].strip().lower()}” cadastrado. Passe a senha a ele por um canal seguro; ele pode trocá-la depois.")
        for k in ("nu_nome", "nu_senha", "nu_senha2"):
            ss[k] = ""
    except auth.SenhaFraca as e:
        ss["nu_msg"] = ("erro", "Senha fraca. Ela precisa: " + "; ".join(e.problemas) + ".")
    except (ValueError, PermissionError) as e:
        ss["nu_msg"] = ("erro", str(e))


def _redefinir(admin: str) -> None:
    ss = st.session_state
    try:
        if ss["rs_senha"] != ss["rs_senha2"]:
            raise ValueError("As duas senhas não são iguais.")
        auth.redefinir(admin, ss["rs_usuario"], ss["rs_senha"])
        ss["nu_msg"] = ("ok", f"Senha de “{ss['rs_usuario']}” redefinida.")
        ss["rs_senha"] = ss["rs_senha2"] = ""
    except auth.SenhaFraca as e:
        ss["nu_msg"] = ("erro", "Senha fraca. Ela precisa: " + "; ".join(e.problemas) + ".")
    except (ValueError, PermissionError) as e:
        ss["nu_msg"] = ("erro", str(e))


def _remover(admin: str) -> None:
    ss = st.session_state
    try:
        auth.remover(admin, ss["rm_usuario"])
        ss["nu_msg"] = ("ok", f"Usuário “{ss['rm_usuario']}” removido.")
    except (ValueError, PermissionError) as e:
        ss["nu_msg"] = ("erro", str(e))


def pagina(admin: str) -> None:
    if auth.perfil(admin) != "admin":
        st.error("Só administradores acessam esta página.")
        return
    st.subheader("Usuários")
    msg = st.session_state.pop("nu_msg", None)
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1])
    lista = auth.listar()
    st.dataframe([{"Usuário": u["usuario"], "Perfil": "Administrador" if u["perfil"] == "admin" else "Usuário",
                   "Criado em": u["criado_em"], "Criado por": u["criado_por"]} for u in lista], hide_index=True, **ui.largura(st.dataframe))
    t1, t2, t3 = st.tabs(["➕ Cadastrar usuário", "🔑 Redefinir senha", "🗑️ Remover"])
    with t1:
        with st.form("novo_usuario", clear_on_submit=False):
            c1, c2 = st.columns([2, 1])
            c1.text_input("Usuário (3 a 64 caracteres: letras minúsculas, números, . _ - @)", key="nu_nome", autocomplete="off")
            c2.selectbox("Perfil", ["usuario", "admin"], format_func=lambda x: "Usuário" if x == "usuario" else "Administrador", key="nu_perfil")
            c3, c4 = st.columns(2)
            c3.text_input("Senha", type="password", key="nu_senha", autocomplete="new-password")
            c4.text_input("Repita a senha", type="password", key="nu_senha2", autocomplete="new-password")
            _regras()
            st.form_submit_button("Cadastrar", on_click=_cadastrar, args=(admin,), type="primary")
        st.button("🎲 Sugerir uma senha (mais forte)", on_click=_sugerir)
        if st.session_state.get("nu_sugestao"):
            st.code(st.session_state["nu_sugestao"], language=None)
            st.caption("Copie e cole nos dois campos. Ela só aparece aqui; depois que sair da tela, ninguém consegue ver a senha de volta.")
    with t2:
        with st.form("redefinir"):
            st.selectbox("Usuário", [u["usuario"] for u in lista], key="rs_usuario")
            c1, c2 = st.columns(2)
            c1.text_input("Nova senha", type="password", key="rs_senha", autocomplete="new-password")
            c2.text_input("Repita a nova senha", type="password", key="rs_senha2", autocomplete="new-password")
            _regras()
            st.form_submit_button("Redefinir", on_click=_redefinir, args=(admin,))
    with t3:
        outros = [u["usuario"] for u in lista if u["usuario"] != admin]
        if outros:
            with st.form("remover"):
                st.selectbox("Usuário a remover", outros, key="rm_usuario")
                st.form_submit_button("Remover usuário", on_click=_remover, args=(admin,))
        else:
            st.info("Não há outros usuários para remover.")


def trocar_minha_senha(usuario: str) -> None:
    """Formulário para o próprio usuário trocar a senha (usado na barra lateral)."""
    with st.form("trocar_senha", clear_on_submit=True):
        atual = st.text_input("Senha atual", type="password", autocomplete="current-password")
        nova = st.text_input("Nova senha", type="password", autocomplete="new-password")
        nova2 = st.text_input("Repita a nova senha", type="password", autocomplete="new-password")
        _regras()
        if st.form_submit_button("Trocar senha"):
            try:
                if nova != nova2:
                    raise ValueError("As duas senhas novas não são iguais.")
                auth.trocar_propria_senha(usuario, atual, nova)
                st.success("Senha trocada.")
            except auth.SenhaFraca as e:
                st.error("Senha fraca. Ela precisa: " + "; ".join(e.problemas) + ".")
            except ValueError as e:
                st.error(str(e))
