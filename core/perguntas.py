"""
core.perguntas — Detecção de perguntas na base.

Agrupa colunas por pergunta-raiz (via q0_map do SurveyMonkey quando
disponível, ou heurística de prefixo) e classifica cada pergunta em
RU / RM / GRID / ABERTA / MEDIA / NPS.

Cada pergunta detectada é um dict com as chaves:
  num, pergunta, tipo, colunas, cols_outros, col_cod, (cols_cod), nota, ativo
"""

from __future__ import annotations

import re

import pandas as pd

from core.leitura import serie

TIPOS_LABEL = {
    "RU":      "Resposta Única",
    "RM":      "Resposta Múltipla",
    "GRID":    "Matriz / Ranking",
    "ABERTA":  "Aberta / Codificada",
    "MEDIA":   "Numérica (Média)",
    "NPS":     "NPS (0-10)",
    "IGNORAR": "Ignorar",
}

# Colunas de sistema/controle que nunca viram pergunta
COLUNAS_IGNORADAS = {
    "respondent_id", "collector_id", "date_created", "date_modified",
    "ip_address", "email_address", "first_name", "last_name", "custom_1",
    "Pesquisador:", "Pesquisador", "Entrevistador:", "Entrevistador",
    "Comentário:", "Comentário", "Observações:", "Observações",
    "Setor:", "Setor", "TOTAL", "NPS", "FX_IDADE",
}

PAD_OUTRO_COL = re.compile(r"\?.*Outr[oa]|Outr[oa].*(\?|:|\.)\s*$", re.IGNORECASE)
PAD_NPS = re.compile(
    r"de 0 a 10|numa escala de 0|probabilidade.*recomendar", re.IGNORECASE
)
PAD_MEDIA = re.compile(
    r"de 1 a \d|de \d a \d|quantas? (anos?|vezes?|pessoas?)|qual.*idade|renda.*r\$",
    re.IGNORECASE,
)
PAD_OUTRO_VAL = re.compile(r"Outr[oa].*[:?.]", re.IGNORECASE)

# Sufixos operacionais de campo que nunca aparecem no entregável (padrão IFec)
PAD_SUFIXO_TITULO = re.compile(
    r"\s*\((?:"
    r"RESPOSTA\s+[ÚU]NICA[^)]*"
    r"|RESPOSTA\s+M[ÚU]LTIPLA[^)]*"
    r"|RESPOSTA\s+ABERTA[^)]*"
    r"|ESPONT[ÂA]NEA[^)]*"
    r"|ESTIMULADA[^)]*"
    r"|MOSTRAR\s+O\s+TABLET[^)]*"
    r"|AT[ÉE]\s+\w+\s+RESPOSTAS[^)]*"
    r")\)",
    re.IGNORECASE,
)
PAD_SUFIXO_OPCAO = re.compile(
    r"\s*\((?:AGRADE[ÇC]A\s+E\s+)?ENCERRE(?:\s+A\s+PESQUISA)?\)", re.IGNORECASE
)
# Opção composta com follow-up: "Não. Por quê?" → "Não"
PAD_FOLLOWUP_OPCAO = re.compile(r"[.,;]?\s*Por\s+qu[êe]\??\s*$", re.IGNORECASE)


def limpar_rotulo_pergunta(nome: str) -> str:
    """Remove sufixos operacionais do título da pergunta."""
    limpo = PAD_SUFIXO_TITULO.sub("", str(nome))
    limpo = PAD_SUFIXO_OPCAO.sub("", limpo)
    return re.sub(r"\s{2,}", " ", limpo).strip()


def limpar_rotulo_opcao(valor: str) -> str:
    """
    Remove sufixos de encerramento e follow-ups das opções de resposta:
      "Pública (...) (AGRADEÇA E ENCERRE A PESQUISA)" → "Pública (...)"
      "Não. Por quê?" → "Não"
    """
    limpo = PAD_SUFIXO_OPCAO.sub("", str(valor))
    limpo = PAD_FOLLOWUP_OPCAO.sub("", limpo)
    return re.sub(r"\s{2,}", " ", limpo).strip()

_NOTAS_PADRAO = {
    "RU":     "Pergunta com resposta única.",
    "RM":     "Pergunta com resposta múltipla.",
    "ABERTA": "Pergunta aberta (espontânea).",
    "MEDIA":  "Média das respostas.",
    "NPS":    "Índice de Recomendação (NPS).",
}


