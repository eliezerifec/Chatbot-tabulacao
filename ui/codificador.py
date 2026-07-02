"""
ui.codificador — Wizard de 4 passos do Codificador.

  1. Upload da base (+ dicionário de pesquisa anterior opcional)
  2. Configuração por aba/pergunta (tipo, modo, colunas)
  3. Execução da codificação com IA
  4. Resultado: frequências, respostas por categoria e download
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui import theme
from ui.util import (
    get_codificador,
    ler_arquivo_abas,
    limpar_prefixo,
    para_excel,
    parse_lista,
    sg,
    ss,
)


_LABELS_ETAPAS = ["Base", "Perguntas", "Codificação", "Resultado"]


def render_codificador(api_ok: bool) -> None:
    if not api_ok:
        st.warning("Configure OPENAI_API_KEY em Secrets para habilitar a codificação.")

    step = sg("cod_step", 1)

    if step == 4 and "result_sheets" in st.session_state:
        theme.indicador_etapas(4, labels=_LABELS_ETAPAS)
        _step4_resultado()
        return

    theme.indicador_etapas(step, labels=_LABELS_ETAPAS)
    if step == 1:
        _step1_upload()
    elif step == 2:
        _step2_perguntas()
    elif step == 3:
        _step3_executar()
    else:
        ss("cod_step", 1)
        _step1_upload()


# ── Etapa 1 — Upload ─────────────────────────────────────────────────────────

def _step1_upload() -> None:
    theme.card_abrir()
    theme.titulo_secao("Base de dados", "Importe a base que será codificada")

    uploaded = st.file_uploader(
        "Arraste e solte ou clique para importar a base a ser codificada",
        type=["xlsx", "csv"],
        help="O arquivo deve ser .xlsx ou .csv — uma aba por pergunta aberta",
        key="cod_upload_main",
    )

    st.divider()

    recorrente = st.checkbox(
        "Pesquisa recorrente? Deseja inserir categorias de pesquisas anteriores?",
        value=sg("cod_recorrente", False),
        key="cod_recorrente",
    )

    previous_file = None
    if recorrente:
        previous_file = st.file_uploader(
            "Arraste e solte ou clique para importar o dicionário da base anterior",
            type=["xlsx", "csv"],
            key="cod_upload_prev",
        )

    theme.card_fechar()

    if uploaded is not None:
        ss("cod_uploaded_name", uploaded.name)
        ss("cod_uploaded_bytes", uploaded.getvalue())
    if previous_file is not None:
        ss("cod_prev_name", previous_file.name)
        ss("cod_prev_bytes", previous_file.getvalue())
    elif not recorrente:
        for k in ("cod_prev_name", "cod_prev_bytes", "cod_prev_categories"):
            st.session_state.pop(k, None)

    _, col_right = st.columns([1, 1])
    with col_right:
        pode_avancar = "cod_uploaded_bytes" in st.session_state
        if st.button("Avançar", type="primary", disabled=not pode_avancar,
                     use_container_width=True, key="cod_next_1"):
            ss("cod_step", 2)
            ss("cod_q_idx", 0)
            st.rerun()


# ── Etapa 2 — Configuração das perguntas ─────────────────────────────────────

def _step2_perguntas() -> None:
    try:
        sheets = ler_arquivo_abas(sg("cod_uploaded_name"), sg("cod_uploaded_bytes"))
    except Exception as exc:
        st.error(f"Não foi possível ler o arquivo: {exc}")
        if st.button("Voltar", key="back_err"):
            ss("cod_step", 1)
            st.rerun()
        return

    previous_categories = _carregar_categorias_anteriores()

    from core.codificacao import MODOS_RESPOSTA, TIPOS_PERGUNTA
    type_labels = {data["label"]: key for key, data in TIPOS_PERGUNTA.items()}
    mode_labels = {data["label"]: key for key, data in MODOS_RESPOSTA.items()}

    sheet_names = list(sheets.keys())
    total_q = len(sheet_names)
    q_idx = max(0, min(sg("cod_q_idx", 0), total_q - 1))
    sheet_name = sheet_names[q_idx]
    df = sheets[sheet_name]

    theme.card_abrir()
    theme.titulo_secao(
        "Perguntas",
        "Selecione as colunas, o tipo de pergunta e a biblioteca da base anterior",
    )

    nav_l, nav_c, nav_r = st.columns([1, 6, 1])
    with nav_l:
        if st.button("‹", key="q_prev", disabled=q_idx == 0, use_container_width=True):
            ss("cod_q_idx", q_idx - 1)
            st.rerun()
    with nav_c:
        theme.pill(
            f"Pergunta {q_idx + 1} de {total_q} &nbsp;&nbsp;"
            f'<span style="color:#64748b; font-weight:500;">({sheet_name})</span>'
        )
    with nav_r:
        if st.button("›", key="q_next", disabled=q_idx >= total_q - 1,
                     use_container_width=True):
            ss("cod_q_idx", q_idx + 1)
            st.rerun()

    cfg_prev = sg(f"cod_cfg_{sheet_name}", {}) or {}
    cols = list(df.columns)

    selected = st.checkbox("Codificar esta aba",
                           value=cfg_prev.get("selected", True),
                           key=f"sel_{sheet_name}")

    input_col = st.selectbox(
        "Coluna de Resposta", cols,
        index=cols.index(cfg_prev["input_col"])
        if cfg_prev.get("input_col") in cols else 0,
        key=f"in_{sheet_name}",
    )

    output_col = st.text_input(
        "Coluna de codificação",
        value=cfg_prev.get("output_col", "Categorizado"),
        key=f"out_{sheet_name}",
    )

    type_options = list(type_labels.keys())
    default_type_label = next(k for k, v in type_labels.items() if v == "livre")
    pref_type = cfg_prev.get("type_label", default_type_label)
    type_label = st.selectbox(
        "Tipo de pergunta", type_options,
        index=type_options.index(pref_type)
        if pref_type in type_options else type_options.index(default_type_label),
        key=f"type_{sheet_name}",
    )

    aba_anterior = ""
    if previous_categories:
        opcoes = ["(nenhuma)"] + list(previous_categories.keys())
        aba_pref = cfg_prev.get("aba_anterior", "(nenhuma)")
        aba_anterior = st.selectbox(
            "Aba base anterior", opcoes,
            index=opcoes.index(aba_pref) if aba_pref in opcoes else 0,
            key=f"aba_ant_{sheet_name}",
        )

    mode_options = list(mode_labels.keys())
    mode_pref = cfg_prev.get("mode_label", mode_options[0])
    mode_label = st.selectbox(
        "Modo de resposta", mode_options,
        index=mode_options.index(mode_pref) if mode_pref in mode_options else 0,
        key=f"mode_{sheet_name}",
    )
    mode_key = mode_labels[mode_label]

    imputed_col = cfg_prev.get("imputed_col", "col_imputado")
    new_col = cfg_prev.get("new_col", "col_nova")
    categories: list[str] = cfg_prev.get("categories", [])
    if "semi" in mode_key:
        sem_a, sem_b = st.columns(2)
        with sem_a:
            imputed_col = st.text_input("Coluna de imputação", value=imputed_col,
                                        key=f"imp_{sheet_name}")
        with sem_b:
            new_col = st.text_input("Coluna de novas categorias", value=new_col,
                                    key=f"new_{sheet_name}")
        categories = parse_lista(
            st.text_area(
                "Categorias pré-definidas",
                value=", ".join(categories),
                placeholder="Uma categoria por linha ou separadas por vírgula.",
                key=f"cats_{sheet_name}",
            )
        )

    custom_context = st.text_area(
        "Contexto específico desta pergunta",
        value=cfg_prev.get("context", ""),
        placeholder="Use quando o tipo da pergunta for Personalizado.",
        key=f"ctx_{sheet_name}",
        height=80,
    )

    theme.card_fechar()

    with st.expander("Contexto geral da pesquisa", expanded=False):
        global_context = st.text_area(
            "Descreva o objetivo da pesquisa e os critérios de classificação",
            value=sg("cod_global_context", ""),
            height=100,
            key="cod_global_context_input",
        )
        ss("cod_global_context", global_context)

    with st.expander("Prévia dos dados desta aba", expanded=False):
        st.dataframe(df.head(20), use_container_width=True, hide_index=True)

    ss(f"cod_cfg_{sheet_name}", {
        "selected": selected,
        "input_col": input_col,
        "output_col": output_col.strip() or "Categorizado",
        "type_label": type_label,
        "type_key": type_labels[type_label],
        "mode_label": mode_label,
        "mode_key": mode_key,
        "categories": categories,
        "imputed_col": imputed_col.strip() or "col_imputado",
        "new_col": new_col.strip() or "col_nova",
        "context": custom_context.strip(),
        "aba_anterior": aba_anterior,
    })

    bt1, _, bt3 = st.columns([1, 1, 1])
    with bt1:
        if st.button("Voltar", key="cod_back_2", use_container_width=True):
            ss("cod_step", 1)
            st.rerun()
    with bt3:
        todas = all(sg(f"cod_cfg_{n}") is not None for n in sheet_names)
        if st.button("Iniciar codificação", type="primary", disabled=not todas,
                     use_container_width=True, key="cod_next_2"):
            ss("cod_step", 3)
            st.rerun()


def _carregar_categorias_anteriores() -> dict[str, list[str]]:
    """Extrai as categorias do dicionário da pesquisa anterior (se enviado)."""
    if sg("cod_prev_bytes") is None:
        return sg("cod_prev_categories", {}) or {}

    previous_categories: dict[str, list[str]] = {}
    with st.expander("Pesquisa anterior — confirme as colunas de categoria",
                     expanded=False):
        prev_sheets = ler_arquivo_abas(sg("cod_prev_name"), sg("cod_prev_bytes"))
        for prev_name, prev_df in prev_sheets.items():
            if prev_df.empty:
                continue
            default_col = prev_df.columns[-1]
            category_col = st.selectbox(
                f"Coluna de categorias em '{prev_name}'",
                list(prev_df.columns),
                index=list(prev_df.columns).index(default_col),
                key=f"prev_col_{prev_name}",
            )
            cats = (
                prev_df[category_col].dropna().astype(str).map(str.strip)
                .loc[lambda s: s.ne("")].drop_duplicates().tolist()
            )
            previous_categories[prev_name] = cats
    ss("cod_prev_categories", previous_categories)
    return previous_categories


# ── Etapa 3 — Execução ───────────────────────────────────────────────────────

def _step3_executar() -> None:
    # Se o resultado já existe, avança direto (evita recodificar/gastar tokens)
    if "result_sheets" in st.session_state:
        ss("cod_step", 4)
        st.rerun()
        return

    theme.card_abrir()
    theme.titulo_secao(
        "Codificação em andamento",
        "Aguarde — a IA está categorizando todas as respostas.",
    )

    try:
        sheets = ler_arquivo_abas(sg("cod_uploaded_name"), sg("cod_uploaded_bytes"))
    except Exception as exc:
        st.error(f"Erro ao reler o arquivo: {exc}")
        theme.card_fechar()
        return

    configs = {}
    previous_categories = sg("cod_prev_categories", {}) or {}
    previous_for_run: dict[str, list[str]] = {}
    for sheet_name in sheets.keys():
        cfg = sg(f"cod_cfg_{sheet_name}")
        if not cfg:
            continue
        configs[sheet_name] = cfg
        aba_ant = cfg.get("aba_anterior", "")
        if aba_ant and aba_ant != "(nenhuma)" and aba_ant in previous_categories:
            previous_for_run[sheet_name] = previous_categories[aba_ant]

    global_context = sg("cod_global_context", "")

    with st.spinner("Codificando respostas..."):
        try:
            result_sheets = _rodar_codificacao(
                sheets, configs, global_context.strip(), previous_for_run
            )
        except Exception as exc:
            st.error(f"Erro durante a codificação: {exc}")
            theme.card_fechar()
            if st.button("Voltar para configuração", key="back_to_cfg"):
                ss("cod_step", 2)
                st.rerun()
            return

    ss("result_sheets", result_sheets)
    ss("cod_step", 4)
    theme.card_fechar()
    st.rerun()


def _rodar_codificacao(sheets, configs, global_context, previous_categories):
    codificador = get_codificador()
    result_sheets = {name: df.copy() for name, df in sheets.items()}
    selected = [name for name, cfg in configs.items() if cfg["selected"]]
    progress = st.progress(0, text="Preparando codificação...")

    for sheet_idx, sheet_name in enumerate(selected):
        cfg = configs[sheet_name]
        df = result_sheets[sheet_name]
        respostas = df[cfg["input_col"]].astype(str).tolist()
        cats_prev = previous_categories.get(sheet_name, [])
        cats_imp = cats_prev or cfg["categories"]
        context = cfg["context"] if cfg["type_key"] == "livre" else global_context

        def on_progress(i_local, total_local, resposta, categoria,
                        _idx=sheet_idx, _nome=sheet_name, _n=len(selected)):
            pct = (_idx + ((i_local + 1) / max(total_local, 1))) / max(_n, 1)
            progress.progress(min(pct, 1.0),
                              text=f"{_nome}: {i_local + 1}/{total_local}")

        coded = codificador.codificar_lote_modo(
            respostas,
            tipo=cfg["type_key"],
            modo=cfg["mode_key"],
            contexto_custom=context,
            categorias_imputacao=cats_imp,
            categorias_anteriores=cats_prev,
            callback_progresso=on_progress,
        )

        if "imputado" in coded:
            df[cfg["imputed_col"]] = coded["imputado"]
            df[cfg["new_col"]] = coded["novo"]
        else:
            df[cfg["output_col"]] = coded["resultado"]
        result_sheets[sheet_name] = df

    progress.progress(1.0, text="Codificação concluída.")
    return result_sheets


# ── Etapa 4 — Resultado ──────────────────────────────────────────────────────

def _step4_resultado() -> None:
    result_sheets: dict[str, pd.DataFrame] = sg("result_sheets", {})
    if not result_sheets:
        st.info("Nenhum resultado disponível ainda.")
        return

    theme.card_abrir()
    theme.titulo_secao("Frequência de categorias")

    preview_sheet = st.selectbox(
        "Aba para analisar", list(result_sheets.keys()), key="preview_sheet"
    )
    df_res = result_sheets[preview_sheet]
    cfg = sg(f"cod_cfg_{preview_sheet}", {}) or {}
    out_col = cfg.get("output_col", "Categorizado")
    if out_col not in df_res.columns:
        for c in [cfg.get("imputed_col"), cfg.get("new_col")]:
            if c and c in df_res.columns:
                out_col = c
                break

    freq = pd.Series(dtype=int)
    if out_col in df_res.columns:
        serie = df_res[out_col].dropna().astype(str).map(str.strip)
        serie = serie.str.split(";").explode().map(str.strip)
        serie = serie[serie.ne("")]
        freq = serie.value_counts()

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**Categorias criadas**")
        if not freq.empty:
            cat_df = freq.reset_index()
            cat_df.columns = ["Categoria", "Respostas"]
            cat_selecionada = st.radio(
                "Selecione uma categoria para ver as respostas",
                cat_df["Categoria"].tolist(),
                key=f"cat_sel_{preview_sheet}",
                label_visibility="collapsed",
            )
            st.dataframe(cat_df, use_container_width=True, hide_index=True, height=320)
        else:
            cat_selecionada = None
            st.caption("Nenhuma categoria detectada na coluna de saída.")

    with right, st.container(border=True):
        st.markdown("**Respostas para a categoria selecionada**")
        if cat_selecionada and out_col in df_res.columns:
            input_col = cfg.get("input_col")
            cols_show = [c for c in [input_col, out_col] if c and c in df_res.columns]
            mascara = df_res[out_col].astype(str).str.contains(
                str(cat_selecionada), case=False, na=False, regex=False
            )
            st.dataframe(
                df_res.loc[mascara, cols_show].head(200),
                use_container_width=True, hide_index=True, height=320,
            )
        else:
            st.caption("Selecione uma categoria à esquerda.")

    st.download_button(
        "Baixar planilha codificada",
        data=para_excel(result_sheets),
        file_name="base_codificada.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    theme.card_fechar()

    a, b = st.columns(2)
    with a:
        if st.button("Reconfigurar perguntas", use_container_width=True,
                     key="reconfig_btn"):
            ss("cod_step", 2)
            st.rerun()
    with b:
        if st.button("Iniciar nova codificação", use_container_width=True,
                     key="reset_btn"):
            limpar_prefixo("cod_")
            st.session_state.pop("result_sheets", None)
            ss("cod_step", 1)
            st.rerun()
