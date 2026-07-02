"""
core.leitura — Leitura de bases SurveyMonkey (cabeçalho em 2 linhas).

set_header() combina a linha 0 (pergunta) com a linha 1 (opção/metadado do
SurveyMonkey) e devolve, além do DataFrame, dois mapas usados na detecção:

  tipos_sm — {coluna: "RU"|"RM"|"ABERTA"}  tipo derivado da linha 1
  q0_map   — {coluna: texto original da linha 0} chave confiável de
             agrupamento: todas as opções de uma mesma pergunta RM
             compartilham o mesmo texto (forward-fill) da linha 0.
"""

from __future__ import annotations

import re
from io import BytesIO

import pandas as pd

# Sufixos de metadado do SurveyMonkey removidos do nome combinado
_SUFIXOS_SM = re.compile(r"\s*(Response$|Open-Ended Response$|NA$)\s*$")
_COLCHETES = re.compile(r"\s*\[.*?\]")


def _forward_fill_linha0(row0: pd.Series) -> list[str]:
    filled: list[str] = []
    last = ""
    for v in row0:
        if pd.notna(v) and str(v).strip() not in ("", "nan"):
            last = str(v).strip()
        filled.append(last)
    return filled


def deduplicar_nomes(cols: list[str]) -> list[str]:
    """
    Torna os nomes únicos com sufixo ".N", à prova de colisão: se "X.1" já
    existir na base, incrementa até encontrar um nome livre.
    """
    seen: dict[str, int] = {}
    usados: set[str] = set()
    unicos: list[str] = []
    for c in cols:
        novo = c
        while novo in usados:
            seen[c] = seen.get(c, 0) + 1
            novo = f"{c}.{seen[c]}"
        usados.add(novo)
        unicos.append(novo)
    return unicos


def set_header(
    df_raw: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    """
    Combina linha 0 + linha 1 do export SurveyMonkey em nomes de coluna.

    Retorna (df, tipos_sm, q0_map). Os dados começam na linha 2.
    """
    row0, row1 = df_raw.iloc[0], df_raw.iloc[1]
    q0_filled = _forward_fill_linha0(row0)

    cols: list[str] = []
    raw_row1: list[str] = []
    for q, r in zip(q0_filled, row1):
        r_str = str(r).strip() if pd.notna(r) else ""
        raw_row1.append(r_str)
        combined = _SUFIXOS_SM.sub("", q + r_str)
        combined = _COLCHETES.sub("", combined)
        cols.append(combined.strip())

    df = df_raw.iloc[2:].copy().reset_index(drop=True)
    unique_cols = deduplicar_nomes(cols)
    df.columns = unique_cols

    tipos_sm: dict[str, str] = {}
    q0_map: dict[str, str] = {}
    for col_name, r_str, q0_text in zip(unique_cols, raw_row1, q0_filled):
        if r_str == "Response":
            tipos_sm[col_name] = "RU"
        elif r_str == "Open-Ended Response" or r_str.endswith(":"):
            tipos_sm[col_name] = "ABERTA"
        else:
            tipos_sm[col_name] = "RM"
        q0_map[col_name] = q0_text.strip()

    return df, tipos_sm, q0_map


def carregar_base_com_tipos(
    caminho: str,
) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    """Lê a primeira aba de um .xlsx e aplica set_header."""
    xl = pd.ExcelFile(caminho)
    df_raw = pd.read_excel(caminho, header=None, sheet_name=xl.sheet_names[0])
    return set_header(df_raw)


def carregar_base(caminho: str) -> pd.DataFrame:
    """Compatibilidade retroativa — retorna só o DataFrame."""
    df, _, _ = carregar_base_com_tipos(caminho)
    return df


def ler_base_upload(
    nome: str, dados: bytes, cabecalho_duas_linhas: bool = True
) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    """
    Lê uma base enviada por upload (.xlsx ou .csv), com colunas únicas.

    Com cabecalho_duas_linhas=False, a linha 0 vira o cabeçalho e os nomes
    são deduplicados; tipos_sm e q0_map voltam vazios.
    """
    bio = BytesIO(dados)
    if nome.lower().endswith(".csv"):
        raw = pd.read_csv(bio, header=None, dtype=object)
    else:
        raw = pd.read_excel(bio, header=None, sheet_name=0)

    if cabecalho_duas_linhas:
        return set_header(raw)

    df = raw.iloc[1:].reset_index(drop=True)
    df.columns = deduplicar_nomes([str(c) for c in raw.iloc[0]])
    return df, {}, {}


def serie(df: pd.DataFrame, nome: str) -> pd.Series:
    """Sempre retorna uma pd.Series, mesmo que a coluna esteja duplicada."""
    resultado = df[nome]
    if isinstance(resultado, pd.DataFrame):
        return resultado.iloc[:, 0]
    return resultado


def colunas(df: pd.DataFrame, nomes: list) -> pd.DataFrame:
    """DataFrame com as colunas pedidas, desduplicando cada uma."""
    partes = [serie(df, n).rename(n) for n in nomes]
    return pd.concat(partes, axis=1)


def sanitizar_para_exportacao(df: pd.DataFrame) -> pd.DataFrame:
    """
    Prepara um DataFrame para exportação: achata MultiIndex, deduplica
    nomes de coluna e materializa colunas duplicadas em Series simples.
    """
    clean = df.copy()
    if isinstance(clean.columns, pd.MultiIndex):
        clean.columns = [
            "_".join(str(c) for c in col).strip("_") for col in clean.columns
        ]
    seen: dict[str, int] = {}
    cols: list[str] = []
    for col in clean.columns:
        nome = str(col)
        if nome in seen:
            seen[nome] += 1
            cols.append(f"{nome}_{seen[nome]}")
        else:
            seen[nome] = 0
            cols.append(nome)
    clean.columns = cols
    for col in clean.columns:
        if isinstance(clean[col], pd.DataFrame):
            clean[col] = clean[col].iloc[:, 0]
        try:
            clean[col] = clean[col].astype(object)
        except Exception:
            pass
    return clean
