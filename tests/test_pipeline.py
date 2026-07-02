"""Testes de core.pipeline — lógica do pipeline completo."""

import pandas as pd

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


class TestGruposAbertas:
    def test_grupo_por_pergunta(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        grupos = grupos_abertas(df, perguntas_sm)
        textos = [g["pergunta"] for g in grupos]
        assert "Quais atividades você pratica?" in textos  # Outro
        assert "Por que você gostou?" in textos            # aberta

    def test_eh_outro_flag(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        grupos = grupos_abertas(df, perguntas_sm)
        por_texto = {g["pergunta"]: g for g in grupos}
        assert por_texto["Quais atividades você pratica?"]["eh_outro"] is True
        assert por_texto["Por que você gostou?"]["eh_outro"] is False

    def test_conta_respostas(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        grupos = grupos_abertas(df, perguntas_sm)
        por_texto = {g["pergunta"]: g for g in grupos}
        assert por_texto["Quais atividades você pratica?"]["n_respostas"] == 2
        assert por_texto["Por que você gostou?"]["n_respostas"] == 5

    def test_sem_respostas_omitido(self):
        df = pd.DataFrame({"Q?Outro": [None, None]})
        perguntas = [{"num": "P01", "pergunta": "Q?", "tipo": "RU",
                      "colunas": [], "cols_outros": ["Q?Outro"]}]
        assert grupos_abertas(df, perguntas) == []


class TestDedupeCategorias:
    def test_remove_repetidas_do_mesmo_respondente(self):
        coded = {
            "C1": pd.Series(["Bom", "Ruim"], index=[0, 1]),
            "C2": pd.Series(["Bom", None], index=[0, 1]),
        }
        grupos = [{"cols": ["C1", "C2"]}]
        removidas = dedupe_categorias(coded, grupos)
        assert removidas == 1
        assert pd.isna(coded["C2"].at[0])
        assert coded["C1"].at[0] == "Bom"

    def test_multivalor_parcial(self):
        coded = {
            "C1": pd.Series(["Bom, Barato"], index=[0]),
            "C2": pd.Series(["Bom, Bonito"], index=[0]),
        }
        removidas = dedupe_categorias(coded, [{"cols": ["C1", "C2"]}])
        assert removidas == 1
        assert coded["C2"].at[0] == "Bonito"


class TestAplicarRenomeacao:
    def test_renomeia_tokens(self):
        s = pd.Series(["Bom, Otimo", "Otimo", None])
        out = aplicar_renomeacao(s, {"Otimo": "Ótimo"})
        assert out.iloc[0] == "Bom, Ótimo"
        assert out.iloc[1] == "Ótimo"
        assert pd.isna(out.iloc[2])

    def test_uniao_de_categorias_deduplica(self):
        s = pd.Series(["Bom, Legal"])
        out = aplicar_renomeacao(s, {"Legal": "Bom"})
        assert out.iloc[0] == "Bom"


class TestFreqCategorias:
    def test_conta_tokens(self):
        coded = {"C1": pd.Series(["A, B", "A", None])}
        freq = freq_categorias(coded, ["C1"])
        assert freq["A"] == 2
        assert freq["B"] == 1


class TestMontarBaseFinal:
    def test_insere_cod_apos_original(self):
        df = pd.DataFrame({"X": [1], "Y": [2]})
        coded = {"X": pd.Series(["cat"], index=[0])}
        final = montar_base_final(df, coded)
        assert list(final.columns) == ["X", "X_cod", "Y"]
        assert final["X_cod"].iloc[0] == "cat"

    def test_coluna_ausente_ignorada(self):
        df = pd.DataFrame({"X": [1]})
        final = montar_base_final(df, {"Z": pd.Series(["c"], index=[0])})
        assert list(final.columns) == ["X"]

    def test_convencao_original(self):
        # Padrão manual IFec: categorias na coluna original,
        # verbatim preservado em Original_<coluna>
        df = pd.DataFrame({"X": ["texto livre"], "Y": [2]})
        coded = {"X": pd.Series(["Categoria A"], index=[0])}
        final = montar_base_final(df, coded, convencao="original")
        assert list(final.columns) == ["X", "Original_X", "Y"]
        assert final["X"].iloc[0] == "Categoria A"
        assert final["Original_X"].iloc[0] == "texto livre"

    def test_convencao_original_coluna_ausente(self):
        df = pd.DataFrame({"X": [1]})
        final = montar_base_final(
            df, {"Z": pd.Series(["c"], index=[0])}, convencao="original"
        )
        assert list(final.columns) == ["X"]


class TestSugestoes:
    def test_sugerir_remover(self):
        df = pd.DataFrame(columns=[
            "respondent_id", "collector_id", "Pesquisador: nome", "Pergunta?",
        ])
        out = sugerir_remover(df)
        assert "collector_id" in out
        assert "Pesquisador: nome" in out
        assert "Pergunta?" not in out

    def test_candidatas_abertura(self):
        df = pd.DataFrame({
            "respondent_id": ["1", "2", "3"],
            "Local": ["A", "B", "A"],
            "Aberta_cod": ["x", "y", "z"],
            "Única": ["s", "s", "s"],
        })
        out = candidatas_abertura(df)
        assert out == ["Local"]  # _cod, id e coluna com 1 valor ficam fora


class TestNotasDePulo:
    def test_anexa_nota(self):
        perguntas_orig = [
            {"num": "P01", "pergunta": "Tem filhos?"},
            {"num": "P02", "pergunta": "Quantos filhos?"},
        ]
        perguntas_tab = [
            {"num": "P01", "pergunta": "Quantos filhos?", "nota": "Média das respostas."},
        ]
        regras = [{
            "id": "R1", "tipo": "pulo", "ativa": True,
            "descricao": "x", "se_pergunta": "P01",
            "se_valores": ["Não"], "perguntas_alvo": ["P02"],
        }]
        n = notas_de_pulo(perguntas_tab, regras, perguntas_orig)
        assert n == 1
        assert 'não aplicada a quem respondeu "Não"' in perguntas_tab[0]["nota"]
        assert perguntas_tab[0]["nota"].startswith("Média das respostas.")

    def test_encerramento_e_inativa_ignoradas(self):
        perguntas_orig = [
            {"num": "P01", "pergunta": "A?"},
            {"num": "P02", "pergunta": "B?"},
        ]
        perguntas_tab = [{"num": "P01", "pergunta": "B?", "nota": ""}]
        regras = [
            {"id": "R1", "tipo": "encerramento", "ativa": True, "descricao": "x",
             "se_pergunta": "P01", "se_valores": ["Não"], "perguntas_alvo": ["P02"]},
            {"id": "R2", "tipo": "pulo", "ativa": False, "descricao": "y",
             "se_pergunta": "P01", "se_valores": ["Sim"], "perguntas_alvo": ["P02"]},
        ]
        assert notas_de_pulo(perguntas_tab, regras, perguntas_orig) == 0
