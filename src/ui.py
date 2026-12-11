"""Ajuda a falar com versões diferentes do Streamlit sem gerar avisos de 'descontinuado'."""
import inspect

import streamlit as st

from .formato import brl, brl_curto, num  # noqa: F401  (usados pelas páginas)


def _params(fn) -> set:
    try:
        return set(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        return set()


def largura(fn) -> dict:
    """Largura total do elemento, no nome de argumento que a sua versão do Streamlit aceita."""
    p = _params(fn)
    if "width" in p:
        return {"width": "stretch"}
    return {"use_container_width": True} if "use_container_width" in p else {}


def plotly(fig, key: str, config: dict | None = None) -> None:
    """st.plotly_chart usando só argumentos que a versão instalada reconhece (qualquer outro
    cairia em **kwargs e geraria o aviso 'keyword arguments have been deprecated')."""
    p = _params(st.plotly_chart)
    kw = dict(largura(st.plotly_chart), key=key)
    if "theme" in p:
        kw["theme"] = None
    if config and "config" in p:
        kw["config"] = config
    st.plotly_chart(fig, **kw)


_JS_SEM_TRADUCAO = """(function () {
  var doc = (window.parent && window.parent !== window) ? window.parent.document : document;
  var html = doc.documentElement;
  html.setAttribute('lang', 'pt-BR');
  html.setAttribute('translate', 'no');
  if (!doc.querySelector('meta[name="google"]')) {
    var m = doc.createElement('meta'); m.name = 'google'; m.content = 'notranslate'; doc.head.appendChild(m);
  }
})();"""


def sem_traducao() -> None:
    """Avisa o navegador que a página já está em português e NÃO deve ser traduzida.
    A tradução automática do Chrome troca os textos da página por baixo do Streamlit e causa o erro
    'NotFoundError: removeChild' quando algo na tela muda."""
    if st.session_state.get("_sem_traducao"):
        return
    st.session_state["_sem_traducao"] = True
    try:
        if "unsafe_allow_javascript" in _params(st.html):
            st.html(f"<script>{_JS_SEM_TRADUCAO}</script>", unsafe_allow_javascript=True)
        else:
            import streamlit.components.v1 as components
            components.html(f"<script>{_JS_SEM_TRADUCAO}</script>", height=0)
    except Exception:
        pass


def cartoes(itens) -> None:
    """Cartões (nome, valor, cor) numa grade que quebra linha sozinha: 2 por linha no celular, 5 na TV."""
    from . import tema
    st.markdown(tema.cartoes_html(itens), unsafe_allow_html=True)


def executar_js(codigo: str, chave: str = "") -> None:
    """Roda um trecho de JavaScript na página (usado para a notificação do navegador). Nunca derruba o painel."""
    try:
        if "unsafe_allow_javascript" in _params(st.html):
            st.html(f"<script>{codigo}</script>", unsafe_allow_javascript=True)
        else:
            import streamlit.components.v1 as components
            components.html(f"<script>{codigo}</script>", height=0)
    except Exception:
        pass
