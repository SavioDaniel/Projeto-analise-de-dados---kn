"""Tela de login do KN TrackView (visual baseado no login em Tkinter do Sávio)."""
import base64
from functools import lru_cache

import streamlit as st

from . import auth, config

CSS = """<style>
[data-testid="stAppViewContainer"]{background-color:#061924;
 background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100' preserveAspectRatio='none'><polygon points='0,0 55,0 25,100 0,100' fill='%2308202e'/><polygon points='65,0 100,0 100,75 45,35' fill='%23092738'/></svg>");
 background-size:100% 100%}
[data-testid="stMain"],[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stToolbar"]{display:none}
[data-testid="stForm"]{background:#0b2433;border:1px solid #1b6b7d;border-radius:14px;padding:26px 28px}
div[data-baseweb="input"]{background:#2b3d48;border:1px solid #4a6270;border-radius:8px}
div[data-baseweb="input"] input{color:#eef6f9;background:transparent}
[data-testid="stFormSubmitButton"] button{background:#009aa6;color:#eef6f9;border:none;border-radius:22px;
 font-weight:700;letter-spacing:.06em;width:100%}
[data-testid="stFormSubmitButton"] button:hover{background:#00b3c0;color:#fff}
@keyframes kn-ent{from{opacity:0;transform:translateY(22px) scale(.98)}to{opacity:1;transform:none}}
@keyframes kn-flut{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
@keyframes kn-giro{to{transform:rotate(360deg)}}
@keyframes kn-onda{0%{background-position:0 50%}50%{background-position:100% 50%}100%{background-position:0 50%}}
[data-testid="stForm"]{animation:kn-ent .7s cubic-bezier(.2,.8,.2,1) both;box-shadow:0 20px 60px rgba(0,0,0,.5),0 0 0 1px rgba(40,184,204,.15)}
.kn-topo img{animation:kn-flut 3.6s ease-in-out infinite;box-shadow:0 0 0 0 rgba(40,184,204,.5)}
.kn-topo h1{background:linear-gradient(90deg,#eef6f9,#28b8cc,#FF6B1A,#eef6f9);background-size:300% 100%;-webkit-background-clip:text;
 background-clip:text;color:transparent;animation:kn-onda 6s ease infinite}
[data-testid="stFormSubmitButton"] button{transition:transform .15s,box-shadow .25s}
[data-testid="stFormSubmitButton"] button:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(0,154,166,.45)}
[data-testid="stAppViewContainer"]::before{content:"";position:fixed;width:520px;height:520px;right:-160px;bottom:-200px;border-radius:50%;
 border:2px dashed rgba(40,184,204,.25);animation:kn-giro 60s linear infinite;pointer-events:none}
[data-testid="stAppViewContainer"]::after{content:"";position:fixed;width:300px;height:300px;left:-90px;top:12%;border-radius:50%;
 background:radial-gradient(circle,rgba(255,107,26,.18),transparent 70%);animation:kn-flut 7s ease-in-out infinite;pointer-events:none}
@media (prefers-reduced-motion:reduce){*{animation:none !important}}
.kn-topo{text-align:center;margin-bottom:14px}
.kn-topo img{width:84px;height:84px;border-radius:50%;border:3px solid #28b8cc;margin-bottom:10px}
.kn-topo h1{font-size:1.7rem;margin:0;color:#eef6f9;padding:0}
.kn-topo p{margin:4px 0 0;font-size:.82rem;font-style:italic;color:#9eb3be}
.kn-rodape{position:fixed;left:18px;right:18px;bottom:10px;display:flex;justify-content:space-between;
 font-size:.72rem;color:#9eb3be;opacity:.7}
[data-testid="InputInstructions"]{display:none !important}
@media (max-width:640px){[data-testid="stForm"]{padding:18px 14px}.kn-topo h1{font-size:1.4rem}}
</style>"""


@lru_cache(maxsize=1)
def _logo_b64() -> str:
    return base64.b64encode(config.LOGO.read_bytes()).decode()


def tela_login() -> None:
    ss = st.session_state
    caixa = st.empty()          # a tela inteira de login mora aqui e some de uma vez ao entrar
    entrou = False
    with caixa.container():
        st.markdown(CSS, unsafe_allow_html=True)
        _, meio, _ = st.columns([1, 1.25, 1])
        with meio:
            st.markdown("<div style='height:5vh'></div>", unsafe_allow_html=True)
            with st.form("login"):
                st.markdown(f'<div class="kn-topo"><img src="data:image/png;base64,{_logo_b64()}">'
                            f'<h1>KN TrackView</h1><p>{config.SLOGAN}</p></div>', unsafe_allow_html=True)
                usuario = st.text_input("Usuário", placeholder="E-mail ou Usuário", label_visibility="collapsed")
                senha = st.text_input("Senha", type="password", placeholder="Senha", label_visibility="collapsed")
                enviar = st.form_submit_button("ENTRAR")
            if enviar:
                espera = auth.bloqueado(usuario)
                if espera:
                    st.error(f"Muitas tentativas. Aguarde {espera // 60 + 1} min e tente de novo.")
                elif auth.verificar(usuario, senha):
                    ss.update(autenticado=True, usuario=usuario.strip().lower())
                    entrou = True
                else:
                    st.error("Usuário ou senha inválidos. Tente novamente.")
            with st.popover("Esqueceu a senha?"):
                st.write("Peça a um administrador para redefinir sua senha (menu Usuários).")
        st.markdown(f'<div class="kn-rodape"><span>Version {config.VERSAO}</span>'
                    f'<span>Criado por {config.AUTOR}</span></div>', unsafe_allow_html=True)
    if entrou:
        caixa.empty()           # tira a tela de login ANTES de montar o painel (sem sobras na tela)
        st.rerun()
