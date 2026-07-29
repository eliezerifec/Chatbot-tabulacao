"""
ui.theme — Identidade visual IFec (paleta, tipografia, CSS e componentes).

Direção: "papel de tabulação". Fundo claro com grade pontilhada sutil,
cards brancos nítidos, navy IFec como cor primária e o dourado do template
Sesc/IFec como único acento. Códigos de etapa e métricas em monoespaçada —
o vocabulário das tabelas (P01, contagens) aplicado à interface.
"""

from __future__ import annotations

import os

import streamlit as st

# Paleta IFec
NAVY = "#1e3a8a"          # primário (identidade)
NAVY_HOVER = "#1d4ed8"
NAVY_INK = "#16224e"      # texto de título
DOURADO = "#ED9B0F"       # acento — mesmo dourado do template PPT Sesc/IFec
PAPEL = "#f4f6fa"         # fundo
CARTAO = "#ffffff"
BORDA = "#dfe5f0"
TEXTO = "#1c2743"
TEXTO_SUAVE = "#5b6478"

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@100,400..800;125,700..800&family=IBM+Plex+Mono:wght@400;500;600&display=swap');

/* ---------- Fundo: papel de tabulação (grade pontilhada sutil) ---------- */
.stApp {
    background-color: #f4f6fa;
    background-image: radial-gradient(circle, rgba(30,58,138,0.07) 1px, transparent 1px);
    background-size: 22px 22px;
}
.block-container {
    padding-top: 1.4rem;
    padding-bottom: 3rem;
    max-width: 1100px;
}
header[data-testid="stHeader"] { background: transparent; }

/* ---------- Tipografia ---------- */
h1, h2, h3,
.ifec-page-title, .ifec-section-title {
    font-family: 'Archivo', 'Source Sans Pro', sans-serif !important;
}
code, .ifec-mono {
    font-family: 'IBM Plex Mono', ui-monospace, monospace;
}

