"""
ui.pipeline — Pipeline completo: base bruta → base final + tabulação.

Fluxo automatizado em 5 etapas, com 2 checkpoints de revisão humana:
  1. Upload      — base SurveyMonkey (.xlsx/.csv) + questionário (.docx)
  2. Limpeza     — IA extrai os pulos do questionário → você aprova → aplica
  3. Codificação — abertas detectadas automaticamente → IA codifica
  4. Categorias  — você revisa/renomeia as categorias criadas
  5. Base final  — merge da codificação + tabulação Excel e PowerPoint
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from core.leitura import ler_base_upload, sanitizar_para_exportacao, serie
from core.pipeline import (
    aplicar_renomeacao,
    candidatas_abertura,
    dedupe_categorias,
    freq_categorias,
    grupos_abertas,
    montar_base_final,
    notas_de_pulo,
    sugerir_remover,
)
from ui import theme
from ui.util import get_codificador, limpar_prefixo, sg, ss

_MODOS = {"Simples": "simples", "Múltipla": "multipla"}
_LABELS_ETAPAS = ["Upload", "Limpeza", "Codificação", "Categorias", "Base final"]


def render_pipeline():
    step = sg("pipe_step", 1)
    theme.indicador_etapas(step, total=5, labels=_LABELS_ETAPAS)
    if step == 1:
        _etapa1_upload()
    elif step == 2:
        _etapa2_limpeza()
    elif step == 3:
        _etapa3_codificacao()
    elif step == 4:
        _etapa4_categorias()
    elif step == 5:
        _etapa5_final()
    else:
        ss("pipe_step", 1)
        _etapa1_upload()


def _df_para_excel(sheets: dict[str, pd.DataFrame]) -> bytes:
    from io import BytesIO

    bio = BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as writer:
        for nome, df in sheets.items():
            df.to_excel(writer, sheet_name=str(nome)[:31], index=False)
    return bio.getvalue()


# ── Etapa 1 — Upload ─────────────────────────────────────────────────────────

def _etapa1_upload():
    theme.card_abrir()
    theme.titulo_secao(
        "Arquivos da pesquisa",
        "Suba a base exportada do SurveyMonkey e o questionário em Word — "
        "os pulos descritos nele guiam a limpeza",
    )

    base = st.file_uploader("Base do SurveyMonkey (.xlsx ou .csv)",
                            type=["xlsx", "csv"], key="pipe_up_base")
    quest = st.file_uploader(
        "Questionário (.docx) — opcional, mas necessário para a limpeza de pulos",
        type=["docx"], key="pipe_up_quest",
    )
    titulo = st.text_input("Título da pesquisa (usado na tabulação)",
                           value=sg("pipe_titulo", ""), key="pipe_titulo_input")
    two_line = st.checkbox("Cabeçalho em duas linhas (padrão SurveyMonkey)",
                           value=True, key="pipe_two_line")
    theme.card_fechar()

    if base is not None:
        ss("pipe_base_name", base.name)
        ss("pipe_base_bytes", base.getvalue())
    if quest is not None:
        ss("pipe_quest_name", quest.name)
        ss("pipe_quest_bytes", quest.getvalue())

    _, col_r = st.columns([2, 1])
    with col_r:
        if st.button("Avançar", type="primary", use_container_width=True,
                     disabled="pipe_base_bytes" not in st.session_state,
                     key="pipe_next1"):
            try:
                df, tipos_sm, q0_map = ler_base_upload(
                    sg("pipe_base_name"), sg("pipe_base_bytes"), two_line
                )
                from core.perguntas import detectar_perguntas
                perguntas = detectar_perguntas(df, tipos_sm, q0_map)
            except Exception as exc:
                st.error(f"Não foi possível ler a base: {exc}")
                return
            ss("pipe_df", df)
            ss("pipe_tipos_sm", tipos_sm)
            ss("pipe_q0_map", q0_map)
            ss("pipe_perguntas", perguntas)
            ss("pipe_titulo", titulo or Path(sg("pipe_base_name", "Pesquisa")).stem)
            ss("pipe_step", 2)
            st.rerun()


# ── Etapa 2 — Limpeza (checkpoint 1) ─────────────────────────────────────────

def _etapa2_limpeza():
    from core import limpeza

    df = sg("pipe_df")
    perguntas = sg("pipe_perguntas", [])

    theme.card_abrir()
    theme.titulo_secao(
        "Limpeza da base",
        "Revise as regras de pulo extraídas do questionário antes de aplicar",
    )

    c1, c2, c3 = st.columns(3)
    c1.metric("Respondentes", len(df))
    c2.metric("Colunas", len(df.columns))
    c3.metric("Perguntas detectadas", len(perguntas))

    with st.expander("Perguntas detectadas na base"):
        st.dataframe(pd.DataFrame(
            [{"Nº": p["num"], "Tipo": p["tipo"],
              "Pergunta": p["pergunta"][:120],
              "Colunas": len(p["colunas"]) + len(p.get("cols_outros", []))}
             for p in perguntas]
        ), use_container_width=True, hide_index=True)

    tem_quest = "pipe_quest_bytes" in st.session_state
    api_ok = bool(os.getenv("OPENAI_API_KEY"))

    if not tem_quest:
        st.info("Sem questionário (.docx): a limpeza fará apenas remoção de "
                "linhas vazias e duplicados. Volte à etapa 1 para anexá-lo.")
    elif not api_ok:
        st.warning("OPENAI_API_KEY não configurada — não é possível extrair "
                   "as regras do questionário.")
    elif "pipe_regras" not in st.session_state:
        if st.button("Extrair regras de pulo do questionário (IA)",
                     type="primary", key="pipe_extrair"):
            with st.spinner("Lendo o questionário e extraindo a lógica de pulos..."):
                try:
                    texto = limpeza.extrair_texto_docx(sg("pipe_quest_bytes"))
                    regras = limpeza.extrair_regras_questionario(texto, df, perguntas)
                    ss("pipe_regras", regras)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Erro na extração de regras: {exc}")

    regras = sg("pipe_regras", [])

    if regras:
        aval = limpeza.avaliar_regras(df, perguntas, regras)
        st.markdown("**Regras extraídas do questionário** — desmarque as que "
                    "não devem ser aplicadas:")
        editado = st.data_editor(
            aval,
            column_config={
                "id": st.column_config.TextColumn("Regra", disabled=True),
                "Ativa": st.column_config.CheckboxColumn("Ativa"),
                "Descrição": st.column_config.TextColumn(disabled=True, width="large"),
                "Condição": st.column_config.TextColumn(disabled=True),
                "Perguntas-alvo": st.column_config.TextColumn(disabled=True),
                "Ação": st.column_config.TextColumn(disabled=True),
                "Respondentes na condição": st.column_config.NumberColumn(disabled=True),
                "Violações (linhas)": st.column_config.NumberColumn(disabled=True),
                "Células a limpar": st.column_config.NumberColumn(disabled=True),
            },
            hide_index=True, use_container_width=True, key="pipe_regras_editor",
        )
        ativas = dict(zip(editado["id"], editado["Ativa"]))
        for r in regras:
            r["ativa"] = bool(ativas.get(r["id"], True))

        if st.button("Reextrair regras", key="pipe_reextrair"):
            st.session_state.pop("pipe_regras", None)
            st.rerun()
    elif "pipe_regras" in st.session_state:
        st.info("A IA não encontrou regras de pulo no questionário. "
                "A limpeza fará apenas a parte genérica.")

    st.divider()
    excluir_nq = st.checkbox(
        "Excluir não-qualificados da base (regras de encerramento removem a "
        "linha inteira — padrão IFec)",
        value=True, key="pipe_excluir_nq",
    )
    rem_vazias = st.checkbox("Remover linhas sem nenhuma pergunta respondida",
                             value=True, key="pipe_rem_vazias")
    rem_dup = st.checkbox("Remover respondentes duplicados (respondent_id)",
                          value=True, key="pipe_rem_dup")

    col_teste = next(
        (c for c in df.columns
         if str(c).strip().lower().startswith(("pesquisador", "entrevistador"))),
        None,
    )
    rem_teste = False
    if col_teste:
        rem_teste = st.checkbox(
            f'Remover testes de campo (coluna "{col_teste}" vazia ou "TESTE")',
            value=True, key="pipe_rem_teste",
        )

    ids_raw = st.text_area(
        "Respondentes a excluir manualmente (respondent_id — um por linha "
        "ou separados por vírgula)",
        value=sg("pipe_ids_excluir_raw", ""),
        placeholder="119096690828\n119100634613",
        key="pipe_ids_excluir_input",
    )
    ids_excluir = [t.strip() for t in ids_raw.replace(",", "\n").splitlines()
                   if t.strip()]
    if ids_excluir:
        st.caption(f"{len(ids_excluir)} ID(s) na lista de exclusão manual.")
    theme.card_fechar()

    col_a, col_b, col_c = st.columns(3)
    with col_a:
        if st.button("Voltar", use_container_width=True, key="pipe_back2"):
            ss("pipe_step", 1)
            st.rerun()
    with col_b:
        if st.button("Pular limpeza", use_container_width=True, key="pipe_skip2"):
            ss("pipe_df_limpo", df.copy())
            ss("pipe_relatorio", pd.DataFrame(
                columns=["respondente", "acao", "regra", "detalhe"]))
            ss("pipe_resumo", {"linhas_antes": len(df), "linhas_depois": len(df)})
            ss("pipe_step", 3)
            st.rerun()
    with col_c:
        if st.button("Aplicar limpeza e avançar", type="primary",
                     use_container_width=True, key="pipe_next2"):
            with st.spinner("Aplicando limpeza..."):
                ss("pipe_ids_excluir_raw", ids_raw)
                df_limpo, relatorio, resumo = limpeza.aplicar_limpeza(
                    df, perguntas, regras,
                    remover_sem_resposta=rem_vazias,
                    remover_duplicados=rem_dup,
                    col_teste=col_teste if rem_teste else None,
                    ids_excluir=ids_excluir,
                    excluir_nao_qualificados=excluir_nq,
                )
            ss("pipe_df_limpo", df_limpo)
            ss("pipe_relatorio", relatorio)
            ss("pipe_resumo", resumo)
            ss("pipe_step", 3)
            st.rerun()


# ── Etapa 3 — Codificação das abertas ────────────────────────────────────────

def _etapa3_codificacao():
    df = sg("pipe_df_limpo")
    perguntas = sg("pipe_perguntas", [])
    resumo = sg("pipe_resumo", {})
    relatorio = sg("pipe_relatorio")

    theme.card_abrir()
    theme.titulo_secao(
        "Codificação das abertas",
        "Colunas abertas detectadas automaticamente — subcolunas da mesma "
        "pergunta recebem as mesmas categorias",
    )

    if resumo:
        acoes = len(relatorio) if relatorio is not None else 0
        st.caption(
            f"Limpeza aplicada: {resumo.get('linhas_antes', '?')} → "
            f"{resumo.get('linhas_depois', '?')} respondentes, "
            f"{resumo.get('celulas_limpas', 0)} célula(s) de pulo limpas, "
            f"{acoes} ação(ões) registradas no relatório."
        )

    grupos = sg("pipe_grupos")
    if grupos is None:
        grupos = grupos_abertas(df, perguntas)
        ss("pipe_grupos", grupos)

    if not grupos:
        st.info("Nenhuma coluna aberta com respostas foi detectada na base.")
        theme.card_fechar()
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("Voltar", use_container_width=True, key="pipe_back3"):
                ss("pipe_step", 2)
                st.rerun()
        with col_b:
            if st.button("Avançar sem codificar", type="primary",
                         use_container_width=True, key="pipe_skip3"):
                ss("pipe_coded", {})
                ss("pipe_step", 5)
                st.rerun()
        return

    tabela = pd.DataFrame([{
        "Codificar": True,
        "Nº": g["num"],
        "Pergunta": g["pergunta"][:110],
        "Tipo": "Outro (semiaberta)" if g["eh_outro"] else "Aberta",
        "Subcolunas": len(g["cols"]),
        "Respostas": g["n_respostas"],
        "Modo": "Simples",
    } for g in grupos])

    editado = st.data_editor(
        tabela,
        column_config={
            "Codificar": st.column_config.CheckboxColumn("Codificar"),
            "Nº": st.column_config.TextColumn(disabled=True),
            "Pergunta": st.column_config.TextColumn(disabled=True, width="large"),
            "Tipo": st.column_config.TextColumn(disabled=True),
            "Subcolunas": st.column_config.NumberColumn(disabled=True),
            "Respostas": st.column_config.NumberColumn(disabled=True),
            "Modo": st.column_config.SelectboxColumn(
                "Modo", options=list(_MODOS.keys()),
                help="Múltipla: separa a resposta por vírgula e codifica cada parte"),
        },
        hide_index=True, use_container_width=True, key="pipe_grupos_editor",
    )

    contexto = st.text_area(
        "Contexto da pesquisa para a IA (tema, público, objetivo)",
        value=sg("pipe_contexto", ""),
        placeholder="Ex.: Pesquisa com responsáveis sobre interesse em Ensino "
                    "Médio com Curso Técnico Integrado no RJ.",
        key="pipe_contexto_input",
    )
    theme.card_fechar()

    api_ok = bool(os.getenv("OPENAI_API_KEY"))
    if not api_ok:
        st.warning("OPENAI_API_KEY não configurada — a codificação não pode rodar.")

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Voltar", use_container_width=True, key="pipe_back3b"):
            ss("pipe_step", 2)
            st.rerun()
    with col_b:
        if st.button("Iniciar codificação com IA", type="primary",
                     use_container_width=True, disabled=not api_ok,
                     key="pipe_next3"):
            ss("pipe_contexto", contexto)
            selecionados = [
                (g, _MODOS.get(linha["Modo"], "simples"))
                for g, (_, linha) in zip(grupos, editado.iterrows())
                if linha["Codificar"]
            ]
            if not selecionados:
                st.error("Selecione ao menos uma pergunta para codificar.")
                return
            _rodar_codificacao(df, selecionados, contexto)


def _rodar_codificacao(df: pd.DataFrame, selecionados: list, contexto: str):
    codificador = get_codificador()
    coded: dict[str, pd.Series] = {}
    info_grupos: list[dict] = []
    progress = st.progress(0.0, text="Preparando codificação...")

    for gi, (grupo, modo) in enumerate(selecionados):
        celulas: list[tuple] = []
        respostas: list[str] = []
        for col in grupo["cols"]:
            s = serie(df, col)
            mask = s.notna() & ~s.astype(str).str.strip().isin(["", "-", "nan"])
            for idx in df.index[mask]:
                celulas.append((idx, col))
                respostas.append(str(s.at[idx]))

        nome_curto = grupo["pergunta"][:60]

        def on_progress(i, total, resposta, categoria,
                        _gi=gi, _nome=nome_curto, _n=len(selecionados)):
            pct = (_gi + (i + 1) / max(total, 1)) / max(_n, 1)
            progress.progress(min(pct, 1.0), text=f"{_nome}: {i + 1}/{total}")

        contexto_grupo = (
            f"{contexto}\n\nPergunta do questionário: {grupo['pergunta']}\n"
            "Crie categorias temáticas curtas (máx. 4 palavras), consistentes "
            "entre respostas semelhantes."
        ).strip()

        resultado = codificador.codificar_lote_modo(
            respostas, tipo="livre", modo=modo,
            contexto_custom=contexto_grupo,
            callback_progresso=on_progress,
        )
        valores = resultado.get("resultado", [])

        for col in grupo["cols"]:
            if col not in coded:
                coded[col] = pd.Series(pd.NA, index=df.index, dtype=object)
        for (idx, col), valor in zip(celulas, valores):
            if str(valor).strip() and str(valor).strip().upper() != "SEM_RESPOSTA":
                coded[col].at[idx] = str(valor).strip()

        info_grupos.append({**grupo, "modo": modo})

    progress.progress(1.0, text="Codificação concluída.")
    n_dedupe = dedupe_categorias(coded, info_grupos)
    ss("pipe_coded", coded)
    ss("pipe_dedupe_n", n_dedupe)
    ss("pipe_grupos_codificados", info_grupos)
    ss("pipe_step", 4)
    st.rerun()


# ── Etapa 4 — Revisão de categorias (checkpoint 2) ───────────────────────────

def _etapa4_categorias():
    df = sg("pipe_df_limpo")
    coded: dict[str, pd.Series] = sg("pipe_coded", {})
    grupos = sg("pipe_grupos_codificados", [])

    theme.card_abrir()
    theme.titulo_secao(
        "Revisão das categorias",
        "Renomeie categorias para corrigir ou unir (dê o mesmo nome para "
        "unificar) — depois aprove para gerar a base final",
    )

    n_dedupe = sg("pipe_dedupe_n", 0)
    if n_dedupe:
        st.caption(
            f"{n_dedupe} menção(ões) repetidas do mesmo respondente foram "
            "removidas automaticamente (mesma categoria em mais de um subcampo "
            "da mesma pergunta)."
        )

    nomes = [f'{g["num"]} — {g["pergunta"][:80]}' for g in grupos]
    sel = st.selectbox("Pergunta codificada", nomes, key="pipe_cat_sel")
    grupo = grupos[nomes.index(sel)]

    freq = freq_categorias(coded, grupo["cols"])
    if freq.empty:
        st.info("Nenhuma categoria gerada para esta pergunta.")
    else:
        base_editor = pd.DataFrame({
            "Categoria": freq.index,
            "Respostas": freq.values,
            "Renomear para": freq.index,
        })
        editado = st.data_editor(
            base_editor,
            column_config={
                "Categoria": st.column_config.TextColumn(disabled=True),
                "Respostas": st.column_config.NumberColumn(disabled=True),
                "Renomear para": st.column_config.TextColumn(
                    help="Edite para renomear; use o mesmo nome em duas linhas "
                         "para uni-las"),
            },
            hide_index=True, use_container_width=True,
            key=f"pipe_cat_editor_{grupo['num']}",
        )

        col_l, col_r = st.columns(2)
        with col_l:
            if st.button("Aplicar renomeações desta pergunta",
                         key=f"pipe_cat_apply_{grupo['num']}"):
                mapa = {
                    str(linha["Categoria"]): str(linha["Renomear para"]).strip()
                    for _, linha in editado.iterrows()
                    if str(linha["Renomear para"]).strip()
                    and str(linha["Renomear para"]).strip() != str(linha["Categoria"])
                }
                if mapa:
                    for c in grupo["cols"]:
                        if c in coded:
                            coded[c] = aplicar_renomeacao(coded[c], mapa)
                    ss("pipe_coded", coded)
                    st.success(f"{len(mapa)} categoria(s) renomeada(s).")
                    st.rerun()
                else:
                    st.info("Nenhuma renomeação a aplicar.")
        with col_r:
            cat_ver = st.selectbox("Ver respostas da categoria",
                                   list(freq.index),
                                   key=f"pipe_cat_ver_{grupo['num']}")

        if cat_ver:
            linhas = []
            for c in grupo["cols"]:
                if c not in coded:
                    continue
                serie_orig = serie(df, c)
                mask = coded[c].astype(str).str.contains(
                    str(cat_ver), case=False, na=False, regex=False)
                for idx in df.index[mask.reindex(df.index, fill_value=False)]:
                    linhas.append({
                        "Resposta original": serie_orig.at[idx],
                        "Categoria(s)": coded[c].at[idx],
                    })
            st.dataframe(pd.DataFrame(linhas).head(200),
                         use_container_width=True, hide_index=True, height=260)

    theme.card_fechar()

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Voltar e recodificar", use_container_width=True,
                     key="pipe_back4"):
            ss("pipe_step", 3)
            st.rerun()
    with col_b:
        if st.button("Aprovar categorias e gerar base final", type="primary",
                     use_container_width=True, key="pipe_next4"):
            ss("pipe_step", 5)
            st.rerun()


# ── Etapa 5 — Base final + tabulação ─────────────────────────────────────────

def _etapa5_final():
    df = sg("pipe_df_limpo")
    coded: dict[str, pd.Series] = sg("pipe_coded", {})
    relatorio = sg("pipe_relatorio")
    titulo = sg("pipe_titulo", "Pesquisa IFec RJ")

    theme.card_abrir()
    theme.titulo_secao("Base final e tabulação")

    convencao = st.radio(
        "Convenção das colunas codificadas na base final",
        options=("original", "cod"),
        format_func=lambda v: (
            "Categorias na coluna original + verbatim em «Original_coluna» (padrão IFec)"
            if v == "original"
            else "Verbatim na coluna original + categorias em «coluna_cod»"
        ),
        key="pipe_convencao",
    )
    if ("pipe_df_final" not in st.session_state
            or sg("pipe_convencao_aplicada") != convencao):
        with st.spinner("Montando a base final..."):
            ss("pipe_df_final", montar_base_final(df, coded, convencao=convencao))
            ss("pipe_convencao_aplicada", convencao)
    df_final = sg("pipe_df_final")

    c1, c2, c3 = st.columns(3)
    c1.metric("Respondentes", len(df_final))
    c2.metric("Colunas (com codificação)", len(df_final.columns))
    c3.metric("Perguntas codificadas", len(sg("pipe_grupos_codificados", [])))

    cols_remover = st.multiselect(
        "Colunas excluídas da base final e da tabulação",
        options=[str(c) for c in df_final.columns],
        default=sugerir_remover(df_final),
        key="pipe_cols_remover",
        help="Sugestão: colunas de sistema do SurveyMonkey e de controle de campo.",
    )
    df_export = df_final.drop(columns=cols_remover) if cols_remover else df_final

    candidatas = candidatas_abertura(df_export)
    default_ab = [c for c in candidatas
                  if str(c).strip().lower().startswith(("localização", "localizacao"))]
    aberturas = st.multiselect(
        "Aberturas (cruzamentos) — cada tabela sai com Total + uma coluna por valor",
        options=candidatas,
        default=default_ab,
        key="pipe_aberturas",
    )
    periodo = st.text_input(
        "Período do campo (aparece no cabeçalho do Excel e no PowerPoint)",
        value=sg("pipe_periodo", ""),
        placeholder="Ex.: 01/04/2026 a 22/05/2026",
        key="pipe_periodo_input",
    )

    st.download_button(
        "Baixar base final (.xlsx)",
        data=_df_para_excel({"Base final": sanitizar_para_exportacao(df_export)}),
        file_name="base_final.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    if relatorio is not None and len(relatorio) > 0:
        st.download_button(
            "Baixar relatório de limpeza (.xlsx)",
            data=_df_para_excel({"Relatório de limpeza": relatorio}),
            file_name="relatorio_limpeza.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    st.divider()
    st.markdown("**Tabulação automática**")

    if st.button("Gerar tabulação (Excel + PowerPoint)", type="primary",
                 use_container_width=True, key="pipe_gerar_tab"):
        from core.excel import exportar_excel
        from core.perguntas import detectar_perguntas

        ss("pipe_periodo", periodo)
        df_clean = sanitizar_para_exportacao(df_export)
        with st.spinner("Detectando perguntas e gerando a tabulação..."):
            perguntas_tab = detectar_perguntas(
                df_clean, sg("pipe_tipos_sm", {}), sg("pipe_q0_map", {})
            )
            # Aberturas não devem virar perguntas tabuladas (o título pode
            # ter sido higienizado — compara também pelas colunas)
            ab_set = set(aberturas)
            perguntas_tab = [
                p for p in perguntas_tab
                if p["pergunta"] not in ab_set
                and not (len(p["colunas"]) == 1 and p["colunas"][0] in ab_set)
            ]
            ss("pipe_n_notas", notas_de_pulo(
                perguntas_tab, sg("pipe_regras", []) or [],
                sg("pipe_perguntas", []) or [],
            ))
            with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
                path_xlsx = tmp.name
            try:
                exportar_excel(df_clean, perguntas_tab, saida=path_xlsx,
                               titulo=titulo, total_respostas=len(df_clean),
                               aberturas_cols=aberturas or None,
                               periodo=periodo or None)
                ss("pipe_tab_xlsx", Path(path_xlsx).read_bytes())
            finally:
                Path(path_xlsx).unlink(missing_ok=True)
            try:
                from core.ppt import gerar_ppt
                with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as tmp:
                    path_ppt = tmp.name
                try:
                    gerar_ppt(df_clean, perguntas_tab, saida=path_ppt,
                              titulo=titulo, periodo=periodo or "")
                    ss("pipe_tab_ppt", Path(path_ppt).read_bytes())
                finally:
                    Path(path_ppt).unlink(missing_ok=True)
            except Exception as exc:
                ss("pipe_tab_ppt", None)
                st.warning(f"PowerPoint não gerado: {exc}")
        st.rerun()

    if sg("pipe_tab_xlsx"):
        if sg("pipe_n_notas"):
            st.caption(f"Notas de pulo (das regras do questionário) adicionadas "
                       f"a {sg('pipe_n_notas')} pergunta(s).")
        st.download_button(
            "Baixar tabulação (.xlsx)",
            data=sg("pipe_tab_xlsx"),
            file_name="tabulacao.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    if sg("pipe_tab_ppt"):
        st.download_button(
            "Baixar apresentação (.pptx)",
            data=sg("pipe_tab_ppt"),
            file_name="tabulacao.pptx",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            use_container_width=True,
        )

    theme.card_fechar()

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Voltar às categorias", use_container_width=True,
                     key="pipe_back5"):
            for k in ("pipe_df_final", "pipe_tab_xlsx", "pipe_tab_ppt"):
                st.session_state.pop(k, None)
            ss("pipe_step", 4)
            st.rerun()
    with col_b:
        if st.button("Iniciar novo processamento", use_container_width=True,
                     key="pipe_reset"):
            limpar_prefixo("pipe_")
            ss("pipe_step", 1)
            st.rerun()
