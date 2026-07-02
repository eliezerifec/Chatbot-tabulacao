"""
core.tabela — Tabulação das perguntas detectadas.

Cada função tabular_* retorna um DataFrame com colunas:
  [" ", "Total", "%", "is_sub"]  (+ "is_sep" para NPS/GRID)

is_sub=True → linha em itálico recuado (sub-item codificado de "Outro")
is_sep=True → linha separadora entre blocos (NPS)
"""

from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from core.leitura import colunas, serie
from core.perguntas import PAD_OUTRO_VAL, limpar_rotulo_opcao

_VAZIOS = ["", "-", "nan"]

_RE_NENHUM = re.compile(r"não tenho|nao tenho|sem condição", re.I)
_RE_ACIMA = re.compile(r"acima|mais de", re.I)
_RE_NUM = re.compile(r"[\d.,]+")
_RE_FAIXA = re.compile(r"R\$|salário|salario|mínimo|minimo", re.I)

# Ordem fixa Sim/Não/Talvez (padrão IFec)
_ORDEM_SIM_NAO = ["sim", "nao", "talvez"]


def _norm_lbl(lbl: str) -> str:
    s = unicodedata.normalize("NFKD", str(lbl))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s.strip().casefold()


def ordem_fixa(labels: list[str]) -> list[str] | None:
    """
    Ordenações fixas do padrão IFec:
      - Sim/Não/Talvez → sempre nessa ordem;
      - escala numérica até 5 (ex.: 1–5) → decrescente (5 → 1).
    Retorna None quando os labels não formam nenhum dos padrões.
    """
    if not labels:
        return None

    norm = [_norm_lbl(l) for l in labels]
    if set(norm) <= set(_ORDEM_SIM_NAO):
        por_norm = dict(zip(norm, labels))
        return [por_norm[n] for n in _ORDEM_SIM_NAO if n in por_norm]

    try:
        valores = [float(str(l).replace(",", ".")) for l in labels]
    except (TypeError, ValueError):
        return None
    if all(0 <= v <= 5 for v in valores):
        return [l for _, l in sorted(zip(valores, labels), reverse=True)]
    return None


def auto_ordenar(labels: list[str]) -> list[str]:
    """
    Ordena labels de faixas de preço/salário pelo valor inicial.
    Retorna a lista original se não reconhecer o padrão.
    """
    def _key(lbl: str):
        if _RE_NENHUM.search(lbl):
            return -1.0
        nums = _RE_NUM.findall(lbl.replace(".", "").replace(",", "."))
        if not nums:
            return float("inf")
        val = float(nums[0])
        if _RE_ACIMA.search(lbl):
            val += 1e9  # "acima de" vai para o final
        return val

    try:
        ordenados = sorted(labels, key=_key)
        tem_faixa = any(_RE_FAIXA.search(l) for l in labels)
        return ordenados if tem_faixa else labels
    except Exception:
        return labels


def _limpar_serie(s: pd.Series) -> pd.Series:
    """Remove valores vazios/placeholder de uma Series de respostas."""
    s = s.dropna().astype(str)
    return s[~s.str.strip().isin(_VAZIOS)]


