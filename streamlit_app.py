"""
streamlit_app.py — Entrada do app (deploy Streamlit Cloud).

Codificador IFec: Pipeline completo, Codificador com IA e Tabulação
automática. A lógica de negócio vive no pacote core/; as telas em ui/.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="Codificador IFec",
    page_icon="logo_ifec.png",
    layout="wide",
    initial_sidebar_state="expanded",
)

import core  # noqa: E402,F401  (carrega .env)
from ui import theme  # noqa: E402

theme.aplicar_tema()

_VIEWS = {
    "pipeline": ("Pipeline completo",
                 "Da base bruta do SurveyMonkey à base final e tabulação — "
                 "limpeza, codificação e merge automáticos"),
    "codificador": ("Codificador", "Codificação de pesquisas com IA"),
    "tabulador": ("Tabulação automática",
                  "Gera Excel e PowerPoint da base"),
    "conhecimento": ("Base de conhecimento",
                     "Envie codificações validadas para a IA usar como referência"),
}


def _botao_nav(label: str, view: str) -> None:
    ativo = st.session_state["active_view"] == view
    if ativo:
        # Item ativo: chip estático navy com filete dourado (não clicável)
        st.markdown(
            f'<div class="ifec-nav-ativo">{label}</div>',
            unsafe_allow_html=True,
        )
    elif st.button(label, key=f"nav_{view}"):
        st.session_state["active_view"] = view
        st.rerun()


def _botao_config(view: str) -> None:
    """Ícone de engrenagem no rodapé do menu — telas de configuração, fora
    do fluxo principal de trabalho (Pipeline/Codificador/Tabulação)."""
    ativo = st.session_state["active_view"] == view
    with st.container(key="sb_config"):
        if ativo:
            st.markdown('<div class="ifec-nav-config-ativo">⚙️</div>',
                        unsafe_allow_html=True)
        elif st.button("⚙️", key=f"nav_{view}", help="Base de conhecimento"):
            st.session_state["active_view"] = view
            st.rerun()


def main() -> None:
    api_ok = theme.api_configurada()

    if "active_view" not in st.session_state:
        st.session_state["active_view"] = "codificador"

    with st.sidebar:
        try:
            st.image("logo_ifec_header.png", use_container_width=True)
        except Exception:
            st.markdown("### IFec RJ")

        st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)

        _botao_nav("Pipeline completo", "pipeline")
        _botao_nav("Codificador", "codificador")
        _botao_nav("Tabulação automática", "tabulador")

        st.markdown("<div style='flex:1; min-height: 6rem;'></div>",
                    unsafe_allow_html=True)

        col_status, col_config = st.columns([4, 1], vertical_alignment="center")
        with col_status:
            st.caption("API: configurada" if api_ok else "API: não configurada")
        with col_config:
            _botao_config("conhecimento")

    view = st.session_state["active_view"]
    titulo, subtitulo = _VIEWS[view]
    theme.titulo_pagina(titulo, subtitulo)

    if view == "pipeline":
        from ui.pipeline import render_pipeline
        render_pipeline()
    elif view == "codificador":
        from ui.codificador import render_codificador
        render_codificador(api_ok=api_ok)
    elif view == "conhecimento":
        from ui.conhecimento import render_conhecimento
        render_conhecimento()
    else:
        from ui.tabulacao import render_tabulador
        render_tabulador()


if __name__ == "__main__":
    main()
