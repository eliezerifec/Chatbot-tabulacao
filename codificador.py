"""
codificador.py — Shim de compatibilidade.

A implementação vive em core.codificacao. Diferente da versão antiga,
importar este módulo NÃO exige OPENAI_API_KEY — a chave só é necessária
ao chamar a API.
"""

from core.codificacao import (  # noqa: F401
    MODELO_AGENTE1,
    MODELO_AGENTE2,
    MODOS_RESPOSTA,
    TIPOS_PERGUNTA,
    CodificadorIA,
)
