"""
core.excel — Exportação da tabulação para Excel formatado (padrão IFec).

Estrutura do arquivo:
  - Aba "Tab": base completa (Total + aberturas)
  - Uma aba por valor único de cada coluna de filtro (opcional)
  - Aba "Base": dados brutos

Melhorias sobre a versão original: cada tabela é calculada UMA vez por
aba/abertura (a versão antiga tabulava o Total duas vezes) e a escrita de
células repetitivas foi consolidada.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from core.tabela import (
    preparar_aberturas,
    tabular_grid_item,
    tabular_grid_media,
    tabular_pergunta,
)

# ── Paleta IFec ───────────────────────────────────────────────────────────────
COR_TITULO = "984806"
COR_DATA = "E36C0A"
COR_PERGUNTA = "984806"
COR_TEXTO = "262626"
COR_NOTA = "404040"
COR_HDR_BG = "E36C0A"
COR_HDR_FG = "FFFFFF"

METODOLOGIA_PADRAO = (
    "Metodologia: Pesquisa do tipo quantitativa com coleta de dados "
    "através de questionário (com perguntas abertas e fechadas) "
    "aplicado de forma presencial."
)
RODAPE_PADRAO = (
    'Todas as perguntas não abertas foram obrigatórias. Nas perguntas com múltiplas respostas, '
    'os respondentes podem apontar mais de uma opção, por isso a soma das frequências '
    'passa de 100%. Nas perguntas com campo aberto na opção "Outro", as frequências '
    'apresentadas são das respostas válidas categorizadas. Os respondentes também podem '
    'apresentar mais de uma resposta no campo aberto "Outro".'
)

_FILL_HDR = PatternFill("solid", fgColor=COR_HDR_BG)
_AL_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)
_AL_CTR = Alignment(horizontal="center", vertical="center", wrap_text=True)
_AL_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
_AL_IND = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=2)
_BD_DOUBLE = Border(bottom=Side(border_style="double"))
_BD_MEDIUM = Border(top=Side(border_style="medium"), bottom=Side(border_style="medium"))


def _fonte(bold=False, size=12, color=COR_TEXTO, italic=False, name="Cambria"):
    return Font(name=name, bold=bold, size=size, color=color, italic=italic)


def _num(v):
    if isinstance(v, (pd.Series, pd.DataFrame)):
        v = v.iloc[0] if len(v) > 0 else 0
    try:
        fv = float(v)
        return int(fv) if fv == int(fv) else round(fv, 2)
    except Exception:
        return v


def _grid_item_label(pergunta: dict, col: str) -> str:
    """Nome do item GRID (sufixo após o prefixo da pergunta)."""
    from core.perguntas import limpar_rotulo_pergunta

    pref = pergunta.get("pergunta", "")
    col_limpa = limpar_rotulo_pergunta(col)
    label = col
    for candidato in (col, col_limpa):
        if candidato.startswith(pref):
            label = candidato[len(pref):].lstrip("?").strip()
            break
    return label or col


def nome_de_aba_seguro(valor: str, usados: set[str]) -> str:
    """Nome de aba Excel válido (≤31 chars, sem \\/*?[]:) e único."""
    safe = re.sub(r"[\\/*?\[\]:]", "", str(valor)).strip()
    base = safe[:31] or f"Aba_{len(usados)}"
    nome = base
    sufixo = 2
    while nome in usados:
        nome = f"{base[:28]}_{sufixo}"
        sufixo += 1
    return nome


def exportar_excel(
    df: pd.DataFrame,
    perguntas: list[dict],
    saida: str,
    titulo: str = "Pesquisa",
    total_respostas: int | None = None,
    metodologia: str | None = None,
    rodape: str | None = None,
    aberturas_cols: list[str] | None = None,
    filtro_col: str | None = None,
    filtro_cols: list[str] | None = None,
    periodo: str | None = None,
) -> str:
    if total_respostas is None:
        total_respostas = len(df)
    met = metodologia or METODOLOGIA_PADRAO
    rod = rodape or RODAPE_PADRAO

    ab_list = preparar_aberturas(df, aberturas_cols or [])

    wb = Workbook()
    wb.remove(wb.active)

    ws_tab = wb.create_sheet("Tab")
    _escrever_sheet(ws_tab, df, perguntas, ab_list, total_respostas, titulo, met, rod,
                    periodo=periodo)

    # Abas de filtro — suporta filtro_col (legado) e filtro_cols (novo)
    _filtro_cols: list[str] = []
    if filtro_cols:
        _filtro_cols = [c for c in filtro_cols if c and c in df.columns]
    elif filtro_col and filtro_col in df.columns:
        _filtro_cols = [filtro_col]

    usados: set[str] = {"Tab"}
    for fc in _filtro_cols:
        for val in sorted(df[fc].dropna().astype(str).unique()):
            df_f = df[df[fc].astype(str) == val].reset_index(drop=True)
            if len(df_f) == 0:
                continue
            nome = nome_de_aba_seguro(val, usados)
            usados.add(nome)
            ws_f = wb.create_sheet(nome)
            ab_f = preparar_aberturas(df_f, aberturas_cols or [])
            _escrever_sheet(ws_f, df_f, perguntas, ab_f, len(df_f), titulo, met, rod,
                            periodo=periodo)

    # Aba Base — dados brutos
    ws_base = wb.create_sheet("Base")
    for ci, col_name in enumerate(df.columns, 1):
        c = ws_base.cell(row=1, column=ci, value=str(col_name))
        c.font = Font(name="Calibri", bold=True, size=10)
    for ri, (_, row_data) in enumerate(df.iterrows(), 2):
        for ci, val in enumerate(row_data, 1):
            if val is not None and pd.isna(val):
                val = None
            ws_base.cell(row=ri, column=ci, value=val)

    wb.save(saida)
    return saida


def _escrever_sheet(
    ws,
    df_ws: pd.DataFrame,
    perguntas: list[dict],
    ab_ws: list[tuple[str, pd.DataFrame]],
    total_ws: int,
    titulo: str,
    metodologia: str,
    rodape: str,
    periodo: str | None = None,
) -> None:
    """Preenche uma aba do workbook: cabeçalho + tabela de cada pergunta."""
    n_ab = len(ab_ws)
    has_sep = n_ab > 1  # coluna separadora entre Total e aberturas

    def col_count(i: int) -> int:
        return 2 if i == 0 else (5 + (i - 1) * 2)

    def col_pct(i: int) -> int:
        return 3 if i == 0 else (6 + (i - 1) * 2)

    def _hdr_cell(row_n: int, col_n: int, value, size=12, fmt=None, align=_AL_CTR):
        c = ws.cell(row=row_n, column=col_n, value=value)
        c.font = _fonte(bold=True, size=size, color=COR_HDR_FG)
        c.fill = _FILL_HDR
        c.alignment = align
        c.border = _BD_DOUBLE
        if fmt:
            c.number_format = fmt
        return c

    def _write_col_headers(row_n: int, label_col_a: str = "") -> None:
        _hdr_cell(row_n, 1, label_col_a or None,
                  align=_AL_LEFT if label_col_a else _AL_CTR)
        _hdr_cell(row_n, col_count(0), "Total")
        _hdr_cell(row_n, col_pct(0), "%", fmt="0.0%")
        if has_sep:
            ws.cell(row=row_n, column=4, value=None)
            for i, (ab_label, _) in enumerate(ab_ws[1:], 1):
                _hdr_cell(row_n, col_count(i), ab_label, size=10)
                _hdr_cell(row_n, col_pct(i), "%", size=10, fmt="0.0%")
        ws.row_dimensions[row_n].height = 16.5

    def _write_data_row(
        row_n: int,
        label: str,
        tipo: str,
        lookups: list[dict],
        is_sub: bool = False,
        is_tot: bool = False,
        is_nps_lbl: bool = False,
    ) -> None:
        is_rm_total = is_tot and tipo == "RM"
        if is_sub:
            f_lbl = _fonte(italic=True, size=9, color="555555", name="Calibri")
            a_lbl, h = _AL_IND, 13
        else:
            f_lbl = _fonte(size=12)
            a_lbl, h = _AL_LEFT, (16.5 if is_tot else 15.75)

        c1 = ws.cell(row=row_n, column=1, value=label)
        c1.font = f_lbl
        c1.alignment = a_lbl
        if is_tot:
            c1.border = _BD_MEDIUM

        f_data = _fonte(
            italic=is_sub,
            size=9 if is_sub else 12,
            color="555555" if is_sub else COR_TEXTO,
            name="Calibri" if is_sub else "Cambria",
        )

        for i, lkup in enumerate(lookups):
            raw_count = lkup.get(label, {}).get("Total", 0 if not is_nps_lbl else "-")
            raw_pct = lkup.get(label, {}).get("%", "-")

            val_n = _num(raw_count) if not is_nps_lbl and raw_count != "-" else raw_count
            c_cnt = ws.cell(row=row_n, column=col_count(i), value=val_n)
            c_cnt.font = f_data
            c_cnt.alignment = _AL_CTR
            if is_tot:
                c_cnt.border = _BD_MEDIUM

            if is_rm_total:
                val_p, fmt_p = "-", "General"
            elif isinstance(raw_pct, float) and not np.isnan(raw_pct):
                val_p, fmt_p = raw_pct, "0.0%"
            else:
                val_p = str(raw_pct) if raw_pct is not None else "-"
                fmt_p = "General"
            c_pct = ws.cell(row=row_n, column=col_pct(i), value=val_p)
            c_pct.font = f_data
            c_pct.alignment = _AL_CTR
            c_pct.number_format = fmt_p
            if is_tot:
                c_pct.border = _BD_MEDIUM

        if has_sep:
            ws.cell(row=row_n, column=4, value=None)
        ws.row_dimensions[row_n].height = h

    def _tabelas_aberturas(pergunta: dict) -> list[pd.DataFrame]:
        return [tabular_pergunta(df_a, pergunta) for _, df_a in ab_ws]

    def _lookup(tab: pd.DataFrame) -> dict:
        return {
            str(r[" "]): {"Total": r["Total"], "%": r["%"]}
            for _, r in tab.iterrows()
        }

    # ── Cabeçalho da aba ─────────────────────────────────────────────────────
    row = 1
    c = ws.cell(row=row, column=1, value=titulo)
    c.font = _fonte(bold=True, size=18, color=COR_TITULO, name="Palatino")
    ws.row_dimensions[row].height = 22.5
    row += 1

    linha_total = f"Total de respostas obtidas: {total_ws}"
    if periodo:
        linha_total = f"Período do campo: {periodo} - {linha_total}"
    c = ws.cell(row=row, column=1, value=linha_total)
    c.font = _fonte(bold=True, size=12, color=COR_DATA)
    ws.row_dimensions[row].height = 15.75
    row += 1
    ws.row_dimensions[row].height = 15.75
    row += 1

    c = ws.cell(row=row, column=1, value=metodologia)
    c.font = _fonte(bold=True, size=12, color=COR_TITULO, name="Palatino")
    c.alignment = _AL_WRAP
    ws.row_dimensions[row].height = 15.75
    row += 1

    c = ws.cell(row=row, column=1, value=rodape)
    c.font = _fonte(size=10, color=COR_NOTA, italic=True, name="Calibri")
    c.alignment = _AL_WRAP
    ws.row_dimensions[row].height = 15.75
    row += 1
    ws.row_dimensions[row].height = 15.75
    row += 1

    # ── Perguntas ────────────────────────────────────────────────────────────
    ativas = [p for p in perguntas if p.get("ativo", True) and p["tipo"] != "IGNORAR"]

    for p in ativas:
        tipo = p["tipo"]

        c = ws.cell(row=row, column=1, value=f"{p['num']}. {p['pergunta']}")
        c.font = _fonte(size=12, color=COR_PERGUNTA, italic=True, name="Calibri")
        c.alignment = _AL_WRAP
        ws.row_dimensions[row].height = 15.75
        row += 1

        if tipo == "GRID":
            for col in p.get("colunas", []):
                tabs = [tabular_grid_item(df_a, col) for _, df_a in ab_ws]
                lookups = [_lookup(t) for t in tabs]
                base_tab = tabs[0]

                _write_col_headers(row, label_col_a=_grid_item_label(p, col))
                row += 1
                for _, dr in base_tab.iterrows():
                    if dr.get("is_sep", False):
                        continue
                    lbl = str(dr[" "]) if pd.notna(dr[" "]) else ""
                    _write_data_row(
                        row, lbl, tipo, lookups,
                        is_sub=bool(dr.get("is_sub", False)),
                        is_tot=lbl.strip().lower() == "total",
                    )
                    row += 1

                # Escala numérica (1–5): tabela de Média logo após a distribuição
                tabs_media = [tabular_grid_media(df_a, col) for _, df_a in ab_ws]
                if not tabs_media[0].empty:
                    lookups_m = [_lookup(t) for t in tabs_media]
                    _write_data_row(row, "Média", tipo, lookups_m, is_tot=True)
                    row += 1
        else:
            tabs = _tabelas_aberturas(p)
            base_tab = tabs[0]
            if base_tab.empty:
                continue
            lookups = [_lookup(t) for t in tabs]

            _write_col_headers(row)
            row += 1
            for _, dr in base_tab.iterrows():
                lbl = str(dr[" "]) if pd.notna(dr[" "]) else ""
                if dr.get("is_sep", False):
                    ws.row_dimensions[row].height = 8
                    row += 1
                    _write_col_headers(row)
                    row += 1
                    continue
                is_tot = lbl.strip().lower() == "total"
                is_nps = lbl == "NPS" or lbl.startswith("NPS =")
                _write_data_row(
                    row, lbl, tipo, lookups,
                    is_sub=bool(dr.get("is_sub", False)),
                    is_tot=is_tot,
                    is_nps_lbl=is_nps,
                )
                row += 1

        if p.get("nota"):
            c = ws.cell(row=row, column=1, value=p["nota"])
            c.font = _fonte(size=10, color=COR_NOTA, italic=True, name="Calibri")
            c.alignment = _AL_WRAP
            ws.row_dimensions[row].height = 15.75
            row += 1

        row += 1  # linha em branco entre perguntas

    # ── Largura das colunas ──────────────────────────────────────────────────
    ws.column_dimensions["A"].width = 90.71
    ws.column_dimensions["B"].width = 10.0
    ws.column_dimensions["C"].width = 9.14
    if has_sep:
        ws.column_dimensions["D"].width = 3.0
        col_letters = "EFGHIJKLMNOPQRSTUVWXYZ"
        for i in range(1, n_ab):
            base_idx = (i - 1) * 2
            if base_idx < len(col_letters):
                ws.column_dimensions[col_letters[base_idx]].width = 15.0
            if base_idx + 1 < len(col_letters):
                ws.column_dimensions[col_letters[base_idx + 1]].width = 9.0
