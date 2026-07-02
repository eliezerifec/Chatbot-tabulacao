"""Testes de core.aprendizado — banco de aprendizado (SQLite local)."""

import pytest

from core.aprendizado import BancoAprendizado


@pytest.fixture
def banco(tmp_path):
    b = BancoAprendizado(db_path=tmp_path / "teste.db", usar_supabase=False)
    yield b
    b.fechar()


class TestSalvarBuscar:
    def test_salvar_e_buscar(self, banco):
        banco.salvar("livre", "adorei", "Positivo", "Positivo")
        exemplos = banco.buscar_exemplos("livre")
        assert len(exemplos) == 1
        assert exemplos[0]["resposta"] == "adorei"
        assert exemplos[0]["correto"] is True

    def test_correcao_marcada_como_incorreta(self, banco):
        banco.salvar("livre", "caro", "Positivo", "Preço alto")
        ex = banco.buscar_exemplos("livre")[0]
        assert ex["correto"] is False
        assert ex["categoria"] == "Preço alto"      # categoria humana prevalece
        assert ex["categoria_ia"] == "Positivo"

    def test_corrigidos_vem_primeiro(self, banco):
        banco.salvar("livre", "bom", "Positivo", "Positivo")
        banco.salvar("livre", "caro", "Positivo", "Preço alto")
        exemplos = banco.buscar_exemplos("livre")
        assert exemplos[0]["correto"] is False

    def test_maximo_3_por_categoria(self, banco):
        for i in range(6):
            banco.salvar("livre", f"resp{i}", "Cat", "Cat")
        assert len(banco.buscar_exemplos("livre")) == 3

    def test_filtra_por_tipo(self, banco):
        banco.salvar("livre", "a", "X", "X")
        banco.salvar("satisfacao", "b", "Y", "Y")
        assert len(banco.buscar_exemplos("livre")) == 1

    def test_tipo_sem_exemplos(self, banco):
        assert banco.buscar_exemplos("inexistente") == []


class TestSelecionarParaRevisao:
    def test_diversidade_por_categoria(self, banco):
        resultados = [
            {"resposta": "a", "categoria": "X"},
            {"resposta": "bb", "categoria": "X"},
            {"resposta": "c", "categoria": "Y"},
            {"resposta": "d", "categoria": "SEM_RESPOSTA"},
        ]
        sel = banco.selecionar_para_revisao(resultados, n=2)
        assert len(sel) == 2
        cats = {s["categoria"] for s in sel}
        assert "SEM_RESPOSTA" not in cats

    def test_vazio(self, banco):
        assert banco.selecionar_para_revisao([]) == []


class TestStats:
    def test_stats_local(self, banco):
        banco.salvar("livre", "a", "X", "X")
        banco.salvar("livre", "b", "X", "Y")
        stats = banco.stats()
        assert stats["total"] == 2
        assert stats["acertos"] == 1
        assert stats["taxa_acerto"] == 50.0
        assert "local" in stats["modo"]

    def test_stats_banco_vazio(self, banco):
        stats = banco.stats()
        assert stats["total"] == 0
        assert stats["taxa_acerto"] == 0
