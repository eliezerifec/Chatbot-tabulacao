"""Testes de core.conhecimento — base de conhecimento (vector store OpenAI)."""

import io
from types import SimpleNamespace

import pandas as pd
import pytest

from core.conhecimento import BaseConhecimento


class ClienteFalso:
    """Dublê do client OpenAI cobrindo vector_stores/files em memória, sem rede."""

    def __init__(self, texto_resumo: str = "Resumo de estilo gerado."):
        self._vs: dict[str, SimpleNamespace] = {}
        self._vs_files: dict[str, SimpleNamespace] = {}
        self._arquivos: dict[str, SimpleNamespace] = {}
        self._contador = 0
        self.chamadas_responses: list[dict] = []
        self._texto_resumo = texto_resumo
        self.vector_stores = SimpleNamespace(
            list=self._vs_list, create=self._vs_create,
            files=SimpleNamespace(
                create=self._vsf_create, list=self._vsf_list,
                retrieve=self._vsf_retrieve, delete=self._vsf_delete,
            ),
        )
        self.files = SimpleNamespace(
            create=self._files_create, retrieve=self._files_retrieve,
            delete=self._files_delete,
        )
        self.responses = SimpleNamespace(create=self._responses_create)

    def _responses_create(self, **kw):
        self.chamadas_responses.append(kw)
        return SimpleNamespace(output_text=self._texto_resumo)

    def _novo_id(self, prefixo: str) -> str:
        self._contador += 1
        return f"{prefixo}_{self._contador}"

    # ── vector_stores ─────────────────────────────────────────────────────
    def _vs_list(self, **kw):
        return list(self._vs.values())

    def _vs_create(self, name, **kw):
        vs = SimpleNamespace(id=self._novo_id("vs"), name=name)
        self._vs[vs.id] = vs
        return vs

    # ── vector_stores.files ──────────────────────────────────────────────
    def _vsf_create(self, vector_store_id, file_id, **kw):
        vsf = SimpleNamespace(id=file_id, status="completed", created_at=1000,
                              vector_store_id=vector_store_id)
        self._vs_files[file_id] = vsf
        return vsf

    def _vsf_list(self, vector_store_id, **kw):
        return [f for f in self._vs_files.values() if f.vector_store_id == vector_store_id]

    def _vsf_retrieve(self, file_id, vector_store_id, **kw):
        return self._vs_files[file_id]

    def _vsf_delete(self, file_id, vector_store_id, **kw):
        self._vs_files.pop(file_id, None)

    # ── files ─────────────────────────────────────────────────────────────
    def _files_create(self, file, purpose, **kw):
        nome, conteudo, _mime = file
        file_id = self._novo_id("file")
        self._arquivos[file_id] = SimpleNamespace(id=file_id, filename=nome, conteudo=conteudo)
        return self._arquivos[file_id]

    def _files_retrieve(self, file_id, **kw):
        return self._arquivos[file_id]

    def _files_delete(self, file_id, **kw):
        self._arquivos.pop(file_id, None)


@pytest.fixture
def planilha_valida() -> bytes:
    df = pd.DataFrame({
        "pergunta_texto": ["Por que você escolheu o curso?"] * 2,
        "tipo_pergunta": ["Satisfação/Motivo"] * 2,
        "modo_resposta": ["Simples"] * 2,
        "resposta_original": ["pelo emprego", "hobby"],
        "categoria_final": ["Trabalho", "Hobby"],
    })
    bio = io.BytesIO()
    with pd.ExcelWriter(bio) as writer:
        df.to_excel(writer, sheet_name="codigos", index=False)
    return bio.getvalue()


