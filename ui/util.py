"""
ui.util — Helpers compartilhados pelas telas (session state, IO, exportação).
"""

from __future__ import annotations

import tempfile
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st

from core.leitura import sanitizar_para_exportacao


def sg(key, default=None):
    return st.session_state.get(key, default)


def ss(key, value):
    st.session_state[key] = value


def limpar_prefixo(prefixo: str) -> None:
    for k in list(st.session_state.keys()):
        if k.startswith(prefixo):
            st.session_state.pop(k, None)


@st.cache_resource(show_spinner=False)
def get_codificador():
    from core.codificacao import CodificadorIA
    return CodificadorIA()


@st.cache_resource(show_spinner=False)
def get_conhecimento():
    from core.conhecimento import BaseConhecimento
    return BaseConhecimento()


@st.cache_data(show_spinner=False)
def ler_arquivo_abas(nome: str, dados: bytes) -> dict[str, pd.DataFrame]:
    """Lê um upload como dict {aba: DataFrame} (CSV vira aba única)."""
    bio = BytesIO(dados)
    if nome.lower().endswith(".csv"):
        return {"Planilha": pd.read_csv(bio)}
    xl = pd.ExcelFile(bio)
    return {sheet: xl.parse(sheet) for sheet in xl.sheet_names}


@st.cache_data(show_spinner=False)
def ler_base_tabulacao(nome: str, dados: bytes, duas_linhas: bool):
    """Lê a base para tabulação. Retorna (df, tipos_sm, q0_map)."""
    from core.leitura import ler_base_upload

    bio = BytesIO(dados)
    if nome.lower().endswith(".csv") and not duas_linhas:
        return pd.read_csv(bio), {}, {}
    if not duas_linhas:
        return pd.read_excel(bio, sheet_name=0), {}, {}
    return ler_base_upload(nome, dados, True)


def para_excel(sheets: dict[str, pd.DataFrame]) -> bytes:
    out = BytesIO()
    with pd.ExcelWriter(out, engine="xlsxwriter") as writer:
        for sheet_name, df in sheets.items():
            safe = str(sheet_name)[:31] or "Planilha"
            df.to_excel(writer, sheet_name=safe, index=False)
    return out.getvalue()


def gerar_excel_tabulacao(df: pd.DataFrame, perguntas: list[dict], titulo: str,
                          aberturas_cols: list[str] | None = None,
                          filtro_cols: list[str] | None = None,
                          periodo: str | None = None) -> bytes:
    from core.excel import exportar_excel

    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        path = tmp.name
    df_clean = sanitizar_para_exportacao(df)
    try:
        exportar_excel(
            df_clean, perguntas, saida=path,
            titulo=titulo or "Pesquisa IFec RJ",
            total_respostas=len(df_clean),
            aberturas_cols=aberturas_cols or None,
            filtro_cols=filtro_cols or None,
            periodo=periodo or None,
        )
        return Path(path).read_bytes()
    finally:
        Path(path).unlink(missing_ok=True)


def gerar_ppt_tabulacao(df: pd.DataFrame, perguntas: list[dict], titulo: str,
                        subtitulo: str = "", periodo: str = "") -> bytes:
    from core.ppt import gerar_ppt

    with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as tmp:
        path = tmp.name
    try:
        gerar_ppt(
            sanitizar_para_exportacao(df), perguntas, saida=path,
            titulo=titulo or "Pesquisa IFec RJ",
            subtitulo=subtitulo or "", periodo=periodo or "",
        )
        return Path(path).read_bytes()
    finally:
        Path(path).unlink(missing_ok=True)


def parse_lista(raw: str) -> list[str]:
    """Converte texto separado por vírgula/linha em lista sem duplicatas."""
    items: list[str] = []
    for part in raw.replace("\n", ",").split(","):
        val = part.strip()
        if val and val not in items:
            items.append(val)
    return items
