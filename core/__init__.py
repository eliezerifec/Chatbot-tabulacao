"""
core — Núcleo do Codificador/Tabulador IFec RJ
===============================================
Lógica de negócio pura (sem Streamlit): leitura de bases SurveyMonkey,
detecção de perguntas, tabulação, limpeza por questionário, codificação
com IA e exportação Excel/PowerPoint.
"""

from core.config import carregar_env

carregar_env()