/* ---------- Sidebar: cartão branco lateral ---------- */
[data-testid="stSidebar"] > div:first-child {
    background: #ffffff;
    border-right: 1px solid #dfe5f0;
    border-radius: 0 20px 20px 0;
    box-shadow: 6px 0 24px rgba(30,58,138,0.06);
    padding-top: 1.2rem;
}
[data-testid="stSidebar"] * { color: #1c2743; }
[data-testid="stSidebar"] .stButton button {
    width: 100%;
    background: transparent;
    color: #1c2743;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 0.55rem 0.9rem;
    font-weight: 700;
    font-size: 0.78rem;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    text-align: left;
    transition: background 0.15s ease, border-color 0.15s ease;
}
[data-testid="stSidebar"] .stButton button:hover {
    background: #eef2fb;
    border-color: #dfe5f0;
    color: #1e3a8a;
}
[data-testid="stSidebar"] .stButton button:focus-visible {
    outline: 2px solid #1e3a8a;
    outline-offset: 2px;
}

/* Item de menu ativo: navy com filete dourado à esquerda */
.ifec-nav-ativo {
    background: #1e3a8a;
    color: #ffffff !important;
    border-left: 4px solid #ED9B0F;
    border-radius: 12px;
    padding: 0.55rem 0.9rem;
    font-weight: 700;
    font-size: 0.78rem;
    letter-spacing: 0.07em;
    text-transform: uppercase;
}

/* ---------- Cards (st.container(border=True) estilizado) ---------- */
[data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"] {
    background: #ffffff;
    border: 1px solid #dfe5f0;
    border-radius: 18px;
    padding: 1.4rem 1.6rem;
    box-shadow: 0 1px 2px rgba(22,34,78,0.05), 0 10px 28px rgba(30,58,138,0.07);
    margin-bottom: 0.6rem;
}
/* Card aninhado (inner): tonalidade de papel, sem sombra */
[data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"]
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #f7f9fd;
    border: 1px solid #e6ebf5;
    border-radius: 14px;
    box-shadow: none;
    padding: 1rem 1.2rem;
}

/* ---------- Títulos ---------- */
.ifec-page-title {
    font-size: 1.65rem;
    font-weight: 800;
    letter-spacing: -0.01em;
    color: #16224e;
    margin: 0.2rem 0 0.15rem 0;
}
.ifec-page-title::after {
    content: "";
    display: block;
    width: 2.6rem;
    height: 3px;
    border-radius: 2px;
    background: #ED9B0F;
    margin-top: 0.45rem;
}
.ifec-page-sub { color: #5b6478; margin: 0.5rem 0 1.2rem 0; }

.ifec-section-title {
    text-align: center;
    font-size: 1.22rem;
    font-weight: 800;
    letter-spacing: -0.005em;
    color: #16224e;
    margin: 0 0 0.3rem 0;
}
.ifec-section-sub {
    text-align: center;
    color: #5b6478;
    font-size: 0.94rem;
    margin: 0 0 1.2rem 0;
}

/* ---------- Assinatura: etapas como códigos de questionário ---------- */
.ifec-steps {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 0.55rem;
    margin: 0.3rem 0 1.4rem 0;
    flex-wrap: wrap;
}
.ifec-step-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-family: 'IBM Plex Mono', ui-monospace, monospace;
    font-size: 0.74rem;
    font-weight: 500;
    letter-spacing: 0.02em;
    color: #5b6478;
    background: #ffffff;
    border: 1px solid #dfe5f0;
    border-radius: 999px;
    padding: 0.3rem 0.85rem 0.3rem 0.55rem;
    white-space: nowrap;
}
.ifec-step-chip .n {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 1.35rem;
    height: 1.35rem;
    border-radius: 999px;
    font-weight: 600;
    font-size: 0.68rem;
    background: #eef2fb;
    color: #1e3a8a;
}
.ifec-step-chip.active {
    background: #1e3a8a;
    border-color: #1e3a8a;
    color: #ffffff;
}
.ifec-step-chip.active .n { background: rgba(255,255,255,0.16); color: #ffffff; }
.ifec-step-chip.done { color: #1c2743; }
.ifec-step-chip.done .n { background: #fdf3e0; color: #b97a06; }
.ifec-step-rule {
    width: 1.2rem;
    height: 1px;
    background: #c8d2e6;
    flex: 0 0 auto;
}

/* Botão de configuração (ícone de engrenagem) no rodapé do menu lateral */
.st-key-sb_config .stButton button {
    width: 2.3rem;
    height: 2.3rem;
    padding: 0;
    margin-left: auto;
    border-radius: 999px;
    background: transparent;
    border: 1px solid #dfe5f0;
    font-size: 1rem;
    font-weight: 400;
    text-transform: none;
    letter-spacing: 0;
    display: flex;
    align-items: center;
    justify-content: center;
}
.st-key-sb_config .stButton button:hover {
    background: #eef2fb;
    border-color: #1e3a8a;
}
.ifec-nav-config-ativo {
    width: 2.3rem;
    height: 2.3rem;
    margin-left: auto;
    border-radius: 999px;
    background: #1e3a8a;
    border-left: 3px solid #ED9B0F;
    color: #ffffff;
    font-size: 1rem;
    display: flex;
    align-items: center;
    justify-content: center;
}

/* Badge "Pergunta X de Y" */
.ifec-pill {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.4rem;
    font-family: 'IBM Plex Mono', ui-monospace, monospace;
    font-size: 0.82rem;
    background: #f7f9fd;
    border: 1px solid #dfe5f0;
    border-radius: 999px;
    padding: 0.55rem 1.4rem;
    font-weight: 600;
    color: #16224e;
    margin: 0.4rem 0 1rem 0;
}

/* ---------- Métricas em mono ---------- */
[data-testid="stMetricValue"] {
    font-family: 'IBM Plex Mono', ui-monospace, monospace;
    color: #1e3a8a;
    font-weight: 600;
}
[data-testid="stMetricLabel"] {
    color: #5b6478;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    font-size: 0.72rem;
}

/* ---------- Inputs ---------- */
.stTextInput input,
.stSelectbox div[data-baseweb="select"] > div,
.stMultiSelect div[data-baseweb="select"] > div {
    background: #ffffff !important;
    border-radius: 12px !important;
    border: 1px solid #cdd6e6 !important;
}
.stTextArea textarea {
    background: #ffffff !important;
    border-radius: 12px !important;
    border: 1px solid #cdd6e6 !important;
}
.stTextInput input:focus,
.stTextArea textarea:focus {
    border-color: #1e3a8a !important;
    box-shadow: 0 0 0 2px rgba(30,58,138,0.15) !important;
}

/* File uploader: dropzone tracejada */
[data-testid="stFileUploader"] section {
    background: #f7f9fd;
    border-radius: 14px;
    border: 2px dashed #b9c6e0;
    padding: 1.8rem 1rem;
    transition: border-color 0.15s ease;
}
[data-testid="stFileUploader"] section:hover { border-color: #1e3a8a; }

/* ---------- Botões ---------- */
.stButton button[kind="primary"],
.stDownloadButton button {
    background: #1e3a8a !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 12px !important;
    padding: 0.55rem 1.6rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.03em;
    box-shadow: 0 2px 8px rgba(30,58,138,0.25);
    transition: background 0.15s ease, box-shadow 0.15s ease;
}
.stButton button[kind="primary"]:hover,
.stDownloadButton button:hover {
    background: #1d4ed8 !important;
    color: #ffffff !important;
    box-shadow: 0 4px 14px rgba(29,78,216,0.3);
}
[data-testid="stMain"] .stButton button[kind="secondary"] {
    background: #ffffff;
    border: 1px solid #cdd6e6;
    border-radius: 12px;
    color: #1c2743;
}
[data-testid="stMain"] .stButton button[kind="secondary"]:hover {
    border-color: #1e3a8a;
    color: #1e3a8a;
}
.stButton button:focus-visible,
.stDownloadButton button:focus-visible {
    outline: 2px solid #ED9B0F;
    outline-offset: 2px;
}

/* ---------- Expanders e tabelas ---------- */
[data-testid="stExpander"] details {
    background: #ffffff;
    border: 1px solid #dfe5f0 !important;
    border-radius: 14px !important;
    box-shadow: 0 1px 2px rgba(22,34,78,0.04);
}
[data-testid="stDataFrame"] {
    border: 1px solid #dfe5f0;
    border-radius: 12px;
    overflow: hidden;
}

/* Barra de progresso navy */
.stProgress > div > div > div > div { background-color: #1e3a8a; }

/* ---------- Movimento reduzido ---------- */
@media (prefers-reduced-motion: reduce) {
    * { transition: none !important; animation: none !important; }
}
</style>
"""


# Pilha de containers abertos no run atual (resetada a cada rerun)
_cards_abertos: list = []


def aplicar_tema() -> None:
    """Injeta o CSS da identidade IFec na página."""
    _cards_abertos.clear()
    st.markdown(_CSS, unsafe_allow_html=True)


def card_abrir() -> None:
    """
    Abre um card real: um st.container(border=True) que de fato envolve os
    elementos seguintes (o antigo <div> via markdown era fechado pelo
    Streamlit e virava uma caixa vazia).
    """
    c = st.container(border=True)
    c.__enter__()
    _cards_abertos.append(c)


def card_fechar() -> None:
    if _cards_abertos:
        _cards_abertos.pop().__exit__(None, None, None)


def titulo_secao(titulo: str, subtitulo: str = "") -> None:
    st.markdown(f'<p class="ifec-section-title">{titulo}</p>', unsafe_allow_html=True)
    if subtitulo:
        st.markdown(f'<p class="ifec-section-sub">{subtitulo}</p>',
                    unsafe_allow_html=True)


def titulo_pagina(titulo: str, subtitulo: str = "") -> None:
    st.markdown(f'<p class="ifec-page-title">{titulo}</p>', unsafe_allow_html=True)
    if subtitulo:
        st.markdown(f'<p class="ifec-page-sub">{subtitulo}</p>', unsafe_allow_html=True)


def indicador_etapas(atual: int, total: int = 4,
                     labels: list[str] | None = None) -> None:
    """
    Etapas como chips numerados no estilo código de questionário:
    01 concluída (check dourado) → 02 ativa (navy) → 03 pendente.
    """
    partes: list[str] = []
    for i in range(1, total + 1):
        if i < atual:
            cls, n = "done", "✓"
        elif i == atual:
            cls, n = "active", f"{i:02d}"
        else:
            cls, n = "", f"{i:02d}"
        rotulo = labels[i - 1] if labels else f"Etapa {i}"
        partes.append(
            f'<span class="ifec-step-chip {cls}">'
            f'<span class="n">{n}</span>{rotulo}</span>'
        )
        if i < total:
            partes.append('<span class="ifec-step-rule"></span>')
    st.markdown(f'<div class="ifec-steps">{"".join(partes)}</div>',
                unsafe_allow_html=True)


def pill(texto: str) -> None:
    st.markdown(f'<div class="ifec-pill">{texto}</div>', unsafe_allow_html=True)


def api_configurada() -> bool:
    """Verifica a chave OpenAI (env ou Secrets do Streamlit)."""
    if os.getenv("OPENAI_API_KEY"):
        return True
    try:
        key = st.secrets.get("OPENAI_API_KEY", "")
    except Exception:
        key = ""
    if key:
        os.environ["OPENAI_API_KEY"] = key
        return True
    return False
