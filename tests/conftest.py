"""
Fixtures compartilhadas — bases sintéticas no formato SurveyMonkey.
"""

import pandas as pd
import pytest


@pytest.fixture
def base_sm_raw() -> pd.DataFrame:
    """
    Base bruta no formato SurveyMonkey: cabeçalho em 2 linhas.

    Perguntas:
      P01  RU     "Você já visitou o Sesc?"            (Sim/Não)
      P02  NPS    "...probabilidade de recomendar..."   (0-10)
      P03  RM     "Quais atividades você pratica?"      (Esporte/Cultura/Outro)
      P04  ABERTA "Por que você gostou?"
      P05  MEDIA  "Quantas vezes você visitou?"
    """
    row0 = [
        "respondent_id", "Pesquisador:",
        "Você já visitou o Sesc?",
        "Em uma escala de 0 a 10, qual a probabilidade de recomendar o Sesc?",
        "Quais atividades você pratica?", None, None,
        "Por que você gostou?",
        "Quantas vezes você visitou?",
    ]
    row1 = [
        None, None,
        "Response",
        "Response",
        "Esporte", "Cultura", "Outro (especifique)",
        "Open-Ended Response",
        "Response",
    ]
    dados = [
        # id, pesq, visitou, nps, esporte, cultura, outro, aberta, vezes
        ["101", "Ana",   "Sim", 10, "Esporte", "Cultura", None,        "Adorei o teatro",    3],
        ["102", "Ana",   "Sim",  9, "Esporte", None,      None,        "Muito organizado",   1],
        ["103", "Bia",   "Não",  7, None,      "Cultura", None,        None,                 2],
        ["104", "Bia",   "Sim",  8, "Esporte", "Cultura", "Dança",     "Gostei da dança",    5],
        ["105", "Caio",  "Sim",  3, None,      None,      "Culinária", "Comida boa",         1],
        ["106", "Caio",  "Não",  6, None,      None,      None,        None,                 0],
        ["107", "Dani",  "Sim", 10, "Esporte", None,      None,        "Piscina excelente",  4],
        ["108", "Dani",  "Sim", 10, "Cultura", None,      None,        None,                 2],
    ]
    return pd.DataFrame([row0, row1] + dados)


@pytest.fixture
def base_sm(base_sm_raw):
    """(df, tipos_sm, q0_map) da base sintética."""
    from core.leitura import set_header
    return set_header(base_sm_raw)


@pytest.fixture
def perguntas_sm(base_sm):
    from core.perguntas import detectar_perguntas
    df, tipos_sm, q0_map = base_sm
    return detectar_perguntas(df, tipos_sm, q0_map)


@pytest.fixture
def df_grid() -> pd.DataFrame:
    """Base com pergunta GRID (escala 1-5 compartilhada em 2 colunas)."""
    return pd.DataFrame({
        "Avalie os itens…Atendimento": [1, 2, 3, 4, 5, 5, 4, 3],
        "Avalie os itens…Limpeza":     [5, 5, 4, 4, 3, 3, 2, 1],
    })


class _ConhecimentoFalso:
    """Dublê de core.conhecimento.BaseConhecimento — nunca toca rede."""

    def ferramenta(self):
        return None

    def resumo_estilo(self):
        return ""


@pytest.fixture
def codificador_offline():
    """CodificadorIA com banco SQLite em memória e sem base de conhecimento."""
    from core.aprendizado import BancoAprendizado
    from core.codificacao import CodificadorIA

    banco = BancoAprendizado(db_path=":memory:", usar_supabase=False)
    conhecimento = _ConhecimentoFalso()
    return CodificadorIA(banco=banco, conhecimento=conhecimento, api_key="test-key")
