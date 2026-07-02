"""Testes de core.perguntas — detecção e classificação de perguntas."""

import pandas as pd

from core.perguntas import (
    detectar_grid,
    detectar_perguntas,
    detectar_tipo,
    eh_coluna_outro,
    limpar_rotulo_opcao,
    limpar_rotulo_pergunta,
    nota_padrao,
    prefixo_pergunta,
)


class TestHigieneRotulos:
    def test_titulo_remove_sufixos_operacionais(self):
        casos = {
            "Qual sua escola? (RESPOSTA ÚNICA)": "Qual sua escola?",
            "Quais cursos? (RESPOSTA MÚLTIPLA - ESTIMULADA)": "Quais cursos?",
            "Por quê? (RESPOSTA ABERTA)": "Por quê?",
            "Cite escolas (ESPONTÂNEA)": "Cite escolas",
            "Avalie os itens (MOSTRAR O TABLET) a seguir":
                "Avalie os itens a seguir",
            "Cite motivos (ATÉ TRÊS RESPOSTAS – ESPONTÂNEA)": "Cite motivos",
        }
        for bruto, limpo in casos.items():
            assert limpar_rotulo_pergunta(bruto) == limpo

    def test_titulo_sem_sufixo_intacto(self):
        assert limpar_rotulo_pergunta("Renda (mensal)") == "Renda (mensal)"

    def test_opcao_remove_encerre(self):
        assert (
            limpar_rotulo_opcao(
                "Pública (do governo) (AGRADEÇA E ENCERRE A PESQUISA)")
            == "Pública (do governo)"
        )
        assert (
            limpar_rotulo_opcao(
                "Acho que não prepara adequadamente para o vestibular (ENCERRE)")
            == "Acho que não prepara adequadamente para o vestibular"
        )

    def test_opcao_follow_up_volta_a_opcao_mae(self):
        assert limpar_rotulo_opcao("Não. Por quê?") == "Não"
        assert limpar_rotulo_opcao("Sim") == "Sim"

    def test_detectar_perguntas_limpa_titulo(self):
        col = "Você estuda em escola particular? (RESPOSTA ÚNICA)"
        df = pd.DataFrame({col: ["Sim", "Não", "Sim"]})
        perguntas = detectar_perguntas(df, {col: "RU"}, {col: col})
        assert perguntas[0]["pergunta"] == "Você estuda em escola particular?"
        # As colunas continuam com o nome bruto da base
        assert perguntas[0]["colunas"] == [col]


class TestPrefixoPergunta:
    def test_interrogacao(self):
        assert prefixo_pergunta("Qual curso?Cabeleireiro") == "Qual curso?"

    def test_reticencias_unicode(self):
        assert prefixo_pergunta("A escola é…Pública (do governo)") == "A escola é…"

    def test_reticencias_tres_pontos(self):
        assert prefixo_pergunta("A escola é...Privada") == "A escola é..."

    def test_reticencias_sem_opcao_nao_corta(self):
        # minúscula após reticências → não é opção
        assert prefixo_pergunta("continua…assim") == "continua…assim"

    def test_dois_pontos_final(self):
        assert prefixo_pergunta("Comentário:") == "Comentário:"

    def test_coluna_autonoma_nao_divide_em_parentese(self):
        assert prefixo_pergunta("Renda (mensal)") == "Renda (mensal)"


class TestEhColunaOutro:
    def test_outro_apos_interrogacao(self):
        assert eh_coluna_outro("Qual atividade?Outro (especifique)")

    def test_outro_final(self):
        assert eh_coluna_outro("Outro. Qual?")

    def test_nao_outro(self):
        assert not eh_coluna_outro("Qual sua idade")


class TestDetectarGrid:
    def test_grid_escala_compartilhada(self, df_grid):
        assert detectar_grid(df_grid, list(df_grid.columns))

    def test_uma_coluna_nao_e_grid(self, df_grid):
        assert not detectar_grid(df_grid, [df_grid.columns[0]])

    def test_valores_diferentes_nao_e_grid(self):
        df = pd.DataFrame({
            "A": ["maçã", "banana", "uva", "pera"],
            "B": ["azul", "verde", "roxo", "preto"],
        })
        assert not detectar_grid(df, ["A", "B"])


