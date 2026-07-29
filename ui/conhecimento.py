"""
ui.conhecimento — Base de conhecimento: envie codificações validadas para a
IA consultar (file_search da OpenAI) nas próximas codificações, mantendo o
padrão já usado. A base pode crescer sem inflar o prompt de cada requisição
— a OpenAI busca e injeta só os trechos relevantes no momento da chamada.
"""

from __future__ import annotations

import streamlit as st

from core.conhecimento import COLUNAS_OBRIGATORIAS
from core.config import pasta_conhecimento
from ui import theme
from ui.util import get_conhecimento


def _resumo_sincronizacao(resultado: dict) -> None:
    n_env = len(resultado["enviados"])
    n_atu = len(resultado["atualizados"])
    n_ok = len(resultado["ja_atualizados"])
    if n_env or n_atu:
        partes = []
        if n_env:
            partes.append(f"{n_env} novo(s)")
        if n_atu:
            partes.append(f"{n_atu} atualizado(s)")
        if n_ok:
            partes.append(f"{n_ok} já estava(m) em dia")
        st.success("Sincronizado: " + ", ".join(partes) + ".")
    elif n_ok:
        st.info(f"Pasta já sincronizada — {n_ok} arquivo(s) em dia.")
    else:
        st.info("Nenhuma planilha (.xlsx/.csv) encontrada na pasta.")
    for erro in resultado["erros"]:
        st.error(erro)


def render_conhecimento() -> None:
    api_ok = theme.api_configurada()
    conhecimento = get_conhecimento()

    theme.card_abrir()
    theme.titulo_secao(
        "Pasta de conhecimento do projeto",
        "Coloque as planilhas de codificação validadas nesta pasta uma vez — "
        "toda pesquisa nova já começa com a base de conhecimento pronta",
    )

    pasta = pasta_conhecimento()
    st.code(str(pasta), language=None)
    st.caption(
        "Para apontar para outra pasta (ex.: uma pasta de rede já existente), "
        "defina CONHECIMENTO_PASTA no .env. Arquivos novos aqui entram "
        "automaticamente na primeira codificação de cada sessão do app; use o "
        "botão abaixo para sincronizar na hora ou reenviar um arquivo editado."
    )

    forcar = st.checkbox(
        "Reenviar mesmo os arquivos já sincronizados (use se algum foi editado)",
        value=False, key="conhec_forcar",
    )
    if st.button("Sincronizar pasta agora", disabled=not api_ok, key="conhec_sync"):
        with st.spinner("Lendo a pasta e sincronizando..."):
            resultado = conhecimento.sincronizar_pasta(forcar=forcar)
        _resumo_sincronizacao(resultado)
        st.rerun()

    theme.card_fechar()

    theme.card_abrir()
    theme.titulo_secao(
        "Resumo de estilo",
        "Guia curto — gerado pela IA a partir de uma amostra da pasta acima — "
        "do padrão de codificação da equipe (granularidade, consolidação de "
        "sinônimos, nomenclatura). Entra em toda codificação com custo fixo e "
        "pequeno, mesmo para perguntas de assunto novo — complementa a busca "
        "por casos parecidos, não substitui",
    )

    if st.button("Gerar/atualizar resumo com IA", disabled=not api_ok,
                 key="conhec_gerar_resumo"):
        with st.spinner("Analisando a base e escrevendo o resumo..."):
            try:
                conhecimento.gerar_resumo_estilo()
                st.session_state.pop("conhec_resumo_texto", None)
                st.success("Resumo atualizado.")
            except Exception as exc:
                st.error(f"Não foi possível gerar o resumo: {exc}")
        st.rerun()

    texto_resumo = st.text_area(
        "Resumo (pode editar manualmente)",
        value=conhecimento.resumo_estilo(), height=180,
        placeholder="Ainda não gerado — clique em \"Gerar/atualizar resumo com IA\" "
                    "acima (precisa de arquivos na pasta de conhecimento).",
        key="conhec_resumo_texto",
    )
    if st.button("Salvar edição", key="conhec_salvar_resumo"):
        conhecimento.salvar_resumo_estilo(texto_resumo)
        st.success("Resumo salvo.")
        st.rerun()

    theme.card_fechar()

    theme.card_abrir()
    theme.titulo_secao(
        "Enviar planilhas avulsas",
        "Alternativa ao passo acima — sobe direto pelo navegador, sem "
        "precisar de acesso à pasta do projeto",
    )

    if not api_ok:
        st.warning("Configure OPENAI_API_KEY em Secrets para habilitar a base de conhecimento.")

    with st.expander("Formatos aceitos"):
        st.caption(
            "**Planilha própria da biblioteca** — colunas: "
            + ", ".join(COLUNAS_OBRIGATORIAS)
        )
        st.caption(
            "**Saída da tela Codificador** — pode enviar o arquivo exportado direto: "
            "1ª coluna `respondent_id`, 2ª coluna a pergunta (cabeçalho = texto da "
            "pergunta, valores = resposta), demais colunas a(s) categoria(s) "
            "(Categorizado, ou imputado/novo da semiaberta). Uma aba por pergunta, "
            "como o Codificador já gera — não precisa reformatar nada."
        )

    arquivos = st.file_uploader(
        "Planilhas de codificações validadas (.xlsx ou .csv)",
        type=["xlsx", "csv"], accept_multiple_files=True,
        disabled=not api_ok, key="conhec_upload",
    )

    if arquivos and st.button("Enviar para a base de conhecimento", type="primary",
                              disabled=not api_ok, key="conhec_enviar"):
        ok, total_linhas, erros = 0, 0, []
        with st.spinner("Enviando e processando..."):
            for arq in arquivos:
                try:
                    info = conhecimento.enviar_planilha(arq.name, arq.getvalue())
                    ok += 1
                    total_linhas += info.get("linhas", 0)
                except Exception as exc:
                    erros.append(f"{arq.name}: {exc}")
        if ok:
            st.success(f"{ok} arquivo(s) enviado(s) — {total_linhas} exemplo(s) "
                       "adicionados à base de conhecimento.")
        for erro in erros:
            st.error(erro)
        if ok:
            st.rerun()

    theme.card_fechar()

    theme.card_abrir()
    theme.titulo_secao("Arquivos na base de conhecimento")

    if not api_ok:
        st.info("Configure a API para ver os arquivos já enviados.")
    else:
        try:
            arquivos_atuais = conhecimento.listar_arquivos()
        except Exception as exc:
            arquivos_atuais = []
            st.error(f"Não foi possível listar os arquivos: {exc}")

        if not arquivos_atuais:
            st.info("Nenhum arquivo enviado ainda.")
        else:
            for item in arquivos_atuais:
                col_nome, col_status, col_acao = st.columns([3, 1, 1])
                col_nome.write(item["nome"])
                col_status.caption(item["status"])
                if col_acao.button("Remover", key=f"conhec_rm_{item['arquivo_id']}"):
                    conhecimento.remover_arquivo(item["arquivo_id"])
                    st.rerun()
            st.caption(f"Vector store: {conhecimento.nome}")

    theme.card_fechar()
