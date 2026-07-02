"""
core.pipeline — Lógica pura do Pipeline completo (base bruta → base final).

Funções extraídas da tela para serem testáveis: detecção de grupos de
colunas abertas, deduplicação de categorias por respondente, renomeação
de categorias, montagem da base final e notas de pulo.
"""

from __future__ import annotations

import pandas as pd

from core.leitura import serie

SEP_CAT = ", "

_VAZIOS = ["", "-", "nan"]

COLS_SISTEMA_REMOVER = (
    "collector_id", "ip_address", "email_address", "first_name",
    "last_name", "custom_1", "pesquisador", "entrevistador", "observações",
    "observacoes", "comentário", "comentario",
)


def grupos_abertas(df: pd.DataFrame, perguntas: list[dict]) -> list[dict]:
    """
    Grupos de colunas abertas a codificar, um por pergunta.
    Subcolunas da mesma pergunta ("Outro. Qual?" ou "1:/2:/3:") ficam juntas
    para receberem o MESMO conjunto de categorias.
    """
    grupos = []
    for p in perguntas:
        cols = [c for c in p.get("cols_outros", []) if c in df.columns]
        if not cols:
            continue
        n_resp = 0
        for c in cols:
            s = serie(df, c)
            n_resp += int(
                (s.notna() & ~s.astype(str).str.strip().isin(_VAZIOS)).sum()
            )
        if n_resp == 0:
            continue
        grupos.append({
            "num": p["num"],
            "pergunta": p["pergunta"],
            "cols": cols,
            "n_respostas": n_resp,
            "eh_outro": p["tipo"] != "ABERTA",
        })
    return grupos


def dedupe_categorias(coded: dict[str, pd.Series], grupos: list[dict]) -> int:
    """
    Remove categorias repetidas do MESMO respondente dentro de uma pergunta:
    se a 1ª e a 2ª característica caíram na mesma categoria, conta uma vez só.
    Retorna o número de menções removidas.
    """
    removidas = 0
    for g in grupos:
        cols = [c for c in g["cols"] if c in coded]
        if not cols:
            continue
        for idx in coded[cols[0]].index:
            vistos: set[str] = set()
            for c in cols:
                val = coded[c].at[idx]
                if pd.isna(val):
                    continue
                tokens = [t.strip() for t in str(val).split(SEP_CAT) if t.strip()]
                mantidos = [t for t in tokens if t not in vistos]
                vistos.update(mantidos)
                if len(mantidos) != len(tokens):
                    removidas += len(tokens) - len(mantidos)
                    coded[c].at[idx] = SEP_CAT.join(mantidos) if mantidos else pd.NA
    return removidas


def aplicar_renomeacao(serie_cat: pd.Series, mapa: dict[str, str]) -> pd.Series:
    """Renomeia categorias token a token (células podem ter 'A, B, C')."""
    def _troca(val):
        if pd.isna(val):
            return val
        partes = [t.strip() for t in str(val).split(SEP_CAT) if t.strip()]
        novas: list[str] = []
        for t in partes:
            novo = mapa.get(t, t)
            if novo and novo not in novas:
                novas.append(novo)
        return SEP_CAT.join(novas) if novas else pd.NA

    return serie_cat.map(_troca)


def freq_categorias(coded: dict[str, pd.Series], cols: list[str]) -> pd.Series:
    """Frequência de categorias em todas as subcolunas de um grupo."""
    series = [coded[c] for c in cols if c in coded]
    if not series:
        return pd.Series(dtype=int)
    junto = pd.concat(series, ignore_index=True).dropna().astype(str)
    tokens = junto.str.split(SEP_CAT).explode().str.strip()
    tokens = tokens[tokens.ne("")]
    return tokens.value_counts()


def montar_base_final(
    df: pd.DataFrame,
    coded: dict[str, pd.Series],
    convencao: str = "cod",
) -> pd.DataFrame:
    """
    Monta a base final com as categorias codificadas, em uma de duas
    convenções de colunas:

      "cod"      — verbatim permanece na coluna original e as categorias
                   entram em "<coluna>_cod" logo após (convenção histórica);
      "original" — as categorias entram NA COLUNA ORIGINAL e o verbatim é
                   preservado em "Original_<coluna>" ao lado (padrão manual
                   IFec, base de imputações).
    """
    df_final = df.copy()
    for col, s in coded.items():
        if col not in df_final.columns:
            continue
        if convencao == "original":
            nome_novo = f"Original_{col}"
            df_final[nome_novo] = df_final[col]
            df_final[col] = s.reindex(df_final.index)
        else:
            nome_novo = f"{col}_cod"
            df_final[nome_novo] = s.reindex(df_final.index)
        cols = list(df_final.columns)
        cols.remove(nome_novo)
        cols.insert(cols.index(col) + 1, nome_novo)
        df_final = df_final[cols]
    return df_final


def sugerir_remover(df: pd.DataFrame) -> list[str]:
    """Colunas de sistema/controle que normalmente saem da base final."""
    out = []
    for c in df.columns:
        nome = str(c).strip().lower()
        if any(nome == p or nome.startswith(p) for p in COLS_SISTEMA_REMOVER):
            out.append(str(c))
    return out


def candidatas_abertura(df: pd.DataFrame, max_valores: int = 15) -> list[str]:
    """Colunas viáveis para cruzamento: fechadas, com até `max_valores` únicos."""
    out = []
    for c in df.columns:
        nome = str(c)
        if nome.endswith("_cod") or nome == "respondent_id":
            continue
        s = serie(df, nome).dropna()
        n = s.astype(str).str.strip().nunique()
        if 1 < n <= max_valores:
            out.append(nome)
    return out


def notas_de_pulo(
    perguntas_tab: list[dict],
    regras: list[dict],
    perguntas_orig: list[dict],
) -> int:
    """
    Anexa às perguntas da tabulação as notas de pulo derivadas das regras
    aprovadas na limpeza. Retorna quantas perguntas receberam nota.
    """
    texto_por_num = {p["num"]: p["pergunta"] for p in perguntas_orig}

    notas: dict[str, list[str]] = {}
    for r in regras or []:
        if not r.get("ativa", True) or r.get("tipo") == "encerramento":
            continue
        vals = " / ".join(r["se_valores"])
        cond = texto_por_num.get(r["se_pergunta"], r["se_pergunta"])
        cond_curto = cond[:80] + ("..." if len(cond) > 80 else "")
        for num in r["perguntas_alvo"]:
            alvo = texto_por_num.get(num)
            if alvo:
                notas.setdefault(alvo, []).append(
                    f'Pergunta não aplicada a quem respondeu "{vals}" em '
                    f'"{cond_curto}".'
                )

    aplicadas = 0
    for p in perguntas_tab:
        extras = notas.get(p["pergunta"])
        if extras:
            extra_txt = "\n".join(dict.fromkeys(extras))
            p["nota"] = (p["nota"] + "\n" + extra_txt) if p.get("nota") else extra_txt
            aplicadas += 1
    return aplicadas