def tabular_ru_rm(df: pd.DataFrame, pergunta: dict) -> pd.DataFrame:
    cols_p = pergunta["colunas"]
    cols_o = pergunta.get("cols_outros", [])
    col_cod = pergunta.get("col_cod")

    # ── Opções fechadas ──────────────────────────────────────────────────────
    df_long = colunas(df, cols_p).stack().reset_index(drop=True).to_frame(name=" ")
    df_long[" "] = df_long[" "].astype(str).str.strip()
    df_long = df_long[
        df_long[" "].notna()
        & ~df_long[" "].isin(_VAZIOS)
        & ~df_long[" "].str.startswith("NÃO SE APLICA")
        & ~df_long[" "].str.match(PAD_OUTRO_VAL)
        & ~df_long[" "].str.strip().str.lower().isin(["outro", "outra"])
        & ~df_long[" "].str.lower().str.contains(
            r"não soube avaliar|nao soube avaliar", regex=True
        )
    ]

    # Higiene de rótulos: "(ENCERRE)", "(AGRADEÇA E ENCERRE...)", "Não. Por quê?"
    df_long[" "] = df_long[" "].map(limpar_rotulo_opcao)
    df_long = df_long[df_long[" "] != ""]

    freq = df_long[" "].value_counts().reset_index()
    freq.columns = [" ", "Total"]
    freq["is_sub"] = False

    # ── Contagem de "Outro" ──────────────────────────────────────────────────
    n_outro = 0
    if cols_o:
        n_outro = int(
            colunas(df, cols_o)
            .apply(
                lambda col: col.notna()
                & ~col.astype(str).str.strip().isin(_VAZIOS),
                axis=0,
            )
            .any(axis=1)
            .sum()
        )
    elif col_cod and col_cod in df.columns:
        s_outro = serie(df, col_cod)
        n_outro = int(
            (s_outro.notna() & ~s_outro.astype(str).str.strip().isin(_VAZIOS)).sum()
        )

    # ── Sub-itens codificados ────────────────────────────────────────────────
    sub_df = pd.DataFrame(columns=[" ", "Total", "is_sub"])
    if col_cod and col_cod in df.columns:
        serie_cod = _limpar_serie(serie(df, col_cod))
        if len(serie_cod) > 0:
            if not cols_o:
                n_outro = len(serie_cod)
            expandido = serie_cod.str.split(", ").explode().str.strip()
            expandido = expandido[expandido != ""]
            sf = expandido.value_counts().reset_index()
            sf.columns = [" ", "Total"]
            sf["is_sub"] = True
            sub_df = sf

    # ── Ordenação das opções principais ──────────────────────────────────────
    ordem_manual = [
        str(o).strip()
        for o in (pergunta.get("ordem") or [])
        if str(o).strip() and str(o).strip().lower() != "outro"
    ]
    main_lbls = list(freq[" "])
    ref = ordem_manual or ordem_fixa(main_lbls) or auto_ordenar(main_lbls)
    if ref != main_lbls:
        ordered = [freq[freq[" "] == lbl] for lbl in ref if lbl in main_lbls]
        remaining = freq[~freq[" "].isin(set(ref))]
        freq = pd.concat(ordered + [remaining], ignore_index=True)

    # ── "Outro" + sub-itens abaixo (ou ocultos) ──────────────────────────────
    mostrar_outro = pergunta.get("mostrar_outro", True)
    if n_outro > 0 or not sub_df.empty:
        outro_row = pd.DataFrame({" ": ["Outro"], "Total": [n_outro], "is_sub": [False]})
        if mostrar_outro and not sub_df.empty:
            freq = pd.concat([freq, outro_row, sub_df], ignore_index=True)
        else:
            freq = pd.concat([freq, outro_row], ignore_index=True)

    # ── Base (respondentes únicos) ───────────────────────────────────────────
    todas_cols = cols_p + cols_o
    respondentes = int(
        colunas(df, todas_cols)
        .apply(
            lambda row: any(
                pd.notna(v) and str(v).strip() not in ("", "-", "NÃO SE APLICA")
                for v in row
            ),
            axis=1,
        )
        .sum()
    ) or 1

    total = pd.DataFrame({" ": ["Total"], "Total": [respondentes], "is_sub": [False]})
    freq = pd.concat([freq, total], ignore_index=True)

    freq["%"] = freq.apply(
        lambda r: (r["Total"] / respondentes)
        if isinstance(r["Total"], (int, np.integer)) and r[" "] != "Total"
        else (1.0 if r[" "] == "Total" else "-"),
        axis=1,
    )
    return freq[[" ", "Total", "%", "is_sub"]]


