"""
core.config — Configuração local via variáveis de ambiente ou arquivo .env.

Nada aqui exige rede ou chave de API: o carregamento é sempre seguro.
"""

from __future__ import annotations

import os
from pathlib import Path

# Raiz do projeto (pasta que contém o pacote core/)
RAIZ_PROJETO = Path(__file__).resolve().parent.parent


def carregar_env(caminho: str | Path | None = None) -> None:
    """
    Carrega um arquivo .env sem sobrescrever variáveis já definidas.
    Ignora linhas vazias, comentários e linhas sem '='.
    """
    env_path = Path(caminho) if caminho else RAIZ_PROJETO / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def api_key_openai() -> str:
    """Chave da OpenAI ('' se não configurada — nunca levanta exceção)."""
    return os.getenv("OPENAI_API_KEY", "")


def caminho_dicionario() -> str:
    """Caminho da biblioteca histórica de codificação (Dicionario.xlsx)."""
    return os.getenv(
        "DICIONARIO_CODIFICACAO_PATH",
        str(RAIZ_PROJETO.parent / "Dicionário" / "Dicionario.xlsx"),
    )


def pasta_conhecimento() -> Path:
    """
    Pasta com planilhas de codificações validadas (.xlsx/.csv) sincronizada
    automaticamente com a base de conhecimento — coloque os arquivos aqui (ou
    aponte CONHECIMENTO_PASTA para uma pasta de rede já existente) para que
    toda pesquisa nova já comece com a base de conhecimento pronta, sem
    precisar subir os arquivos pela tela a cada vez.
    """
    caminho = os.getenv("CONHECIMENTO_PASTA")
    if caminho:
        return Path(caminho).expanduser()
    return RAIZ_PROJETO / "dados" / "base_conhecimento"


def caminho_resumo_estilo() -> Path:
    """
    Arquivo local com o resumo do padrão de estilo de codificação da equipe
    (granularidade, consolidação de sinônimos, nomenclatura), gerado sob
    demanda a partir de pasta_conhecimento(). Entra em toda chamada de
    codificação com custo pequeno e fixo, sem reler a base inteira.
    """
    return RAIZ_PROJETO / "dados" / "resumo_estilo.txt"