def eh_coluna_outro(col: str) -> bool:
    return bool(PAD_OUTRO_COL.search(col))


def eh_coluna_cod(col: str) -> bool:
    return col.endswith("_cod")


def nota_padrao(tipo: str) -> str:
    return _NOTAS_PADRAO.get(tipo, "")


def prefixo_pergunta(col: str) -> str:
    """
    Extrai o prefixo que identifica a pergunta-raiz de uma coluna.

    Prioridade: '?' → reticências ('…' ou '...') seguidas de opção →
    ':' no final → coluna autônoma.
    """
    idx_q = col.find("?")
    if idx_q != -1:
        return col[: idx_q + 1]

    for ell in ("…", "..."):
        idx_e = col.find(ell)
        if idx_e != -1:
            after = col[idx_e + len(ell):]
            if after and (after[0].isupper() or after[0].isdigit() or after[0] == "("):
                return col[: idx_e + len(ell)]

    if col.rstrip().endswith(":"):
        return col

    return col


def detectar_grid(df: pd.DataFrame, cols: list[str]) -> bool:
    """
    GRID / Ranking: múltiplas colunas, poucos valores únicos (≤ 10) e os
    valores se repetem em ≥ 50% das colunas (mesma escala).
    """
    if len(cols) <= 1:
        return False
    per_col: list[set] = []
    all_vals: set = set()
    for c in cols:
        vals = set(serie(df, c).dropna().astype(str).str.strip())
        vals -= {"", "nan", "-"}
        if not vals:
            continue
        per_col.append(vals)
        all_vals |= vals
    if not per_col or len(all_vals) == 0 or len(all_vals) > 10:
        return False
    intersec = per_col[0].copy()
    for v in per_col[1:]:
        intersec &= v
    return len(intersec) >= 2 and (len(intersec) / len(all_vals)) >= 0.5


def detectar_tipo(
    df: pd.DataFrame,
    raiz: str,
    cols: list[str],
    tipos_sm: dict[str, str] | None = None,
) -> str:
    """Classifica uma pergunta em RU/RM/GRID/ABERTA/MEDIA/NPS/IGNORAR."""
    raiz_l = raiz.lower()
    if raiz in COLUNAS_IGNORADAS or raiz.startswith("Original_") or not raiz.strip():
        return "IGNORAR"

    # NPS tem prioridade — detecção textual, independente do SM
    if PAD_NPS.search(raiz_l):
        return "NPS"

    cols_s = [c for c in cols if not eh_coluna_outro(c)]

    # MEDIA só para pergunta de coluna única; multi-coluna numérica é GRID
    if PAD_MEDIA.search(raiz_l) and len(cols_s) == 1:
        sample = pd.to_numeric(serie(df, cols_s[0]), errors="coerce").dropna()
        if len(sample) > 0 and sample.mean() > 0:
            return "MEDIA"

    # Tipo da linha 1 do SurveyMonkey como fonte primária
    if tipos_sm and cols_s:
        tipo_sm = tipos_sm.get(cols_s[0])
        if tipo_sm in ("RU", "ABERTA", "RM"):
            if tipo_sm == "RM" and detectar_grid(df, cols_s):
                return "GRID"
            return tipo_sm

    # Fallback heurístico
    if len(cols_s) > 1:
        if detectar_grid(df, cols_s):
            return "GRID"
        if sum(1 for c in cols_s if serie(df, c).notna().any()) > 1:
            return "RM"

    if not cols_s:
        return "IGNORAR"

    s = serie(df, cols_s[0]).dropna().astype(str)
    s = s[s.str.strip() != ""]
    if len(s) == 0:
        return "IGNORAR"
    if s.nunique() / len(s) > 0.35:
        return "ABERTA"
    return "RU"


def _nota_nao_soube_avaliar(df: pd.DataFrame, cols_princ: list[str]) -> str:
    n_nsa = 0
    for cp in cols_princ:
        s = serie(df, cp).astype(str).str.strip()
        n_nsa += int(
            s.str.lower()
            .str.contains(r"não soube avaliar|nao soube avaliar", regex=True)
            .sum()
        )
    if n_nsa == 0:
        return ""
    plural = "(s)" if n_nsa > 1 else ""
    return f'{n_nsa} pessoa{plural} respondeu/responderam "Não soube avaliar".'