class TestDetectarTipo:
    def test_nps_por_texto(self, base_sm):
        df, tipos_sm, _ = base_sm
        col = "Em uma escala de 0 a 10, qual a probabilidade de recomendar o Sesc?"
        assert detectar_tipo(df, col, [col], tipos_sm) == "NPS"

    def test_media_por_texto(self, base_sm):
        df, tipos_sm, _ = base_sm
        col = "Quantas vezes você visitou?"
        assert detectar_tipo(df, col, [col], tipos_sm) == "MEDIA"

    def test_ru_via_tipos_sm(self, base_sm):
        df, tipos_sm, _ = base_sm
        col = "Você já visitou o Sesc?"
        assert detectar_tipo(df, col, [col], tipos_sm) == "RU"

    def test_coluna_sistema_ignorada(self, base_sm):
        df, tipos_sm, _ = base_sm
        assert detectar_tipo(df, "respondent_id", ["respondent_id"], tipos_sm) == "IGNORAR"

    def test_fallback_aberta_alta_variedade(self):
        df = pd.DataFrame({"Opinião": [f"resposta única {i}" for i in range(20)]})
        assert detectar_tipo(df, "Opinião", ["Opinião"]) == "ABERTA"

    def test_fallback_ru_baixa_variedade(self):
        df = pd.DataFrame({"Gênero": ["M", "F"] * 10})
        assert detectar_tipo(df, "Gênero", ["Gênero"]) == "RU"


class TestDetectarPerguntas:
    def test_numero_e_ordem(self, perguntas_sm):
        # Numeração sem zero à esquerda (padrão IFec): P1, P2, ...
        nums = [p["num"] for p in perguntas_sm]
        assert nums == ["P1", "P2", "P3", "P4", "P5"]

    def test_tipos_detectados(self, perguntas_sm):
        tipos = {p["pergunta"]: p["tipo"] for p in perguntas_sm}
        assert tipos["Você já visitou o Sesc?"] == "RU"
        assert tipos["Em uma escala de 0 a 10, qual a probabilidade de recomendar o Sesc?"] == "NPS"
        assert tipos["Quais atividades você pratica?"] == "RM"
        assert tipos["Por que você gostou?"] == "ABERTA"
        assert tipos["Quantas vezes você visitou?"] == "MEDIA"

    def test_colunas_sistema_ausentes(self, perguntas_sm):
        textos = [p["pergunta"] for p in perguntas_sm]
        assert "respondent_id" not in textos
        assert "Pesquisador:" not in textos

    def test_rm_agrupa_opcoes_e_outro(self, perguntas_sm):
        rm = next(p for p in perguntas_sm if p["tipo"] == "RM")
        assert len(rm["colunas"]) == 2
        assert len(rm["cols_outros"]) == 1
        assert "Outro" in rm["cols_outros"][0]

    def test_col_cod_prioridade_1_sufixo(self, base_sm):
        df, tipos_sm, q0_map = base_sm
        col_outro = "Quais atividades você pratica?Outro (especifique)"
        df = df.copy()
        df[col_outro + "_cod"] = None
        perguntas = detectar_perguntas(df, tipos_sm, q0_map)
        rm = next(p for p in perguntas if p["tipo"] == "RM")
        assert rm["col_cod"] == col_outro + "_cod"

    def test_col_cod_prioridade_3_propria_coluna(self, perguntas_sm):
        # Sem coluna _cod, a própria coluna "Outro" carrega as categorias
        rm = next(p for p in perguntas_sm if p["tipo"] == "RM")
        assert rm["col_cod"] == rm["cols_outros"][0]

    def test_pergunta_100_aberta_com_subcampos(self):
        df = pd.DataFrame({
            "Cite 3 características1:": ["boa", "grande", None],
            "Cite 3 características2:": ["bonita", None, None],
        })
        tipos_sm = {c: "ABERTA" for c in df.columns}
        q0_map = {c: "Cite 3 características" for c in df.columns}
        perguntas = detectar_perguntas(df, tipos_sm, q0_map)
        assert len(perguntas) == 1
        p = perguntas[0]
        assert p["tipo"] == "ABERTA"
        assert p["colunas"] == list(df.columns)
        assert p["cols_cod"] == []

    def test_grid_detectado(self, df_grid):
        q0 = {c: "Avalie os itens" for c in df_grid.columns}
        tipos = {c: "RM" for c in df_grid.columns}
        perguntas = detectar_perguntas(df_grid, tipos, q0)
        assert len(perguntas) == 1
        assert perguntas[0]["tipo"] == "GRID"

    def test_nota_nao_soube_avaliar(self):
        df = pd.DataFrame({
            "Como avalia?": ["Bom", "Não soube avaliar", "Ótimo", "Bom"],
        })
        perguntas = detectar_perguntas(df, {"Como avalia?": "RU"},
                                       {"Como avalia?": "Como avalia?"})
        assert "Não soube avaliar" in perguntas[0]["nota"]

    def test_nota_padrao(self):
        assert nota_padrao("RU") == "Pergunta com resposta única."
        assert nota_padrao("XXX") == ""

    def test_ignora_colunas_cod_e_original(self, base_sm):
        df, tipos_sm, q0_map = base_sm
        df = df.copy()
        df["Original_backup"] = "x"
        df["alguma_cod"] = "y"
        perguntas = detectar_perguntas(df, tipos_sm, q0_map)
        textos = [p["pergunta"] for p in perguntas]
        assert "Original_backup" not in textos
        assert "alguma_cod" not in textos
