"""Testes de core.leitura — cabeçalho SurveyMonkey em 2 linhas."""

from io import BytesIO

import pandas as pd
import pytest

from core.leitura import (
    colunas,
    deduplicar_nomes,
    ler_base_upload,
    sanitizar_para_exportacao,
    serie,
    set_header,
)


class TestSetHeader:
    def test_combina_linha0_e_linha1(self, base_sm_raw):
        df, _, _ = set_header(base_sm_raw)
        assert "Quais atividades você pratica?Esporte" in df.columns
        assert "Quais atividades você pratica?Cultura" in df.columns

    def test_remove_sufixo_response(self, base_sm_raw):
        df, _, _ = set_header(base_sm_raw)
        # "Response" e "Open-Ended Response" são removidos do nome combinado
        assert "Você já visitou o Sesc?" in df.columns
        assert "Por que você gostou?" in df.columns
        assert not any("Open-Ended" in c for c in df.columns)

    def test_dados_comecam_na_linha_2(self, base_sm_raw):
        df, _, _ = set_header(base_sm_raw)
        assert len(df) == 8
        assert df["respondent_id"].iloc[0] == "101"

    def test_tipos_sm(self, base_sm_raw):
        _, tipos_sm, _ = set_header(base_sm_raw)
        assert tipos_sm["Você já visitou o Sesc?"] == "RU"
        assert tipos_sm["Por que você gostou?"] == "ABERTA"
        assert tipos_sm["Quais atividades você pratica?Esporte"] == "RM"

    def test_q0_map_forward_fill(self, base_sm_raw):
        _, _, q0_map = set_header(base_sm_raw)
        # As três colunas de opção compartilham o texto da linha 0
        assert q0_map["Quais atividades você pratica?Esporte"] == \
            "Quais atividades você pratica?"
        assert q0_map["Quais atividades você pratica?Cultura"] == \
            "Quais atividades você pratica?"
        assert q0_map["Quais atividades você pratica?Outro (especifique)"] == \
            "Quais atividades você pratica?"

    def test_linha1_terminada_em_dois_pontos_e_aberta(self):
        raw = pd.DataFrame([
            ["Cite 3 características", None],
            ["1:", "2:"],
            ["boa", "bonita"],
        ])
        _, tipos_sm, _ = set_header(raw)
        assert all(t == "ABERTA" for t in tipos_sm.values())

    def test_remove_colchetes(self):
        raw = pd.DataFrame([
            ["Pergunta [obrigatória]?"],
            ["Response"],
            ["Sim"],
        ])
        df, _, _ = set_header(raw)
        assert list(df.columns) == ["Pergunta?"]


class TestDeduplicarNomes:
    def test_sem_duplicatas(self):
        assert deduplicar_nomes(["A", "B"]) == ["A", "B"]

    def test_duplicatas_simples(self):
        assert deduplicar_nomes(["A", "A", "A"]) == ["A", "A.1", "A.2"]

    def test_colisao_com_nome_existente(self):
        # "X.1" já existe na base — o sufixo não pode colidir
        resultado = deduplicar_nomes(["X", "X.1", "X"])
        assert len(set(resultado)) == 3
        assert resultado[0] == "X"
        assert resultado[1] == "X.1"


class TestLerBaseUpload:
    def test_xlsx_duas_linhas(self, base_sm_raw):
        bio = BytesIO()
        base_sm_raw.to_excel(bio, header=False, index=False)
        df, tipos_sm, q0_map = ler_base_upload("base.xlsx", bio.getvalue(), True)
        assert "Você já visitou o Sesc?" in df.columns
        assert tipos_sm
        assert q0_map

    def test_csv_uma_linha(self):
        csv = "col_a,col_b,col_a\n1,2,3\n4,5,6\n"
        df, tipos_sm, q0_map = ler_base_upload("dados.csv", csv.encode(), False)
        assert len(df) == 2
        assert len(set(df.columns)) == 3  # deduplicado
        assert tipos_sm == {} and q0_map == {}


class TestSerieColunas:
    def test_serie_coluna_duplicada(self):
        df = pd.DataFrame([[1, 2], [3, 4]], columns=["A", "A"])
        s = serie(df, "A")
        assert isinstance(s, pd.Series)
        assert list(s) == [1, 3]

    def test_colunas_desduplica(self):
        df = pd.DataFrame([[1, 2, 5], [3, 4, 6]], columns=["A", "A", "B"])
        out = colunas(df, ["A", "B"])
        assert list(out.columns) == ["A", "B"]
        assert list(out["A"]) == [1, 3]


class TestSanitizar:
    def test_multiindex_e_duplicatas(self):
        df = pd.DataFrame([[1, 2]], columns=["X", "X"])
        clean = sanitizar_para_exportacao(df)
        assert list(clean.columns) == ["X", "X_1"]

    def test_nao_altera_original(self):
        df = pd.DataFrame({"A": [1]})
        clean = sanitizar_para_exportacao(df)
        assert clean is not df