def detectar_perguntas(
    df: pd.DataFrame,
    tipos_sm: dict[str, str] | None = None,
    q0_map: dict[str, str] | None = None,
) -> list[dict]:
    """
    Agrupa colunas por pergunta-raiz e monta a lista de perguntas na ordem
    em que aparecem no DataFrame, numeradas P01, P02, ...
    """
    todas = list(df.columns)

    princ = [
        c for c in todas
        if c not in COLUNAS_IGNORADAS
        and not c.startswith("Original_")
        and not eh_coluna_cod(c)
    ]

    # Passo 1 — chave de agrupamento por coluna
    prefixo_map: dict[str, str] = {}
    grupos_prefixo: dict[str, list[str]] = {}
    for col in princ:
        if q0_map:
            pref = q0_map.get(col, "").strip() or prefixo_pergunta(col)
        else:
            pref = prefixo_pergunta(col)
        prefixo_map[col] = pref
        grupos_prefixo.setdefault(pref, []).append(col)

    # Passo 2 — montar perguntas na ordem do DataFrame
    perguntas: list[dict] = []
    num = 1
    vistos: set[str] = set()

    for col in todas:
        if col not in prefixo_map:
            continue
        pref = prefixo_map[col]
        if pref in vistos:
            continue
        vistos.add(pref)

        grupo = grupos_prefixo[pref]

        # Separar colunas de opção vs. campo aberto "Outro"
        if tipos_sm:
            cols_outros = [
                c for c in grupo
                if tipos_sm.get(c) == "ABERTA" or eh_coluna_outro(c)
            ]
        else:
            cols_outros = [c for c in grupo if eh_coluna_outro(c)]
        cols_princ = [c for c in grupo if c not in cols_outros]

        if not cols_princ:
            # Pergunta 100% aberta (ex.: subcampos "1:", "2:", "3:")
            if not cols_outros:
                continue
            if q0_map:
                nome = (q0_map.get(cols_outros[0], pref) or pref).strip()
            else:
                nome = pref
            if nome in COLUNAS_IGNORADAS:
                continue
            cols_cod = [c + "_cod" for c in cols_outros if c + "_cod" in df.columns]
            perguntas.append({
                "num":         f"P{num}",
                "pergunta":    limpar_rotulo_pergunta(nome),
                "tipo":        "ABERTA",
                "colunas":     cols_outros,
                "cols_outros": cols_outros,
                "col_cod":     cols_cod[0] if cols_cod else None,
                "cols_cod":    cols_cod,
                "nota":        nota_padrao("ABERTA"),
                "ativo":       True,
            })
            num += 1
            continue

        # Coluna _cod associada — três prioridades
        col_cod = None
        for c in cols_outros:
            if c + "_cod" in df.columns:
                col_cod = c + "_cod"
                break
        if col_cod is None:
            pref_curto = pref[:25]
            for c in todas:
                if eh_coluna_cod(c) and c[:-4].startswith(pref_curto):
                    col_cod = c
                    break
        if col_cod is None and cols_outros:
            # Base processada: a própria coluna "Outro" contém as categorias
            col_cod = cols_outros[0]

        # Nome da pergunta
        if q0_map and len(grupo) > 1 and cols_princ:
            nome = (q0_map.get(cols_princ[0], pref) or pref).strip()
        elif len(grupo) > 1:
            nome = pref
        else:
            nome = cols_princ[0]

        tipo = detectar_tipo(df, nome, cols_princ, tipos_sm or {})
        if tipo == "IGNORAR":
            continue

        # Grupo multi-coluna sem lógica própria vira RM
        if tipo not in ("NPS", "ABERTA", "GRID") and len(cols_princ) > 1:
            tipo = "RM"

        nota = nota_padrao(tipo)
        if tipo in ("RU", "RM"):
            nota_nsa = _nota_nao_soube_avaliar(df, cols_princ)
            if nota_nsa:
                nota = (nota + "\n" + nota_nsa) if nota else nota_nsa

        perguntas.append({
            "num":         f"P{num}",
            "pergunta":    limpar_rotulo_pergunta(nome),
            "tipo":        tipo,
            "colunas":     cols_princ,
            "cols_outros": cols_outros,
            "col_cod":     col_cod,
            "nota":        nota,
            "ativo":       True,
        })
        num += 1

    return perguntas
