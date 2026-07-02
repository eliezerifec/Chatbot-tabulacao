"""Testes de core.biblioteca — biblioteca histórica de codificação."""

import pandas as pd
import pytest

from core.biblioteca import BibliotecaCodificacao


@pytest.fixture
def planilha_biblioteca(tmp_path):
    caminho = tmp_path / "Dicionario.xlsx"
    valida = pd.DataFrame({
        "pergunta_texto": [
            "Por que você escolheu o curso?",
            "Por que você escolheu o curso?",
            "Qual marca você lembra?",
            "Por que você escolheu o curso?",
            "Por que você escolheu o curso?",
            "Por que você escolheu o curso?",
            "Por que você escolheu o curso?",
        ],
        "tipo_pergunta": ["Satisfação/Motivo"] * 2 + ["Reconhecimento de Marca"]
                         + ["Satisfação/Motivo"] * 4,
        "modo_resposta": ["Simples"] * 7,
        "resposta_original": ["pelo emprego", "hobby", "coca", "r4", "r5", "r6", "r7"],
        "categoria_final": ["Trabalho", "Hobby", "Coca-Cola",
                            "Trabalho", "Trabalho", "Trabalho", "Hobby"],
    })
    invalida = pd.DataFrame({"qualquer": [1]})
    with pd.ExcelWriter(caminho) as writer:
        valida.to_excel(writer, sheet_name="codigos", index=False)
        invalida.to_excel(writer, sheet_name="notas", index=False)
    return caminho


class TestCarregamento:
    def test_carrega_apenas_abas_validas(self, planilha_biblioteca):
        bib = BibliotecaCodificacao(planilha_biblioteca)
        assert bib.ok
        assert set(bib.df["origem_aba"]) == {"codigos"}

    def test_sem_caminho(self):
        bib = BibliotecaCodificacao(None)
        assert not bib.ok
        assert "não informado" in bib.erro

    def test_arquivo_inexistente(self, tmp_path):
        bib = BibliotecaCodificacao(tmp_path / "nao_existe.xlsx")
        assert not bib.ok
        assert "não encontrado" in bib.erro

    def test_planilha_sem_colunas_obrigatorias(self, tmp_path):
        caminho = tmp_path / "ruim.xlsx"
        pd.DataFrame({"a": [1]}).to_excel(caminho, index=False)
        bib = BibliotecaCodificacao(caminho)
        assert not bib.ok


class TestBusca:
    def test_filtra_por_tipo(self, planilha_biblioteca):
        bib = BibliotecaCodificacao(planilha_biblioteca)
        exemplos = bib.buscar_exemplos("reconhecimento_marca", "simples")
        assert all(e["tipo"] == "reconhecimento_marca" for e in exemplos)

    def test_normaliza_rotulos_humanos(self, planilha_biblioteca):
        bib = BibliotecaCodificacao(planilha_biblioteca)
        # "Satisfação/Motivo" na planilha → buscável como "satisfacao"
        exemplos = bib.buscar_exemplos("satisfacao", "simples")
        assert exemplos

    def test_maximo_3_por_categoria(self, planilha_biblioteca):
        bib = BibliotecaCodificacao(planilha_biblioteca)
        exemplos = bib.buscar_exemplos("satisfacao", "simples", n=15)
        trabalho = [e for e in exemplos if e["categoria"] == "Trabalho"]
        assert len(trabalho) == 3

    def test_score_por_pergunta(self, planilha_biblioteca):
        bib = BibliotecaCodificacao(planilha_biblioteca)
        exemplos = bib.buscar_exemplos(
            "satisfacao", "simples",
            pergunta_texto="Por que você escolheu o curso?",
        )
        assert exemplos[0]["score"] > 0

    def test_biblioteca_invalida_retorna_vazio(self):
        bib = BibliotecaCodificacao(None)
        assert bib.buscar_exemplos("livre", "simples") == []


class TestCategoriasRelacionadas:
    def test_lista_unica(self, planilha_biblioteca):
        bib = BibliotecaCodificacao(planilha_biblioteca)
        cats = bib.listar_categorias_relacionadas("satisfacao", "simples")
        assert len(cats) == len(set(c.lower() for c in cats))
        assert "Trabalho" in cats