def tabular_aberta(df: pd.DataFrame, pergunta: dict, sep: str = ", ") -> pd.DataFrame:
    # Perguntas com vários subcampos ("1:", "2:", "3:") têm uma coluna
    # codificada por subcampo — soma as menções de todas.
    cols = [c for c in (pergunta.get("cols_cod") or []) if c in df.columns]
    if not cols:
        col_cod = pergunta.get("col_cod")
        if col_cod and col_cod in df.columns:
            cols = [col_cod]
        else:
            # Base já processada (categorias na coluna original): usa todos
            # os subcampos da pergunta
            cols = [c for c in pergunta["colunas"] if c in df.columns]
            cols = cols or [pergunta["colunas"][0]]

    series = pd.concat([serie(df, c) for c in cols], ignore_index=True)
    s = _limpar_serie(series)

    expandido = s.str.split(sep).explode().str.strip()
    expandido = expandido[expandido != ""]
    expandido = expandido[~expandido.str.match(PAD_OUTRO_VAL)]

    freq = expandido.value_counts().reset_index()
    freq.columns = [" ", "Total"]
    freq["is_sub"] = False

    # Respondentes = linhas com pelo menos uma resposta em algum subcampo
    respondida = pd.Series(False, index=df.index)
    for c in cols:
        sc = serie(df, c)
        respondida = respondida | (
            sc.notna() & ~sc.astype(str).str.strip().isin(_VAZIOS)
        )
    respondentes = int(respondida.sum()) or 1

    total = pd.DataFrame({" ": ["Total"], "Total": [respondentes], "is_sub": [False]})
    freq = pd.concat([freq, total], ignore_index=True)
    freq["%"] = freq["Total"].apply(
        lambda x: x / respondentes if isinstance(x, (int, np.integer)) else "-"
    )
    return freq[[" ", "Total", "%", "is_sub"]]


def tabular_media(df: pd.DataFrame, pergunta: dict) -> pd.DataFrame:
    valores = pd.to_numeric(serie(df, pergunta["colunas"][0]), errors="coerce").dropna()
    media = round(float(valores.mean()), 2) if len(valores) > 0 else 0
    return pd.DataFrame(
        [
            ["Média", media, "-", False],
            ["Total", len(valores), "-", False],
        ],
        columns=[" ", "Total", "%", "is_sub"],
    )


def tabular_nps(df: pd.DataFrame, pergunta: dict) -> pd.DataFrame:
    """
    4 blocos separados por linhas sentinela is_sep=True:
      1. Distribuição de notas (0-10, decrescente)
      2. Grupos (Promotores ≥9 / Neutros 7-8 / Detratores ≤6)
      3. NPS
      4. Média
    """
    valores = pd.to_numeric(serie(df, pergunta["colunas"][0]), errors="coerce").dropna()
    total = len(valores)
    if total == 0:
        return pd.DataFrame(columns=[" ", "Total", "%", "is_sub", "is_sep"])

    prom = int((valores >= 9).sum())
    neut = int(((valores >= 7) & (valores <= 8)).sum())
    detr = int((valores <= 6).sum())
    nps = round((prom - detr) / total * 100, 1)
    media = round(float(valores.mean()), 6)

    sep = (None, None, None, False, True)
    rows: list[tuple] = []

    for nota_val, cnt in valores.value_counts().sort_index(ascending=False).items():
        rows.append((int(nota_val), int(cnt), int(cnt) / total, False, False))
    rows.append(("Total", total, 1.0, False, False))
    rows.append(sep)

    rows.append(("Promotores", prom, prom / total, False, False))
    rows.append(("Neutros", neut, neut / total, False, False))
    rows.append(("Detratores", detr, detr / total, False, False))
    rows.append(("Total", total, 1.0, False, False))
    rows.append(sep)

    rows.append(("NPS", round(nps, 5), "-", False, False))
    rows.append(sep)

    rows.append(("Média", media, "-", False, False))
    rows.append(("Total", total, "-", False, False))

    return pd.DataFrame(rows, columns=[" ", "Total", "%", "is_sub", "is_sep"])


