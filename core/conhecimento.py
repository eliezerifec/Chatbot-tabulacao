"""
core.conhecimento — Base de conhecimento (vector store da OpenAI) usada pelo
CodificadorIA via file_search.

Diferente do few-shot manual (texto injetado no prompt), o file_search é uma
ferramenta hospedada: a OpenAI busca e injeta só os trechos relevantes no
contexto de cada chamada. O prompt montado por CodificadorIA não cresce
conforme a base de conhecimento cresce.

Nada aqui exige OPENAI_API_KEY para importar/instanciar — só ao chamar a API
(enviar planilha, listar arquivos, resolver o vector store).
"""

from __future__ import annotations

import io
import os
import time
from pathlib import Path

import pandas as pd

from core.biblioteca import BibliotecaCodificacao
from core.config import api_key_openai, caminho_resumo_estilo, pasta_conhecimento

NOME_BASE_PADRAO = "IFec - Biblioteca de Codificacao"
MODELO_RESUMO_ESTILO = os.getenv("MODELO_RESUMO_ESTILO", "gpt-4o")
_AMOSTRA_RESUMO_PADRAO = 300

COLUNAS_OBRIGATORIAS = BibliotecaCodificacao.COLUNAS_OBRIGATORIAS


def _normalizar_tipo(valor: str) -> str:
    chave = BibliotecaCodificacao._normalizar_texto(valor)
    return BibliotecaCodificacao.MAP_TIPO.get(chave, chave)


def _normalizar_modo(valor: str) -> str:
    chave = BibliotecaCodificacao._normalizar_texto(valor)
    return BibliotecaCodificacao.MAP_MODO.get(chave, chave)


def _formatar_bloco(linha: dict) -> str:
    partes = []
    if linha["pergunta"]:
        partes.append(f'Pergunta: {linha["pergunta"]}')
    rotulo = " | ".join(v for v in (linha["tipo"], linha["modo"]) if v)
    if rotulo:
        partes.append(f"Tipo/Modo: {rotulo}")
    partes.append(f'Resposta: "{linha["resposta"]}"')
    partes.append(f'Categoria: {linha["categoria"]}')
    return "\n".join(partes)


