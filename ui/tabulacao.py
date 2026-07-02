"""
ui.tabulacao — Tela de Tabulação automática.

Detecta perguntas (RU/RM/GRID/Aberta/Média/NPS) em uma base já processada
ou codificada e gera a tabulação em Excel e PowerPoint.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

from core.perguntas import COLUNAS_IGNORADAS, TIPOS_LABEL
from ui import theme
from ui.util import (
    gerar_excel_tabulacao,
    gerar_ppt_tabulacao,
    ler_base_tabulacao,
    limpar_prefixo,
    sg,
)

_SISTEMA = {
    "respondent_id", "collector_id", "date_created", "date_modified",
    "ip_address", "email_address", "first_name", "last_name", "custom_1",
    "NUMDBM", "peso", "sem.peso", "TOTAL", "TRIMESTRE",
}


def _candidatas_abertura(df: pd.DataFrame) -> list[str]:
    """Colunas viáveis para abertura/filtro (exclui sistema e _cod)."""
    result = []
    for col in df.columns:
        col_str = str(col)
        if col_str in COLUNAS_IGNORADAS or col_str in _SISTEMA:
            continue
        if col_str.endswith("_cod") or col_str.startswith("Original_"):
            continue
        result.append(col_str)
    return result


def render_tabulador() -> None:
    theme.card_abrir()
    theme.titulo_secao(
        "Base de dados",
        "Detecta perguntas e gera a tabulação em Excel e PowerPoint",
    )

    if st.button("🔄 Limpar cache e reiniciar leitura", key="tab_clear_cache"):
        st.cache_data.clear()
        limpar_prefixo("tab_")
        st.rerun()

    fonte_options = ["Arquivo enviado"]
    if "result_sheets" in st.session_state:
        fonte_options.append("Resultado codificado")
    fonte = st.radio("Fonte da base", fonte_options, horizontal=True)

    df_tab: pd.DataFrame | None = None
    source_name = ""

    if fonte == "Resultado codificado":
        sheet_name = st.selectbox(
            "Aba codificada para tabular",
            list(st.session_state["result_sheets"].keys()),
            key="tab_result_sheet",
        )
        df_tab = st.session_state["result_sheets"][sheet_name].copy()
        source_name = sheet_name
    else:
        upload = st.file_uploader(
            "Arraste e solte ou clique para importar a base",
            type=["xlsx", "csv"],
            key="tab_upload",
        )
        if upload is None:
            theme.card_fechar()
            st.info("Envie uma planilha para iniciar a tabulação.")
            return
        two_line = st.checkbox(
            "Cabeçalho em duas linhas (SurveyMonkey/TabIFec)",
            value=True,
            help="Combina as duas primeiras linhas como nomes de colunas.",
        )
        try:
            df_tab, tipos_sm, q0_map = ler_base_tabulacao(
                upload.name, upload.getvalue(), two_line
            )
            st.session_state["tab_tipos_sm"] = tipos_sm
            st.session_state["tab_q0_map"] = q0_map
        except Exception as exc:
            st.error(f"Não foi possível preparar a base: {exc}")
            theme.card_fechar()
            return
        source_name = Path(upload.name).stem

    c1, c2, c3 = st.columns(3)
    c1.metric("Base", source_name)
    c2.metric("Respondentes", len(df_tab))
    c3.metric("Colunas", len(df_tab.columns))

    if st.button("Detectar perguntas", type="primary", key="tab_detect"):
        from core.perguntas import detectar_perguntas
        try:
            qs = detectar_perguntas(
                df_tab,
                st.session_state.get("tab_tipos_sm", {}),
                st.session_state.get("tab_q0_map", {}),
            )
            st.session_state["tab_questions"] = qs
            st.session_state["tab_question_order"] = list(range(len(qs)))
            st.session_state["tab_source_name"] = source_name
            st.session_state.pop("tab_excel_bytes", None)
        except Exception as exc:
            st.error(f"Erro ao detectar perguntas: {exc}")

    perguntas_detectadas = st.session_state.get("tab_questions", [])
    if not perguntas_detectadas:
        with st.expander("Prévia da base", expanded=True):
            st.dataframe(df_tab.head(30), use_container_width=True, hide_index=True)
        theme.card_fechar()
        return

    n_det = len(perguntas_detectadas)
    st.success(f"{n_det} pergunta(s) detectada(s).")

    # ── Aberturas e filtros ──────────────────────────────────────────────────
    todas_cols = _candidatas_abertura(df_tab)

    def _label_col(col: str) -> str:
        try:
            n = df_tab[col].dropna().astype(str).nunique()
            return f"{col}  ({n} valores)"
        except Exception:
            return col

    col_labels = [_label_col(c) for c in todas_cols]
    label_to_col = dict(zip(col_labels, todas_cols))

    with st.expander("⚙️ Cruzamentos e filtros por aba", expanded=True):
        col_ab, col_fil = st.columns(2)
        with col_ab:
            ab_labels_sel = st.multiselect(
                "Cruzar por (aberturas):",
                options=col_labels, default=[],
                help="Gera colunas Total + % por valor.",
                key="tab_aberturas",
            )
            ab_sel = [label_to_col[l] for l in ab_labels_sel]
        with col_fil:
            filtro_labels_sel = st.multiselect(
                "Gerar aba por (filtro):",
                options=col_labels, default=[],
                help="Cria uma aba separada para cada valor único de cada coluna.",
                key="tab_filtro",
            )
            filtro_cols_sel = [label_to_col[l] for l in filtro_labels_sel]

    titulo = st.text_input("Título do relatório", value="Pesquisa IFec RJ",
                           key="tab_title")
    sub_a, sub_b = st.columns(2)
    with sub_a:
        subtitulo = st.text_input("Subtítulo do PowerPoint", value="",
                                  key="tab_subtitle")
    with sub_b:
        periodo = st.text_input("Período", value="", key="tab_period")

    theme.card_fechar()

    perguntas_config = _editor_perguntas(df_tab, perguntas_detectadas)
    ativas = [p for p in perguntas_config
              if p.get("ativo") and p.get("tipo") != "IGNORAR"]

    theme.card_abrir()
    st.write(f"**{len(ativas)} pergunta(s) ativa(s) para exportação.**")

    gen_excel, gen_ppt = st.columns(2)
    with gen_excel:
        if st.button("Gerar Excel de tabulação", disabled=not ativas,
                     use_container_width=True, key="tab_gen_xlsx"):
            with st.spinner("Gerando Excel..."):
                try:
                    st.session_state["tab_excel_bytes"] = gerar_excel_tabulacao(
                        df_tab, ativas, titulo,
                        aberturas_cols=ab_sel or None,
                        filtro_cols=filtro_cols_sel or None,
                        periodo=periodo or None,
                    )
                except Exception as exc:
                    st.error(f"Erro ao gerar Excel: {exc}")
        if "tab_excel_bytes" in st.session_state:
            st.download_button(
                "Baixar Excel",
                data=st.session_state["tab_excel_bytes"],
                file_name=f"Tabulacao_{source_name}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )

    with gen_ppt:
        if st.button("Gerar PowerPoint", disabled=not ativas,
                     use_container_width=True, key="tab_gen_ppt"):
            with st.spinner("Gerando PowerPoint..."):
                try:
                    st.session_state["tab_ppt_bytes"] = gerar_ppt_tabulacao(
                        df_tab, ativas, titulo, subtitulo, periodo
                    )
                except Exception as exc:
                    st.error(f"Erro ao gerar PowerPoint: {exc}")
        if "tab_ppt_bytes" in st.session_state:
            st.download_button(
                "Baixar PowerPoint",
                data=st.session_state["tab_ppt_bytes"],
                file_name=f"Apresentacao_{source_name}.pptx",
                mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                use_container_width=True,
            )

    theme.card_fechar()


def _editor_perguntas(df_tab: pd.DataFrame, perguntas: list[dict]) -> list[dict]:
    """Expanders de configuração por pergunta, com reordenação ↑/↓."""
    from core.tabela import tabular_pergunta

    n_det = len(perguntas)
    tipo_keys = list(TIPOS_LABEL.keys())
    tipo_labels = [f"{key} - {TIPOS_LABEL[key]}" for key in tipo_keys]

    order: list[int] = st.session_state.get("tab_question_order",
                                            list(range(n_det)))
    if len(order) != n_det or set(order) != set(range(n_det)):
        order = list(range(n_det))
        st.session_state["tab_question_order"] = order

    perguntas_config: list[dict] = []

    for pos, orig_idx in enumerate(order):
        pergunta = perguntas[orig_idx]
        pnum = f"P{pos + 1:02d}"
        label = f"{pnum} - {pergunta.get('pergunta', '')[:80]}"

        col_btn, col_exp = st.columns([0.05, 0.95])
        with col_btn:
            st.write("")
            if st.button("↑", key=f"tab_up_{orig_idx}", help="Mover para cima",
                         disabled=(pos == 0)):
                order[pos], order[pos - 1] = order[pos - 1], order[pos]
                st.session_state["tab_question_order"] = order
                st.rerun()
            if st.button("↓", key=f"tab_dn_{orig_idx}", help="Mover para baixo",
                         disabled=(pos == n_det - 1)):
                order[pos], order[pos + 1] = order[pos + 1], order[pos]
                st.session_state["tab_question_order"] = order
                st.rerun()

        with col_exp:
            with st.expander(label, expanded=(pos < 2)):
                top_a, top_b, top_c, top_d = st.columns([1, 1, 2, 3])
                ativo = top_a.checkbox("Ativa", value=pergunta.get("ativo", True),
                                       key=f"tab_active_{orig_idx}")
                mostrar_outro = top_b.checkbox(
                    "Mostrar Outro",
                    value=pergunta.get("mostrar_outro", True),
                    help="Exibe as codificações do campo 'Outro' abaixo da linha Outro.",
                    key=f"tab_outro_{orig_idx}",
                )
                tipo_atual = pergunta.get("tipo", "ABERTA")
                tipo_index = (tipo_keys.index(tipo_atual)
                              if tipo_atual in tipo_keys
                              else tipo_keys.index("ABERTA"))
                tipo_label = top_c.selectbox("Tipo", tipo_labels, index=tipo_index,
                                             key=f"tab_type_{orig_idx}")
                texto = top_d.text_input("Pergunta",
                                         value=str(pergunta.get("pergunta", "")),
                                         key=f"tab_question_{orig_idx}")
                nota = st.text_area("Nota", value=str(pergunta.get("nota", "")),
                                    height=70, key=f"tab_note_{orig_idx}")
                ordem_raw = st.text_input(
                    "Ordem das opções (sep. por ; — vazio = automático)",
                    value="; ".join(pergunta.get("ordem") or []),
                    help="Ex: Sim; Não; Talvez",
                    key=f"tab_ordem_{orig_idx}",
                )
                ordem_lista = [o.strip() for o in re.split(r"[;\n]", ordem_raw)
                               if o.strip()]

                # Coluna de codificações (Outro) — detectada, mas trocável
                auto_cod = pergunta.get("col_cod") or ""
                colunas_cod = ["(nenhuma)"] + [
                    c for c in df_tab.columns
                    if c.endswith("_cod") or (auto_cod and c == auto_cod)
                ]
                colunas_cod_uniq = list(dict.fromkeys(colunas_cod))
                default_cod_idx = (
                    colunas_cod_uniq.index(auto_cod)
                    if auto_cod and auto_cod in colunas_cod_uniq else 0
                )
                col_cod_sel = st.selectbox(
                    "Coluna de codificações do Outro (col_cod)",
                    options=colunas_cod_uniq,
                    index=default_cod_idx,
                    help="Coluna com as categorias codificadas do campo 'Outro'.",
                    key=f"tab_cod_{orig_idx}",
                )
                col_cod_final = col_cod_sel if col_cod_sel != "(nenhuma)" else None

                if not auto_cod and not col_cod_final:
                    st.caption("⚠️ Coluna _cod não detectada — sub-itens do Outro "
                               "não serão exibidos.")
                elif col_cod_final:
                    st.caption(f"✓ col_cod: `{col_cod_final}`")

                cfg = dict(pergunta)
                cfg["num"] = pnum
                cfg["ativo"] = ativo
                cfg["mostrar_outro"] = mostrar_outro
                cfg["col_cod"] = col_cod_final
                cfg["tipo"] = tipo_keys[tipo_labels.index(tipo_label)]
                cfg["pergunta"] = texto.strip() or pergunta.get("pergunta", "")
                cfg["nota"] = nota.strip()
                cfg["ordem"] = ordem_lista
                perguntas_config.append(cfg)

                colunas = cfg.get("colunas", [])
                st.caption(
                    "Colunas: " + ", ".join(str(c) for c in colunas[:6])
                    + ("..." if len(colunas) > 6 else "")
                )
                if st.checkbox("Prévia da tabulação", key=f"tab_preview_{orig_idx}"):
                    try:
                        st.dataframe(
                            tabular_pergunta(df_tab, cfg),
                            use_container_width=True, hide_index=True,
                        )
                    except Exception as exc:
                        st.warning(f"Não foi possível tabular esta pergunta: {exc}")

    return perguntas_config
