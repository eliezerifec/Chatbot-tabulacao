"""Testes de core.excel — exportação da tabulação para Excel."""

import pandas as pd
import pytest
from openpyxl import load_workbook

from core.excel import exportar_excel, nome_de_aba_seguro


@pytest.fixture
def excel_gerado(tmp_path, base_sm, perguntas_sm):
    df, _, _ = base_sm
    saida = tmp_path / "tab.xlsx"
    exportar_excel(df, perguntas_sm, str(saida), titulo="Pesquisa Teste")
    return load_workbook(str(saida)), df


class TestExportarExcel:
    def test_abas_padrao(self, excel_gerado):
        wb, _ = excel_gerado
        assert wb.sheetnames == ["Tab", "Base"]

    def test_cabecalho(self, excel_gerado):
        wb, df = excel_gerado
        ws = wb["Tab"]
        assert ws.cell(row=1, column=1).value == "Pesquisa Teste"
        assert ws.cell(row=2, column=1).value == f"Total de respostas obtidas: {len(df)}"

    def test_perguntas_presentes(self, excel_gerado):
        wb, _ = excel_gerado
        valores = [
            str(c.value) for row in wb["Tab"].iter_rows() for c in row if c.value
        ]
        assert any(v.startswith("P1.") for v in valores)
        assert any(v.startswith("P5.") for v in valores)
        assert any("Promotores" in v for v in valores)  # bloco NPS

    def test_aba_base_tem_dados(self, excel_gerado):
        wb, df = excel_gerado
        ws = wb["Base"]
        assert ws.max_row == len(df) + 1
        assert ws.cell(row=1, column=1).value == "respondent_id"

    def test_aberturas_criam_colunas_extras(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "tab_ab.xlsx"
        exportar_excel(df, perguntas_sm, str(saida),
                       aberturas_cols=["Você já visitou o Sesc?"])
        wb = load_workbook(str(saida))
        valores = [
            str(c.value) for row in wb["Tab"].iter_rows(max_row=30) for c in row if c.value
        ]
        # Cabeçalhos das aberturas: "Não" e "Sim" aparecem como coluna
        assert "Não" in valores and "Sim" in valores

    def test_filtro_cols_gera_abas(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "tab_f.xlsx"
        exportar_excel(df, perguntas_sm, str(saida),
                       filtro_cols=["Você já visitou o Sesc?"])
        wb = load_workbook(str(saida))
        assert "Sim" in wb.sheetnames and "Não" in wb.sheetnames

    def test_filtro_col_legado(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "tab_fl.xlsx"
        exportar_excel(df, perguntas_sm, str(saida),
                       filtro_col="Você já visitou o Sesc?")
        wb = load_workbook(str(saida))
        assert "Sim" in wb.sheetnames

    def test_pergunta_inativa_omitida(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        perguntas = [dict(p) for p in perguntas_sm]
        perguntas[0]["ativo"] = False
        saida = tmp_path / "tab_i.xlsx"
        exportar_excel(df, perguntas, str(saida))
        wb = load_workbook(str(saida))
        valores = [
            str(c.value) for row in wb["Tab"].iter_rows() for c in row if c.value
        ]
        assert not any(v.startswith("P1.") for v in valores)
        assert any(v.startswith("P2.") for v in valores)


class TestCabecalhoRodape:
    def test_periodo_no_cabecalho(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "tab_p.xlsx"
        exportar_excel(df, perguntas_sm, str(saida), titulo="Pesquisa Teste",
                       periodo="01/03/2026 a 15/03/2026")
        ws = load_workbook(str(saida))["Tab"]
        assert ws.cell(row=2, column=1).value == (
            f"Período do campo: 01/03/2026 a 15/03/2026 - "
            f"Total de respostas obtidas: {len(df)}"
        )

    def test_rodape_padrao_nao_abertas(self, excel_gerado):
        wb, _ = excel_gerado
        valores = [
            str(c.value) for row in wb["Tab"].iter_rows(max_row=10)
            for c in row if c.value
        ]
        assert any(
            v.startswith("Todas as perguntas não abertas foram obrigatórias.")
            for v in valores
        )


class TestGridMedia:
    def test_linha_media_apos_distribuicao(self, tmp_path, df_grid):
        perguntas = [{
            "num": "P1", "pergunta": "Avalie os itens", "tipo": "GRID",
            "colunas": list(df_grid.columns), "cols_outros": [],
            "col_cod": None, "nota": "", "ativo": True,
        }]
        saida = tmp_path / "tab_g.xlsx"
        exportar_excel(df_grid, perguntas, str(saida))
        ws = load_workbook(str(saida))["Tab"]
        col_a = [str(c.value) for (c,) in ws.iter_rows(min_col=1, max_col=1)
                 if c.value]
        # Uma linha "Média" por item da grade, após a distribuição
        assert col_a.count("Média") == 2
        # Atendimento: (1+2+3+4+5+5+4+3)/8 = 3.38
        for row in ws.iter_rows():
            if str(row[0].value) == "Média":
                assert float(row[1].value) == 3.38
                break


class TestNomeDeAba:
    def test_remove_caracteres_invalidos(self):
        assert nome_de_aba_seguro("A/B[C]:D*E?", set()) == "ABCDE"

    def test_trunca_31(self):
        nome = nome_de_aba_seguro("X" * 50, set())
        assert len(nome) == 31

    def test_deduplica(self):
        usados = {"Aba"}
        assert nome_de_aba_seguro("Aba", usados) == "Aba_2"