class BaseConhecimento:
    """Vector store da OpenAI usado como ferramenta file_search pelo CodificadorIA."""

    def __init__(self, api_key: str | None = None, client=None,
                 nome: str | None = None):
        self._api_key = api_key
        self._client = client
        self.nome = nome or os.getenv("CONHECIMENTO_VECTOR_STORE_NOME", NOME_BASE_PADRAO)
        self._vector_store_id: str | None = os.getenv("CONHECIMENTO_VECTOR_STORE_ID") or None
        self._sincronizado = False

    # ── Cliente / vector store (lazy, com cache) ─────────────────────────────

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI

            key = self._api_key or api_key_openai()
            if not key:
                raise RuntimeError(
                    "Chave OpenAI não encontrada.\n"
                    "Defina OPENAI_API_KEY no .env ou nos Secrets do Streamlit."
                )
            self._client = OpenAI(api_key=key)
        return self._client

    @property
    def vector_store_id(self) -> str:
        """Resolve (find-or-create por nome) e cacheia o id do vector store."""
        if self._vector_store_id:
            return self._vector_store_id

        client = self._get_client()
        for vs in client.vector_stores.list(limit=100):
            if vs.name == self.nome:
                self._vector_store_id = vs.id
                return self._vector_store_id

        vs = client.vector_stores.create(name=self.nome)
        self._vector_store_id = vs.id
        return self._vector_store_id

    # ── Ferramenta para o CodificadorIA ──────────────────────────────────────

    def ferramenta(self) -> dict | None:
        """
        Ferramenta file_search pronta para `tools=[...]` na Responses API, ou
        None se a API não estiver configurada. Cacheia o id do vector store
        (resolvido uma única vez por processo), então chamadas repetidas não
        custam uma requisição de rede extra.

        Na primeira chamada, também sincroniza a pasta de conhecimento do
        projeto (core.config.pasta_conhecimento) — assim toda pesquisa nova
        já começa com a base pronta, sem upload manual.
        """
        key = self._api_key or api_key_openai()
        if not key:
            return None
        try:
            vs_id = self.vector_store_id
        except Exception:
            return None
        self._sincronizar_uma_vez()
        return {"type": "file_search", "vector_store_ids": [vs_id]}

    def _sincronizar_uma_vez(self) -> None:
        if self._sincronizado:
            return
        self._sincronizado = True
        try:
            self.sincronizar_pasta()
        except Exception:
            pass

    # ── Sincronização com a pasta de conhecimento do projeto ─────────────────

    def sincronizar_pasta(self, pasta: str | Path | None = None,
                          forcar: bool = False) -> dict:
        """
        Envia as planilhas (.xlsx/.csv) de uma pasta local que ainda não
        foram enviadas (comparadas pelo nome do arquivo). Sem argumento, usa
        core.config.pasta_conhecimento() — a pasta fixa do projeto.

        forcar=True substitui (remove e reenvia) arquivos que já existem —
        use quando o conteúdo de um arquivo local mudou.

        Retorna {"enviados", "atualizados", "ja_atualizados", "erros"}.
        """
        caminho_pasta = Path(pasta) if pasta else pasta_conhecimento()
        resultado: dict = {"enviados": [], "atualizados": [], "ja_atualizados": [],
                           "erros": []}
        if not caminho_pasta.is_dir():
            return resultado

        existentes = {a["nome"]: a["arquivo_id"] for a in self.listar_arquivos()}

        for caminho in sorted(caminho_pasta.iterdir()):
            if not caminho.is_file() or caminho.suffix.lower() not in (".xlsx", ".csv"):
                continue
            nome_alvo = f"{caminho.stem}.txt"
            ja_existe = nome_alvo in existentes
            if ja_existe and not forcar:
                resultado["ja_atualizados"].append(caminho.name)
                continue
            try:
                if ja_existe:
                    self.remover_arquivo(existentes[nome_alvo])
                info = self.enviar_planilha(caminho.name, caminho.read_bytes())
                chave = "atualizados" if ja_existe else "enviados"
                resultado[chave].append({"nome": caminho.name, "linhas": info["linhas"]})
            except Exception as exc:
                resultado["erros"].append(f"{caminho.name}: {exc}")
        return resultado

    # ── Resumo de estilo (padrão geral de codificação) ───────────────────────
    #
    # Complementa o file_search: em vez de só achar exemplos parecidos com a
    # pergunta atual, este resumo captura a LÓGICA geral (granularidade,
    # consolidação de sinônimos, nomenclatura) — útil mesmo para perguntas de
    # assunto novo. É gerado sob demanda (não a cada codificação) e fica
    # cacheado num arquivo local pequeno, que entra em toda chamada com custo
    # fixo e barato — nunca relê a base inteira.

    def resumo_estilo(self) -> str:
        """Resumo cacheado (texto vazio se nunca foi gerado)."""
        caminho = caminho_resumo_estilo()
        if not caminho.exists():
            return ""
        try:
            return caminho.read_text(encoding="utf-8").strip()
        except Exception:
            return ""

    def salvar_resumo_estilo(self, texto: str) -> None:
        """Persiste o resumo (gerado pela IA ou editado manualmente)."""
        caminho = caminho_resumo_estilo()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(texto.strip(), encoding="utf-8")

    def gerar_resumo_estilo(self, max_exemplos: int = _AMOSTRA_RESUMO_PADRAO) -> str:
        """
        Gera (uma única chamada) um resumo curto do padrão de codificação da
        equipe a partir de uma amostra diversificada das planilhas da pasta
        de conhecimento, e salva localmente. Levanta ValueError se a pasta
        não tiver nenhuma linha válida.
        """
        linhas = self._linhas_da_pasta()
        if not linhas:
            raise ValueError(
                "Nenhuma planilha válida encontrada na pasta de conhecimento "
                f"({pasta_conhecimento()}) para gerar o resumo."
            )
        amostra = self._amostra_diversificada(linhas, max_exemplos)
        exemplos_txt = "\n".join(
            f'- [{l["pergunta"] or "?"}] "{l["resposta"]}" -> {l["categoria"]}'
            for l in amostra
        )

        system = (
            "Você é um especialista em análise qualitativa de pesquisas. Vai "
            "receber uma amostra de codificações já validadas por pesquisadores "
            "humanos (pergunta, resposta e a categoria atribuída a ela)."
        )
        user = f"""Analise os exemplos abaixo e escreva um guia curto (parágrafos
corridos, no máximo ~250 palavras) do PADRÃO de raciocínio usado pelos
pesquisadores para criar e nomear categorias — não repita os exemplos,
extraia a lógica:

- Granularidade: quantas categorias costumam existir por pergunta, e o
  quão específicas ou amplas elas são.
- Consolidação: quando respostas com palavras diferentes viram a mesma
  categoria (sinônimos, variações).
- Nomenclatura: estilo dos nomes de categoria (tamanho, maiúsculas, tom).
- Casos especiais: como tratam respostas vagas, "outro", "não sei" etc.

Este guia será usado por outra IA para categorizar perguntas de pesquisas
NOVAS (assuntos diferentes destes exemplos) seguindo o mesmo padrão — não
mencione os exemplos específicos, escreva regras gerais.

Exemplos ({len(amostra)} de {len(linhas)} codificações na base):
{exemplos_txt}"""

        resp = self._get_client().responses.create(
            model=MODELO_RESUMO_ESTILO,
            instructions=system,
            input=user,
            temperature=0.2,
            max_output_tokens=700,
        )
        resumo = (resp.output_text or "").strip()
        if resumo:
            self.salvar_resumo_estilo(resumo)
        return resumo

    def _linhas_da_pasta(self, pasta: str | Path | None = None) -> list[dict]:
        caminho_pasta = Path(pasta) if pasta else pasta_conhecimento()
        if not caminho_pasta.is_dir():
            return []
        linhas: list[dict] = []
        for caminho in sorted(caminho_pasta.iterdir()):
            if not caminho.is_file() or caminho.suffix.lower() not in (".xlsx", ".csv"):
                continue
            try:
                linhas += self._linhas_validas(self._ler_abas(caminho.name,
                                                              caminho.read_bytes()))
            except Exception:
                continue
        return linhas

    @staticmethod
    def _amostra_diversificada(linhas: list[dict], max_exemplos: int) -> list[dict]:
        """Round-robin por pergunta — prioriza diversidade de temas sobre
        esgotar um único grupo primeiro."""
        if len(linhas) <= max_exemplos:
            return linhas
        grupos: dict[str, list[dict]] = {}
        for linha in linhas:
            grupos.setdefault(linha["pergunta"], []).append(linha)
        chaves = list(grupos.keys())
        indices = dict.fromkeys(chaves, 0)
        amostra: list[dict] = []
        while len(amostra) < max_exemplos and any(
            indices[c] < len(grupos[c]) for c in chaves
        ):
            for chave in chaves:
                if len(amostra) >= max_exemplos:
                    break
                i = indices[chave]
                if i < len(grupos[chave]):
                    amostra.append(grupos[chave][i])
                    indices[chave] += 1
        return amostra

    # ── Envio de planilhas validadas ─────────────────────────────────────────

    def enviar_planilha(self, nome_arquivo: str, dados: bytes) -> dict:
        """
        Lê uma planilha de codificações validadas e envia como conhecimento.
        Aceita dois formatos, detectados aba por aba:

          padrão  — colunas BibliotecaCodificacao.COLUNAS_OBRIGATORIAS
                    (pergunta_texto, tipo_pergunta, modo_resposta,
                    resposta_original, categoria_final);
          wizard  — saída direta da tela "Codificador" (uma aba por pergunta):
                    respondent_id, <pergunta_texto como cabeçalho da coluna
                    com a resposta verbatim>, e uma ou mais colunas de
                    categoria (Categorizado, col_imputado/col_nova etc. — o
                    nome não importa, cada linha usa a primeira preenchida).

        Retorna {"arquivo_id", "nome", "status", "linhas"}.
        """
        linhas = self._linhas_validas(self._ler_abas(nome_arquivo, dados))
        if not linhas:
            raise ValueError(
                "Nenhuma linha válida encontrada. A planilha precisa ter as colunas "
                + ", ".join(COLUNAS_OBRIGATORIAS)
                + ", ou ser uma saída da tela Codificador (respondent_id + "
                "pergunta + coluna(s) de categoria)."
            )

        texto = "\n\n".join(_formatar_bloco(l) for l in linhas)
        nome_txt = f"{Path(nome_arquivo).stem}.txt"
        info = self._enviar_arquivo(nome_txt, texto.encode("utf-8"))
        info["linhas"] = len(linhas)
        return info

    @staticmethod
    def _ler_abas(nome_arquivo: str, dados: bytes) -> list[pd.DataFrame]:
        bio = io.BytesIO(dados)
        if nome_arquivo.lower().endswith(".csv"):
            return [pd.read_csv(bio)]
        xls = pd.ExcelFile(bio)
        return [xls.parse(aba) for aba in xls.sheet_names]

    @classmethod
    def _linhas_validas(cls, abas: list[pd.DataFrame]) -> list[dict]:
        linhas: list[dict] = []
        for df in abas:
            df = df.copy()
            df.columns = [str(c).strip() for c in df.columns]
            if all(c in df.columns for c in COLUNAS_OBRIGATORIAS):
                linhas += cls._linhas_da_aba_padrao(df)
            else:
                linhas += cls._linhas_da_aba_wizard(df)
        return linhas

    @staticmethod
    def _linhas_da_aba_padrao(df: pd.DataFrame) -> list[dict]:
        linhas: list[dict] = []
        for _, row in df.iterrows():
            resposta = str(row.get("resposta_original", "") or "").strip()
            categoria = str(row.get("categoria_final", "") or "").strip()
            if not resposta or not categoria or resposta.lower() == "nan" \
                    or categoria.lower() == "nan":
                continue
            linhas.append({
                "pergunta": str(row.get("pergunta_texto", "") or "").strip(),
                "tipo": _normalizar_tipo(str(row.get("tipo_pergunta", "") or "")),
                "modo": _normalizar_modo(str(row.get("modo_resposta", "") or "")),
                "resposta": resposta,
                "categoria": categoria,
            })
        return linhas

    @staticmethod
    def _linhas_da_aba_wizard(df: pd.DataFrame) -> list[dict]:
        """
        Saída da tela Codificador: 1ª coluna é o id do respondente, a 2ª é a
        pergunta (cabeçalho = texto da pergunta, valores = resposta verbatim),
        e as demais são colunas de categoria — cada linha usa a primeira
        preenchida (cobre tanto "Categorizado" único quanto
        imputado/novo da semiaberta, que nunca vêm preenchidos juntos).
        """
        colunas = list(df.columns)
        if len(colunas) < 3 or colunas[0].strip().lower() != "respondent_id":
            return []

        pergunta_texto = colunas[1]
        col_resposta = colunas[1]
        cols_categoria = colunas[2:]

        linhas: list[dict] = []
        for _, row in df.iterrows():
            resposta = str(row.get(col_resposta, "") or "").strip()
            if not resposta or resposta.lower() == "nan":
                continue
            categoria = ""
            for col in cols_categoria:
                valor = str(row.get(col, "") or "").strip()
                if valor and valor.lower() != "nan":
                    categoria = valor
                    break
            if not categoria:
                continue
            linhas.append({
                "pergunta": pergunta_texto,
                "tipo": "",
                "modo": "",
                "resposta": resposta,
                "categoria": categoria,
            })
        return linhas

    def _enviar_arquivo(self, nome: str, conteudo: bytes) -> dict:
        client = self._get_client()
        arquivo = client.files.create(file=(nome, conteudo, "text/plain"),
                                      purpose="assistants")
        client.vector_stores.files.create(vector_store_id=self.vector_store_id,
                                          file_id=arquivo.id)
        status = self._aguardar_processamento(client, arquivo.id)
        return {"arquivo_id": arquivo.id, "nome": nome, "status": status}

    def _aguardar_processamento(self, client, arquivo_id: str,
                                tentativas: int = 15, espera: float = 1.0) -> str:
        for i in range(tentativas):
            info = client.vector_stores.files.retrieve(
                arquivo_id, vector_store_id=self.vector_store_id
            )
            if info.status in ("completed", "failed"):
                return info.status
            if i < tentativas - 1:
                time.sleep(espera)
        return "in_progress"

    # ── Gerência dos arquivos já enviados ────────────────────────────────────

    def listar_arquivos(self) -> list[dict]:
        client = self._get_client()
        saida = []
        for vsf in client.vector_stores.files.list(vector_store_id=self.vector_store_id,
                                                    limit=100):
            try:
                nome = client.files.retrieve(vsf.id).filename
            except Exception:
                nome = vsf.id
            saida.append({
                "arquivo_id": vsf.id,
                "nome": nome,
                "status": vsf.status,
                "criado_em": getattr(vsf, "created_at", None),
            })
        return saida

    def remover_arquivo(self, arquivo_id: str) -> None:
        client = self._get_client()
        client.vector_stores.files.delete(arquivo_id, vector_store_id=self.vector_store_id)
        try:
            client.files.delete(arquivo_id)
        except Exception:
            pass
