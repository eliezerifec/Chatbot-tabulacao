"""Testes de core.ppt — geração do PowerPoint."""

from pathlib import Path

import pandas as pd
import pytest
from pptx import Presentation

import core.ppt as ppt
from core.ppt import _base_respondentes, encontrar_template, gerar_ppt, separar_secoes


def _textos(prs) -> list[str]:
    out = []
    for slide in prs.slides:
        for sh in slide.shapes:
            if hasattr(sh, "text_frame"):
                out.append(sh.text_frame.text)
    return out


class TestEncontrarTemplate:
    def test_template_do_repositorio(self):
        caminho = encontrar_template()
        assert caminho is not None
        assert Path(caminho).exists()

    def test_env_var_tem_prioridade(self, monkeypatch, tmp_path):
        falso = tmp_path / "meu_template.pptx"
        Presentation().save(str(falso))
        monkeypatch.setenv("TEMPLATE_PPT_PATH", str(falso))
        assert encontrar_template() == str(falso)


class TestSepararSecoes:
    def test_perfil_e_resultados(self):
        perguntas = [
            {"num": "P01", "pergunta": "Gostou do evento?", "tipo": "RU", "ativo": True},
            {"num": "P02", "pergunta": "Qual seu gênero?", "tipo": "RU", "ativo": True},
            {"num": "P03", "pergunta": "Qual sua renda?", "tipo": "RU", "ativo": True},
        ]
        secoes = separar_secoes(perguntas)
        assert secoes["Resultados"] == ["P01"]
        assert secoes["Perfil dos Entrevistados"] == ["P02", "P03"]

    def test_inativas_ignoradas(self):
        perguntas = [
            {"num": "P01", "pergunta": "X?", "tipo": "RU", "ativo": False},
        ]
        assert separar_secoes(perguntas) == {}


class TestGerarPPT:
    def test_com_template(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "apresentacao.pptx"
        gerar_ppt(df, perguntas_sm, str(saida),
                  titulo="Pesquisa Teste", periodo="Jan/2026")
        prs = Presentation(str(saida))
        # capa + seção + metodologia + slides de pergunta + encerramento
        assert len(prs.slides) >= 4

    def test_fallback_sem_template(self, tmp_path, base_sm, perguntas_sm, monkeypatch):
        monkeypatch.setattr(ppt, "encontrar_template", lambda: None)
        df, _, _ = base_sm
        saida = tmp_path / "fallback.pptx"
        gerar_ppt(df, perguntas_sm, str(saida), titulo="Pesquisa Teste")
        prs = Presentation(str(saida))
        ativas = [p for p in perguntas_sm if p["tipo"] != "IGNORAR"]
        # capa + 1 slide por pergunta ativa
        assert len(prs.slides) == 1 + len(ativas)

    def test_fallback_arquivo_valido(self, tmp_path, base_sm, perguntas_sm, monkeypatch):
        monkeypatch.setattr(ppt, "encontrar_template", lambda: None)
        df, _, _ = base_sm
        saida = tmp_path / "ok.pptx"
        resultado = gerar_ppt(df, perguntas_sm, str(saida))
        assert resultado == str(saida)
        assert Path(saida).stat().st_size > 0

    def test_numero_de_slide_sem_concatenacao(self, tmp_path, base_sm, perguntas_sm):
        # O placeholder do template tinha um campo <a:fld> que concatenava
        # com o número novo ("12" + "4" = "124")
        df, _, _ = base_sm
        saida = tmp_path / "nums.pptx"
        gerar_ppt(df, perguntas_sm, str(saida), titulo="Pesquisa Teste")
        prs = Presentation(str(saida))
        nums_vistos = 0
        for i, slide in enumerate(prs.slides, 1):
            for sh in slide.shapes:
                if "Número de Slide" in sh.name and hasattr(sh, "text_frame"):
                    txt = sh.text_frame.text.strip()
                    if txt:
                        assert txt.isdigit(), f"slide {i}: número corrompido {txt!r}"
                        assert int(txt) <= len(prs.slides)
                        nums_vistos += 1
        assert nums_vistos > 0

    def test_metodologia_nao_herda_template(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "met.pptx"
        gerar_ppt(df, perguntas_sm, str(saida), titulo="Pesquisa Teste")
        textos = " | ".join(_textos(Presentation(str(saida))))
        # Textos do projeto Carnaval não podem vazar para outra pesquisa
        assert "720 entrevistas" not in textos
        assert "Marquês de Sapucaí" not in textos.replace("\xa0", " ")
        assert "600 mil" not in textos

    def test_metodologia_cards_preenchidos(self, tmp_path, base_sm, perguntas_sm):
        df, _, _ = base_sm
        saida = tmp_path / "met2.pptx"
        gerar_ppt(df, perguntas_sm, str(saida), titulo="Pesquisa Teste",
                  metodologia_cards={
                      "como": "Questionário presencial",
                      "quanto": "227 entrevistas",
                  })
        textos = " | ".join(_textos(Presentation(str(saida))))
        assert "227 entrevistas" in textos
        assert "Questionário presencial" in textos

    def test_nota_base_aberta(self, tmp_path, base_sm, perguntas_sm):
        # P4 (aberta) tem 5 respondentes — a nota não pode mostrar "Base: 1"
        df, _, _ = base_sm
        saida = tmp_path / "base.pptx"
        gerar_ppt(df, perguntas_sm, str(saida), titulo="Pesquisa Teste")
        textos = _textos(Presentation(str(saida)))
        nota = next(t for t in textos if "Por que você gostou?" in t and "Base" in t)
        assert "Base: 5" in nota


class TestBaseRespondentes:
    def test_aberta_com_subcampos(self):
        df = pd.DataFrame({
            "Cite 3 características1:": ["boa", "grande", None, None],
            "Cite 3 características2:": ["bonita", None, "ampla", None],
            "Cite 3 características1:_cod": ["Qualidade", "Tamanho", None, None],
            "Cite 3 características2:_cod": ["Estética", None, "Tamanho", None],
        })
        p = {
            "tipo": "ABERTA",
            "colunas": ["Cite 3 características1:", "Cite 3 características2:"],
            "cols_outros": ["Cite 3 características1:", "Cite 3 características2:"],
            "cols_cod": ["Cite 3 características1:_cod",
                         "Cite 3 características2:_cod"],
            "col_cod": "Cite 3 características1:_cod",
        }
        assert _base_respondentes(df, p) == 3

    def test_sem_colunas_na_base(self):
        df = pd.DataFrame({"X": [1]})
        assert _base_respondentes(df, {"colunas": ["Nao existe"]}) == 0