class TestFerramenta:
    def test_sem_api_key_retorna_none(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        bc = BaseConhecimento(api_key=None)
        assert bc.ferramenta() is None

    def test_com_client_retorna_ferramenta_file_search(self):
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        ferramenta = bc.ferramenta()
        assert ferramenta["type"] == "file_search"
        assert len(ferramenta["vector_store_ids"]) == 1

    def test_cacheia_vector_store_id_entre_chamadas(self):
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        bc.ferramenta()
        bc.ferramenta()
        assert len(cliente._vs) == 1


class TestVectorStoreId:
    def test_encontra_por_nome_existente(self):
        cliente = ClienteFalso()
        vs = cliente._vs_create(name="IFec - Biblioteca de Codificacao")
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        assert bc.vector_store_id == vs.id
        assert len(cliente._vs) == 1

    def test_cria_quando_nao_existe(self):
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        vs_id = bc.vector_store_id
        assert vs_id in cliente._vs

    def test_override_por_env(self, monkeypatch):
        monkeypatch.setenv("CONHECIMENTO_VECTOR_STORE_ID", "vs_fixo")
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        assert bc.vector_store_id == "vs_fixo"


class TestEnviarPlanilha:
    def test_envia_e_conta_linhas(self, planilha_valida):
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        info = bc.enviar_planilha("Dicionario.xlsx", planilha_valida)
        assert info["linhas"] == 2
        assert info["status"] == "completed"
        assert len(cliente._arquivos) == 1

    def test_conteudo_tem_pergunta_resposta_categoria(self, planilha_valida):
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        bc.enviar_planilha("Dicionario.xlsx", planilha_valida)
        conteudo = list(cliente._arquivos.values())[0].conteudo.decode("utf-8")
        assert "Trabalho" in conteudo
        assert "pelo emprego" in conteudo
        assert "Por que você escolheu o curso?" in conteudo

    def test_planilha_sem_colunas_obrigatorias_levanta(self):
        bio = io.BytesIO()
        with pd.ExcelWriter(bio) as writer:
            pd.DataFrame({"a": [1]}).to_excel(writer, index=False)
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        with pytest.raises(ValueError):
            bc.enviar_planilha("ruim.xlsx", bio.getvalue())

    def test_csv_tambem_funciona(self):
        df = pd.DataFrame({
            "pergunta_texto": ["Qual marca?"],
            "tipo_pergunta": ["Reconhecimento de Marca"],
            "modo_resposta": ["Simples"],
            "resposta_original": ["coca"],
            "categoria_final": ["Coca-Cola"],
        })
        dados = df.to_csv(index=False).encode("utf-8")
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        info = bc.enviar_planilha("base.csv", dados)
        assert info["linhas"] == 1


class TestFormatoWizard:
    """Saída direta da tela Codificador: respondent_id + pergunta (cabeçalho)
    + coluna(s) de categoria — sem as colunas 'padrão' da biblioteca."""

    def test_uma_coluna_de_categoria(self):
        df = pd.DataFrame({
            "respondent_id": ["101", "102", "103"],
            "Por que você gostou?": ["boa comida", "atendimento ótimo", None],
            "Categorizado": ["Comida boa", "Atendimento bom", None],
        })
        bio = io.BytesIO()
        with pd.ExcelWriter(bio) as writer:
            df.to_excel(writer, sheet_name="P04", index=False)
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        info = bc.enviar_planilha("codificado.xlsx", bio.getvalue())
        assert info["linhas"] == 2

    def test_semiaberta_usa_primeira_coluna_preenchida(self):
        df = pd.DataFrame({
            "respondent_id": ["1", "2"],
            "Por que trabalha aqui?": ["pelo emprego", "segunda renda"],
            "col_imputado": ["Trabalho", ""],
            "col_nova": ["", "Renda extra"],
        })
        bio = io.BytesIO()
        with pd.ExcelWriter(bio) as writer:
            df.to_excel(writer, sheet_name="P06", index=False)
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        info = bc.enviar_planilha("codificado.xlsx", bio.getvalue())
        assert info["linhas"] == 2
        conteudo = list(cliente._arquivos.values())[0].conteudo.decode("utf-8")
        assert "Categoria: Trabalho" in conteudo
        assert "Categoria: Renda extra" in conteudo

    def test_pergunta_texto_vem_do_cabecalho_da_coluna(self):
        df = pd.DataFrame({
            "respondent_id": ["1"],
            "Qual prato você mais gosta?": ["feijoada"],
            "Categorizado": ["Feijoada"],
        })
        bio = io.BytesIO()
        with pd.ExcelWriter(bio) as writer:
            df.to_excel(writer, sheet_name="P03", index=False)
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        bc.enviar_planilha("codificado.xlsx", bio.getvalue())
        conteudo = list(cliente._arquivos.values())[0].conteudo.decode("utf-8")
        assert "Pergunta: Qual prato você mais gosta?" in conteudo

    def test_varias_abas_wizard_no_mesmo_arquivo(self):
        df1 = pd.DataFrame({
            "respondent_id": ["1"], "Pergunta A": ["resp a"], "Categorizado": ["Cat A"],
        })
        df2 = pd.DataFrame({
            "respondent_id": ["2"], "Pergunta B": ["resp b"], "Categorizado": ["Cat B"],
        })
        bio = io.BytesIO()
        with pd.ExcelWriter(bio) as writer:
            df1.to_excel(writer, sheet_name="P01", index=False)
            df2.to_excel(writer, sheet_name="P02", index=False)
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        info = bc.enviar_planilha("codificado.xlsx", bio.getvalue())
        assert info["linhas"] == 2

    def test_aba_sem_respondent_id_e_ignorada(self):
        df = pd.DataFrame({"coluna_qualquer": ["x"], "outra": ["y"]})
        bio = io.BytesIO()
        with pd.ExcelWriter(bio) as writer:
            df.to_excel(writer, sheet_name="Notas", index=False)
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        with pytest.raises(ValueError):
            bc.enviar_planilha("codificado.xlsx", bio.getvalue())


def _escrever_planilha(caminho, pergunta="Por que gostou?", resposta="bom",
                       categoria="Positivo"):
    df = pd.DataFrame({
        "respondent_id": ["1"],
        pergunta: [resposta],
        "Categorizado": [categoria],
    })
    with pd.ExcelWriter(caminho) as writer:
        df.to_excel(writer, sheet_name="P01", index=False)


class TestSincronizarPasta:
    """Pasta fixa do projeto (core.config.pasta_conhecimento) sincronizada
    automaticamente — o pesquisador só coloca os arquivos lá uma vez."""

    def test_pasta_inexistente_retorna_vazio(self, tmp_path):
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        resultado = bc.sincronizar_pasta(pasta=tmp_path / "nao_existe")
        assert resultado == {"enviados": [], "atualizados": [], "ja_atualizados": [],
                             "erros": []}

    def test_envia_arquivos_novos_da_pasta(self, tmp_path):
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx", categoria="A")
        _escrever_planilha(tmp_path / "pesquisa_b.xlsx", categoria="B")
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)

        resultado = bc.sincronizar_pasta(pasta=tmp_path)

        assert len(resultado["enviados"]) == 2
        assert resultado["ja_atualizados"] == []
        assert len(cliente._arquivos) == 2

    def test_arquivo_ja_enviado_e_pulado_sem_forcar(self, tmp_path):
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx")
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        bc.sincronizar_pasta(pasta=tmp_path)

        resultado = bc.sincronizar_pasta(pasta=tmp_path)

        assert resultado["enviados"] == []
        assert "pesquisa_a.xlsx" in resultado["ja_atualizados"]
        assert len(cliente._arquivos) == 1

    def test_forcar_substitui_arquivo_existente(self, tmp_path):
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx", categoria="Antiga")
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        bc.sincronizar_pasta(pasta=tmp_path)
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx", categoria="Nova")

        resultado = bc.sincronizar_pasta(pasta=tmp_path, forcar=True)

        assert len(resultado["atualizados"]) == 1
        assert len(cliente._arquivos) == 1
        conteudo = list(cliente._arquivos.values())[0].conteudo.decode("utf-8")
        assert "Categoria: Nova" in conteudo
        assert "Categoria: Antiga" not in conteudo

    def test_ignora_arquivos_de_outro_tipo(self, tmp_path):
        (tmp_path / "leia-me.txt").write_text("nada a ver aqui", encoding="utf-8")
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)

        resultado = bc.sincronizar_pasta(pasta=tmp_path)

        assert resultado == {"enviados": [], "atualizados": [], "ja_atualizados": [],
                             "erros": []}
        assert cliente._arquivos == {}


