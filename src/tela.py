"""Celular, tablet, computador e TV: detecta o aparelho, define tamanhos e o CSS de cada um."""
import re

MODOS = ["Automática", "Celular", "Tablet", "Computador", "TV"]
# fonte e alturas (px) usadas nos gráficos, no mapa e na tabela
TAMANHOS = {
    "Celular": dict(fonte=11, graf=340, mapa=460, tabela=420, por_linha=1),
    "Tablet": dict(fonte=12, graf=380, mapa=560, tabela=500, por_linha=2),
    "Computador": dict(fonte=12, graf=400, mapa=620, tabela=560, por_linha=2),
    "TV": dict(fonte=17, graf=540, mapa=800, tabela=720, por_linha=3),
}
_RE_TV = re.compile(r"smart-?tv|tizen|web0s|webos|hbbtv|appletv|bravia|crkey|googletv|android tv|roku|viera|netcast|\baft[a-z]+\b")


def detectar_por_user_agent(ua: str) -> str:
    u = (ua or "").lower()
    if _RE_TV.search(u):
        return "TV"
    if "ipad" in u or ("android" in u and "mobile" not in u):
        return "Tablet"
    if re.search(r"iphone|ipod|mobile|windows phone", u):
        return "Celular"
    return "Computador"


def modo_atual(escolha: str) -> str:
    """Se a escolha for 'Automática', descobre pelo aparelho que abriu a página."""
    if escolha in TAMANHOS:
        return escolha
    try:
        import streamlit as st
        return detectar_por_user_agent(st.context.headers.get("User-Agent", ""))
    except Exception:
        return "Computador"


_CELULAR = """.block-container{padding:3.4rem .7rem 3rem !important}
.kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr)) !important;gap:.6rem}
.kpi{padding:10px 12px}.kpi b{font-size:1.5rem}.kpi span{font-size:.8rem}
.kn-aviso{left:12px;right:12px;top:56px;max-width:none}
[data-testid="stForm"]{padding:18px 14px}"""
_TABLET = """.block-container{padding:3.4rem 1.2rem 3rem !important}
.kpi-grid{grid-template-columns:repeat(3,minmax(0,1fr)) !important}"""
_TV = """html{font-size:125% !important}
.block-container{max-width:none !important;padding:3rem 3rem 3rem !important}
.kpi b{font-size:2.8rem}.kpi span{font-size:1.05rem}"""


def css_global() -> str:
    """CSS de sempre + regras que se ajustam sozinhas ao tamanho da janela."""
    return f"""<style>
[data-testid="stAppDeployButton"],[data-testid="stDeployButton"],.stDeployButton{{display:none !important}}
[data-testid="InputInstructions"]{{display:none !important}}
.kpi-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.8rem;margin:.4rem 0 1rem}}
.kpi{{background:rgba(128,140,155,.12);border:1px solid rgba(128,140,155,.30);border-left:6px solid;
border-radius:10px;padding:14px 18px}}
.kpi span{{display:block;opacity:.75;font-size:.9rem}}
.kpi b{{display:block;font-size:2rem;line-height:1.25;overflow-wrap:anywhere}}
[data-testid="stSidebar"] img{{border-radius:12px}}
[data-testid="stHeading"]{{margin-top:1rem}}
[data-testid="stSidebar"] [role="radiogroup"] label p{{font-size:1.02rem;font-weight:600}}
.kn-credito{{text-align:center;font-size:.72rem;opacity:.5;margin-top:2.5rem}}
.kn-aviso{{position:fixed;top:64px;right:24px;z-index:99999;max-width:360px;background:#0B2433;color:#EEF6F9;
border:1px solid #1b6b7d;border-left:6px solid #FF6B1A;border-radius:10px;padding:12px 18px;
box-shadow:0 6px 24px rgba(0,0,0,.45);pointer-events:none;animation:kn-aviso 4s ease forwards}}
.kn-aviso b{{display:block;font-size:1rem}}
.kn-aviso span{{display:block;font-size:.88rem;opacity:.85;margin-bottom:8px}}
@keyframes kn-aviso{{0%{{opacity:0;transform:translateY(-8px)}}6%{{opacity:1;transform:none}}
92%{{opacity:1}}100%{{opacity:0;visibility:hidden}}}}
@media (pointer:coarse){{button,[role="radio"],[data-baseweb="select"]{{min-height:44px}}}}
@media (max-width:640px){{{_CELULAR}}}
@media (min-width:641px) and (max-width:1100px){{{_TABLET}}}
@media (min-width:2200px){{{_TV}}}
</style>"""


def css_modo(modo: str) -> str:
    """Regras que valem sempre quando o modo foi escolhido à mão (ou detectado pelo aparelho)."""
    regras = {"Celular": _CELULAR, "Tablet": _TABLET, "TV": _TV}.get(modo)
    return f"<style>{regras}</style>" if regras else ""
