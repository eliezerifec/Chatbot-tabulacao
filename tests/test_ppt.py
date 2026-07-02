"""Testes de core.ppt — geração do PowerPoint."""

from pathlib import Path

import pytest
from pptx import Presentation

import core.ppt as ppt
from core.ppt import encontrar_template, gerar_ppt, separar_secoes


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