class TestSincronizacaoAutomatica:
    def test_ferramenta_sincroniza_a_pasta_configurada_uma_vez(self, tmp_path,
                                                                monkeypatch):
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx")
        monkeypatch.setattr("core.conhecimento.pasta_conhecimento", lambda: tmp_path)
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)

        bc.ferramenta()
        assert len(cliente._arquivos) == 1

        # Adiciona outro arquivo na pasta depois — não deve subir sozinho de
        # novo neste mesmo processo (só sincroniza uma vez).
        _escrever_planilha(tmp_path / "pesquisa_b.xlsx")
        bc.ferramenta()
        assert len(cliente._arquivos) == 1

    def test_sem_api_key_nao_sincroniza(self, tmp_path, monkeypatch):
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx")
        monkeypatch.setattr("core.conhecimento.pasta_conhecimento", lambda: tmp_path)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        bc = BaseConhecimento(api_key=None)

        assert bc.ferramenta() is None


class TestListarERemover:
    def test_listar_arquivos(self, planilha_valida):
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        bc.enviar_planilha("Dicionario.xlsx", planilha_valida)
        arquivos = bc.listar_arquivos()
        assert len(arquivos) == 1
        assert arquivos[0]["nome"] == "Dicionario.txt"
        assert arquivos[0]["status"] == "completed"

    def test_remover_arquivo(self, planilha_valida):
        cliente = ClienteFalso()
        bc = BaseConhecimento(api_key="test-key", client=cliente)
        info = bc.enviar_planilha("Dicionario.xlsx", planilha_valida)
        bc.remover_arquivo(info["arquivo_id"])
        assert bc.listar_arquivos() == []


