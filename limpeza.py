"""
limpeza.py — Shim de compatibilidade. Implementação em core.limpeza.
"""

from core.limpeza import (  # noqa: F401
    aplicar_limpeza,
    avaliar_regras,
    extrair_regras_questionario,
    extrair_texto_docx,
    montar_resumo_perguntas,
    validar_regras,
)
