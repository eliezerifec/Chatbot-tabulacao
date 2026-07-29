"""Testes de compatibilidade — shims legados e import do app."""

import importlib


class TestShims:
    def test_tabulador(self):
        import tabulador

        assert callable(tabulador.set_header)
        assert callable(tabulador.detectar_perguntas)
        assert callable(tabulador.exportar_excel)
        assert callable(tabulador.tabular_pergunta)
        assert "respondent_id" in tabulador._IGNORAR
        assert "RU" in tabulador.TIPOS_LABEL

    def test_codificador_importa_sem_api_key(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        import codificador

        importlib.reload(codificador)
        assert codificador.CodificadorIA is not None
        assert "livre" in codificador.TIPOS_PERGUNTA
        assert "simples" in codificador.MODOS_RESPOSTA

    def test_limpeza(self):
        import limpeza

        assert callable(limpeza.aplicar_limpeza)
        assert callable(limpeza.validar_regras)
        assert callable(limpeza.extrair_texto_docx)

    def test_gerador_ppt(self):
        import gerador_ppt

        assert callable(gerador_ppt.gerar_ppt)

    def test_aprendizado_e_biblioteca(self):
        import aprendizado
        import biblioteca_codificacao

        assert aprendizado.BancoAprendizado is not None
        assert biblioteca_codificacao.BibliotecaCodificacao is not None


class TestUIImporta:
    """As telas devem importar sem levantar (sem executar Streamlit)."""

    def test_modulos_ui(self):
        import ui.codificador
        import ui.conhecimento
        import ui.pipeline
        import ui.tabulacao
        import ui.theme
        import ui.util  # noqa: F401
