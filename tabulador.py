"""
tabulador.py — Shim de compatibilidade.

A implementação vive em core.leitura / core.perguntas / core.tabela /
core.excel. Este módulo apenas reexporta a API antiga para código legado
(legacy_tkinter_app.py e integrações externas).
"""

from core.excel import exportar_excel  # noqa: F401
from core.leitura import (  # noqa: F401
    carregar_base,
    carregar_base_com_tipos,
    set_header,
)
from core.perguntas import (  # noqa: F401
    COLUNAS_IGNORADAS,
    TIPOS_LABEL,
    detectar_perguntas,
)
from core.tabela import (  # noqa: F401
    preparar_aberturas,
    tabular_aberta,
    tabular_grid_item,
    tabular_media,
    tabular_nps,
    tabular_pergunta,
    tabular_ru_rm,
)

# Alias legado
_IGNORAR = COLUNAS_IGNORADAS
