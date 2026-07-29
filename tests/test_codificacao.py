"""Testes de core.codificacao — CodificadorIA com OpenAI mockado."""

import json

import pytest

from core.codificacao import (
    MODOS_RESPOSTA,
    TIPOS_PERGUNTA,
    CodificadorIA,
    _formatar_few_shot,
)


class TestTaxonomias:
    def test_modos_resposta(self):
        assert set(MODOS_RESPOSTA) == {
            "simples", "multipla", "semiaberta_simples", "semiaberta_multipla"
        }
        assert all("label" in m and "descricao" in m for m in MODOS_RESPOSTA.values())

    def test_tipos_pergunta(self):
        assert set(TIPOS_PERGUNTA) == {
            "reconhecimento_marca", "satisfacao", "definicao_palavra",
            "local_moradia", "livre",
        }
        assert TIPOS_PERGUNTA["livre"]["instrucoes"] is None
        # Prompts não podem estar corrompidos (regressão do encoding antigo)
        for tipo, cfg in TIPOS_PERGUNTA.items():
            if cfg["instrucoes"]:
                assert "Ã" not in cfg["instrucoes"], f"prompt corrompido em {tipo}"
                assert "â†'" not in cfg["instrucoes"]


class TestImportSeguro:
    def test_instancia_sem_api_key(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        cod = CodificadorIA(banco=object(), conhecimento=object(), api_key=None)
        assert cod is not None

    def test_get_client_sem_chave_levanta(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        cod = CodificadorIA(banco=object(), conhecimento=object())
        with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
            cod._get_client()


class _RespostaFalsa:
    def __init__(self, texto):
        self.output_text = texto


class _RespostasFalsas:
    def __init__(self, texto="categoria X"):
        self.chamadas = []
        self._texto = texto

    def create(self, **kwargs):
        self.chamadas.append(kwargs)
        return _RespostaFalsa(self._texto)


class _ClienteFalso:
    def __init__(self, texto="categoria X"):
        self.responses = _RespostasFalsas(texto)


class _ConhecimentoComFerramenta:
    def ferramenta(self):
        return {"type": "file_search", "vector_store_ids": ["vs_123"]}

    def resumo_estilo(self):
        return ""


class _ConhecimentoComResumo:
    def ferramenta(self):
        return None

    def resumo_estilo(self):
        return "Prefira poucas categorias amplas; consolide sinônimos."


class TestChamarGpt:
    """_chamar_gpt usa a Responses API — único ponto que precisa saber da
    ferramenta de conhecimento; os fluxos que a chamam não mudam."""

    def test_anexa_ferramenta_de_conhecimento(self, codificador_offline, monkeypatch):
        cliente = _ClienteFalso()
        monkeypatch.setattr(codificador_offline, "_get_client", lambda: cliente)
        codificador_offline._conhecimento = _ConhecimentoComFerramenta()

        out = codificador_offline._chamar_gpt("system", "user")

        assert out == "categoria X"
        chamada = cliente.responses.chamadas[0]
        assert chamada["tools"] == [{"type": "file_search", "vector_store_ids": ["vs_123"]}]
        assert "base de conhecimento" in chamada["instructions"].lower()

    def test_sem_ferramenta_quando_conhecimento_indisponivel(self, codificador_offline,
                                                              monkeypatch):
        cliente = _ClienteFalso()
        monkeypatch.setattr(codificador_offline, "_get_client", lambda: cliente)

        codificador_offline._chamar_gpt("system", "user")

        chamada = cliente.responses.chamadas[0]
        assert chamada["tools"] == []
        assert chamada["instructions"] == "system"

    def test_omite_temperature_em_modelo_de_raciocinio(self, codificador_offline, monkeypatch):
        cliente = _ClienteFalso()
        monkeypatch.setattr(codificador_offline, "_get_client", lambda: cliente)

        codificador_offline._chamar_gpt("system", "user", modelo="o3-mini")

        assert "temperature" not in cliente.responses.chamadas[0]

    def test_inclui_temperature_em_modelo_padrao(self, codificador_offline, monkeypatch):
        cliente = _ClienteFalso()
        monkeypatch.setattr(codificador_offline, "_get_client", lambda: cliente)

        codificador_offline._chamar_gpt("system", "user", modelo="gpt-4o")

        assert cliente.responses.chamadas[0]["temperature"] == 0.1

    def test_inclui_resumo_de_estilo_quando_disponivel(self, codificador_offline, monkeypatch):
        cliente = _ClienteFalso()
        monkeypatch.setattr(codificador_offline, "_get_client", lambda: cliente)
        codificador_offline._conhecimento = _ConhecimentoComResumo()

        codificador_offline._chamar_gpt("system", "user")

        instrucoes = cliente.responses.chamadas[0]["instructions"]
        assert "Padrão de estilo" in instrucoes
        assert "Prefira poucas categorias amplas" in instrucoes

    def test_sem_resumo_nao_adiciona_bloco_de_estilo(self, codificador_offline, monkeypatch):
        cliente = _ClienteFalso()
        monkeypatch.setattr(codificador_offline, "_get_client", lambda: cliente)

        codificador_offline._chamar_gpt("system", "user")

        assert "Padrão de estilo" not in cliente.responses.chamadas[0]["instructions"]


class TestParsers:
    def test_parsear_categorias(self, codificador_offline):
        texto = '{"categorias": ["Preço", "Qualidade", ""]}'
        assert codificador_offline._parsear_categorias(texto) == ["Preço", "Qualidade"]

    def test_parsear_categorias_com_cerca(self, codificador_offline):
        texto = '```json\n{"categorias": ["A"]}\n```'
        assert codificador_offline._parsear_categorias(texto) == ["A"]

    def test_parsear_categorias_invalido(self, codificador_offline):
        assert codificador_offline._parsear_categorias("erro") == []

    def test_parsear_classificacoes(self, codificador_offline):
        texto = 'blabla {"classificacoes": [{"indice": 1, "categoria": "X"}]} fim'
        out = codificador_offline._parsear_classificacoes(texto)
        assert out == [{"indice": 1, "categoria": "X"}]

    def test_capitalizar(self):
        assert CodificadorIA._capitalizar("preço bom") == "Preço bom"
        assert CodificadorIA._capitalizar("") == ""
        assert CodificadorIA._capitalizar("Já ok") == "Já ok"

    def test_limpar(self, codificador_offline):
        assert codificador_offline._limpar('categoria: preço"') == "Preço"
        assert codificador_offline._limpar("") == "Nao_classificado"


class TestFewShot:
    def test_formata_corrigidos_e_aprovados(self):
        exemplos = [
            {"resposta": "otimo", "categoria": "Ótimo", "correto": True},
            {"resposta": "caro", "categoria": "Preço alto",
             "categoria_ia": "Caro", "correto": False},
        ]
        txt = _formatar_few_shot(exemplos)
        assert "ERROU" in txt
        assert "validados" in txt
        assert '"caro"' in txt and "Preço alto" in txt

    def test_vazio(self):
        assert _formatar_few_shot([]) == ""


class TestFuzzyECache:
    def test_fuzzy_match(self, codificador_offline):
        codificador_offline.carregar_codigos({"muito bom o evento": "Positivo"})
        assert codificador_offline._buscar_fuzzy("muito bom o evento!") == "Positivo"
        assert codificador_offline._buscar_fuzzy("péssimo") is None

    def test_codificar_usa_codigos_base(self, codificador_offline):
        codificador_offline.carregar_codigos({"gostei": "Positivo"})
        assert codificador_offline.codificar("gostei") == "Positivo"

    def test_codificar_vazio(self, codificador_offline):
        assert codificador_offline.codificar("") == "SEM_RESPOSTA"
        assert codificador_offline.codificar("nan") == "SEM_RESPOSTA"

    def test_cache_export_import(self, codificador_offline, tmp_path):
        codificador_offline._cache = {"livre::teste": "Categoria"}
        caminho = tmp_path / "cache.json"
        codificador_offline.exportar_cache(str(caminho))

        outro = CodificadorIA(banco=object(), conhecimento=object())
        outro.importar_cache(str(caminho))
        assert outro._cache["livre::teste"] == "Categoria"

    def test_adicionar_categoria(self, codificador_offline):
        codificador_offline.adicionar_categoria(" Nova ")
        codificador_offline.adicionar_categoria("Nova")
        assert codificador_offline.categorias == ["Nova"]


def _mock_gpt(respostas_por_marcador: dict):
    """
    Fabrica um _chamar_gpt falso: escolhe a resposta pelo primeiro marcador
    encontrado no texto do usuário.
    """
    chamadas = []

    def fake(self, system, user, max_tokens=2000, modelo=None):
        chamadas.append({"system": system, "user": user})
        for marcador, resposta in respostas_por_marcador.items():
            if marcador in user or marcador in system:
                return resposta if isinstance(resposta, str) else json.dumps(resposta)
        raise AssertionError(f"prompt inesperado: {user[:200]}")

    fake.chamadas = chamadas
    return fake


class TestCodificarLote:
    def test_fluxo_2_agentes(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "defina as categorias": {"categorias": ["Elogio", "Crítica"]},
            "Classifique CADA resposta": {"classificacoes": [
                {"indice": 1, "categoria": "Elogio"},
                {"indice": 2, "categoria": "Crítica"},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)

        out = codificador_offline.codificar_lote(
            ["adorei tudo", "detestei"], tipo="livre", contexto_custom="ctx"
        )
        assert out == ["Elogio", "Crítica"]
        # Categorias criadas ficam registradas
        assert "Elogio" in codificador_offline.categorias

    def test_respostas_vazias_sem_chamar_api(self, codificador_offline):
        out = codificador_offline.codificar_lote(["", "nan", None])
        assert out == ["SEM_RESPOSTA"] * 3

    def test_vazias_intercaladas_preservam_posicao(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "defina as categorias": {"categorias": ["Elogio"]},
            "Classifique CADA resposta": {"classificacoes": [
                {"indice": 1, "categoria": "Elogio"},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote(["", "bom", ""])
        assert out == ["SEM_RESPOSTA", "Elogio", "SEM_RESPOSTA"]

    def test_callback_progresso(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "defina as categorias": {"categorias": ["A"]},
            "Classifique CADA resposta": {"classificacoes": [
                {"indice": 1, "categoria": "A"},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        eventos = []
        codificador_offline.codificar_lote(
            ["x"], callback_progresso=lambda i, n, r, c: eventos.append((i, n, r, c))
        )
        assert eventos == [(0, 1, "x", "A")]

    def test_lista_anterior_vincula_nome_exato(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "LISTA FECHADA": {"classificacoes": [
                {"indice": 1, "categoria": "centro universitário celso lisboa"},
                {"indice": 2, "categoria": "SEM_RESPOSTA"},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote(
            ["celso lisboa", "???"],
            categorias_anteriores=["Centro Universitário Celso Lisboa", "UFRJ"],
        )
        # Capitalização corrigida para o nome EXATO da lista
        assert out[0] == "Centro Universitário Celso Lisboa"
        assert out[1] == "SEM_RESPOSTA"


class TestNormalizacao:
    def test_normalizar_marcas(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "dicionario": {"dicionario": {
                "coca cola": "Coca-Cola", "pepsi": "Pepsi",
            }},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote(
            ["coca cola", "pepsi", ""], tipo="reconhecimento_marca"
        )
        assert out == ["Coca-Cola", "Pepsi", "SEM_RESPOSTA"]

    def test_valor_fora_do_dicionario_vira_title(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({"dicionario": {"dicionario": {}}})
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote(
            ["marca desconhecida"], tipo="definicao_palavra"
        )
        assert out == ["Marca Desconhecida"]


class TestModos:
    def test_modo_multipla_explode_e_deduplica(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "defina as categorias": {"categorias": ["Esporte", "Lazer"]},
            "Classifique CADA resposta": {"classificacoes": [
                {"indice": 1, "categoria": "Esporte"},
                {"indice": 2, "categoria": "Lazer"},
                {"indice": 3, "categoria": "Esporte"},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote_modo(
            ["futebol, praia", "natação"], modo="multipla"
        )
        # futebol→Esporte, praia→Lazer; natação→Esporte
        assert out["resultado"] == ["Esporte, Lazer", "Esporte"]

    def test_modo_simples_retorna_resultado(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "defina as categorias": {"categorias": ["A"]},
            "Classifique CADA resposta": {"classificacoes": [
                {"indice": 1, "categoria": "A"},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote_modo(["x"], modo="simples")
        assert out == {"resultado": ["A"]}

    def test_modo_semiaberta(self, codificador_offline, monkeypatch):
        fake = _mock_gpt({
            "CATEGORIAS PRÉ-DEFINIDAS": {"classificacoes": [
                {"indice": 1, "categoria": "Trabalho", "nova": False},
                {"indice": 2, "categoria": "Renda extra", "nova": True},
                {"indice": 3, "categoria": None, "nova": False},
            ]},
        })
        monkeypatch.setattr(CodificadorIA, "_chamar_gpt", fake)
        out = codificador_offline.codificar_lote_modo(
            ["pelo emprego", "segunda renda", "???"],
            modo="semiaberta_simples",
            categorias_imputacao=["Trabalho", "Hobby"],
        )
        assert out["imputado"] == ["Trabalho", "", ""]
        assert out["novo"] == ["", "Renda extra", ""]

    def test_semiaberta_todas_vazias(self, codificador_offline):
        out = codificador_offline.codificar_lote_modo(
            ["", "nan"], modo="semiaberta_simples"
        )
        assert out["imputado"] == ["", ""]
        assert out["novo"] == ["", ""]