def tabular_grid_item(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """
    Tabula um item de pergunta GRID (uma coluna com escala, ex: 1-5 ou
    Sim/Não). Escala numérica em ordem decrescente (5 → 1, padrão IFec);
    Sim/Não/Talvez em ordem fixa.
    """
    s = _limpar_serie(serie(df, col))
    freq = s.value_counts().reset_index()
    freq.columns = [" ", "Total"]
    try:
        freq[" "] = pd.to_numeric(freq[" "])
        freq = freq.sort_values(" ", ascending=False).reset_index(drop=True)
        freq[" "] = freq[" "].astype(str)
    except Exception:
        fixa = ordem_fixa(list(freq[" "]))
        if fixa:
            freq = freq.set_index(" ").loc[fixa].reset_index()
        else:
            freq = freq.sort_values(" ").reset_index(drop=True)
    freq["is_sub"] = False
    freq["is_sep"] = False

    respondentes = len(s) or 1
    total = pd.DataFrame(
        {" ": ["Total"], "Total": [respondentes], "is_sub": [False], "is_sep": [False]}
    )
    freq = pd.concat([freq, total], ignore_index=True)
    freq["%"] = freq.apply(
        lambda r: r["Total"] / respondentes if r[" "] != "Total" else 1.0, axis=1
    )

    def _to_int_str(v):
        try:
            f = float(v)
            return str(int(f)) if f == int(f) else v
        except Exception:
            return v

    freq[" "] = freq[" "].apply(lambda v: _to_int_str(v) if v != "Total" else v)
    return freq[[" ", "Total", "%", "is_sub", "is_sep"]]


def tabular_grid_media(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """
    Tabela de Média de um item de GRID com escala numérica (ex.: 1–5),
    emitida logo após a distribuição (padrão IFec). Retorna DataFrame
    vazio quando a escala não é numérica (ex.: Sim/Não).
    """
    s = _limpar_serie(serie(df, col))
    valores = pd.to_numeric(s, errors="coerce").dropna()
    if len(valores) == 0 or len(valores) / len(s) < 0.5:
        return pd.DataFrame(columns=[" ", "Total", "%", "is_sub"])
    media = round(float(valores.mean()), 2)
    return pd.DataFrame(
        [
            ["Média", media, "-", False],
            ["Total", len(valores), "-", False],
        ],
        columns=[" ", "Total", "%", "is_sub"],
    )


def tabular_pergunta(df: pd.DataFrame, pergunta: dict) -> pd.DataFrame:
    t = pergunta["tipo"]
    if t in ("RU", "RM"):
        return tabular_ru_rm(df, pergunta)
    if t == "ABERTA":
        return tabular_aberta(df, pergunta)
    if t == "MEDIA":
        return tabular_media(df, pergunta)
    if t == "NPS":
        return tabular_nps(df, pergunta)
    if t == "GRID" and pergunta.get("colunas"):
        return tabular_grid_item(df, pergunta["colunas"][0])
    return pd.DataFrame(columns=[" ", "Total", "%", "is_sub"])


def preparar_aberturas(
    df: pd.DataFrame, cols_abertura: list[str]
) -> list[tuple[str, pd.DataFrame]]:
    """
    Lista de (label, df_subset) para cada abertura (cruzamento).
    Sempre começa com ("Total", df).
    """
    result: list[tuple[str, pd.DataFrame]] = [("Total", df)]
    for col in cols_abertura or []:
        if col not in df.columns:
            continue
        vals = sorted(df[col].dropna().astype(str).unique())
        for val in vals:
            df_sub = df[df[col].astype(str) == val].reset_index(drop=True)
            if len(df_sub) > 0:
                result.append((val, df_sub))
    return result