class TestResumoEstilo:
    """Resumo curto do padrão de codificação — gerado sob demanda, cacheado
    localmente, entra em toda chamada com custo fixo (não relê a base)."""

    def test_sem_resumo_gerado_retorna_vazio(self, tmp_path, monkeypatch):
        monkeypatch.setattr("core.conhecimento.caminho_resumo_estilo",
                            lambda: tmp_path / "resumo.txt")
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        assert bc.resumo_estilo() == ""

    def test_salvar_e_ler_resumo(self, tmp_path, monkeypatch):
        monkeypatch.setattr("core.conhecimento.caminho_resumo_estilo",
                            lambda: tmp_path / "resumo.txt")
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        bc.salvar_resumo_estilo("  Prefira poucas categorias.  ")
        assert bc.resumo_estilo() == "Prefira poucas categorias."

    def test_gerar_sem_planilhas_na_pasta_levanta(self, tmp_path, monkeypatch):
        monkeypatch.setattr("core.conhecimento.pasta_conhecimento", lambda: tmp_path)
        monkeypatch.setattr("core.conhecimento.caminho_resumo_estilo",
                            lambda: tmp_path / "resumo.txt")
        bc = BaseConhecimento(api_key="test-key", client=ClienteFalso())
        with pytest.raises(ValueError):
            bc.gerar_resumo_estilo()

    def test_gera_a_partir_da_pasta_e_salva(self, tmp_path, monkeypatch):
        _escrever_planilha(tmp_path / "pesquisa_a.xlsx", categoria="Trabalho")
        monkeypatch.setattr("core.conhecimento.pasta_conhecimento", lambda: tmp_path)
        monkeypatch.setattr("core.conhecimento.caminho_resumo_estilo",
                            lambda: tmp_path / "resumo.txt")
        cliente = ClienteFalso(texto_resumo="Prefira categorias amplas e consolide sinônimos.")
        bc = BaseConhecimento(api_key="test-key", client=cliente)

        resumo = bc.gerar_resumo_estilo()

        assert resumo == "Prefira categorias amplas e consolide sinônimos."
        assert bc.resumo_estilo() == resumo
        assert len(cliente.chamadas_responses) == 1
        assert "Trabalho" in cliente.chamadas_responses[0]["input"]

    def test_amostra_diversificada_prioriza_temas_diferentes(self):
        linhas = (
            [{"pergunta": "A", "resposta": f"ra{i}", "categoria": "X"} for i in range(5)]
            + [{"pergunta": "B", "resposta": "rb", "categoria": "Y"}]
        )
        amostra = BaseConhecimento._amostra_diversificada(linhas, max_exemplos=2)
        perguntas = {l["pergunta"] for l in amostra}
        assert perguntas == {"A", "B"}

    def test_amostra_nao_corta_quando_cabe_tudo(self):
        linhas = [{"pergunta": "A", "resposta": "r", "categoria": "X"}]
        assert BaseConhecimento._amostra_diversificada(linhas, max_exemplos=10) == linhas
