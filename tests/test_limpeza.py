"""Testes de core.limpeza — regras de pulo e limpeza genérica."""

from io import BytesIO

import pandas as pd
import pytest

from core.limpeza import (
    aplicar_limpeza,
    avaliar_regras,
    extrair_json,
    extrair_texto_docx,
    montar_resumo_perguntas,
    validar_regras,
)


@pytest.fixture
def df_limpeza():
    return pd.DataFrame({
        "respondent_id": ["1", "2", "3", "4", "4", "6"],
        "Pesquisador:":  ["Ana", "Ana", "TESTE", "Bia", "Bia", None],
        "Tem filhos?":   ["Sim", "Não", "Sim", "Não", "Não", "Sim"],
        "Quantos filhos?": [2, 3, 1, None, None, 2],
    })


@pytest.fixture
def perguntas_limpeza():
    return [
        {"num": "P01", "pergunta": "Tem filhos?", "tipo": "RU",
         "colunas": ["Tem filhos?"], "cols_outros": []},
        {"num": "P02", "pergunta": "Quantos filhos?", "tipo": "MEDIA",
         "colunas": ["Quantos filhos?"], "cols_outros": []},
    ]


@pytest.fixture
def regra_pulo():
    return {
        "id": "R1", "tipo": "pulo",
        "descricao": "Quem não tem filhos não responde P02",
        "se_pergunta": "P01", "se_valores": ["Não"],
        "perguntas_alvo": ["P02"], "ativa": True,
    }


class TestValidarRegras:
    def test_regra_valida(self, perguntas_limpeza):
        regras = validar_regras([{
            "tipo": "pulo", "descricao": "x",
            "se_pergunta": "P01", "se_valores": ["Não"],
            "perguntas_alvo": ["P02"],
        }], perguntas_limpeza)
        assert len(regras) == 1
        assert regras[0]["id"] == "R1"
        assert regras[0]["ativa"] is True

    def test_descarta_pergunta_inexistente(self, perguntas_limpeza):
        regras = validar_regras([{
            "se_pergunta": "P99", "se_valores": ["Não"], "perguntas_alvo": ["P02"],
        }], perguntas_limpeza)
        assert regras == []

    def test_descarta_sem_valores(self, perguntas_limpeza):
        regras = validar_regras([{
            "se_pergunta": "P01", "se_valores": [], "perguntas_alvo": ["P02"],
        }], perguntas_limpeza)
        assert regras == []

    def test_filtra_alvo_invalido_e_autoreferencia(self, perguntas_limpeza):
        regras = validar_regras([{
            "se_pergunta": "P01", "se_valores": ["Não"],
            "perguntas_alvo": ["P01", "P02", "P99"],
        }], perguntas_limpeza)
        assert regras[0]["perguntas_alvo"] == ["P02"]

    def test_encerramento_expande_seguintes(self, perguntas_limpeza):
        regras = validar_regras([{
            "tipo": "encerramento",
            "se_pergunta": "P01", "se_valores": ["Não"],
            "perguntas_alvo": [],
        }], perguntas_limpeza)
        assert regras[0]["perguntas_alvo"] == ["P02"]

    def test_encerramento_marca_excluir_linha(self, perguntas_limpeza):
        regras = validar_regras([{
            "tipo": "encerramento",
            "se_pergunta": "P01", "se_valores": ["Não"],
            "perguntas_alvo": [],
        }, {
            "tipo": "pulo",
            "se_pergunta": "P01", "se_valores": ["Não"],
            "perguntas_alvo": ["P02"],
        }], perguntas_limpeza)
        assert regras[0]["excluir_linha"] is True
        assert regras[1]["excluir_linha"] is False

    def test_encerramento_na_ultima_mantido(self, perguntas_limpeza):
        # Mesmo sem perguntas seguintes, o encerramento exclui a linha
        regras = validar_regras([{
            "tipo": "encerramento",
            "se_pergunta": "P02", "se_valores": ["1"],
            "perguntas_alvo": [],
        }], perguntas_limpeza)
        assert len(regras) == 1
        assert regras[0]["excluir_linha"] is True
        assert regras[0]["perguntas_alvo"] == []


class TestAvaliarRegras:
    def test_contagem_violacoes(self, df_limpeza, perguntas_limpeza, regra_pulo):
        aval = avaliar_regras(df_limpeza, perguntas_limpeza, [regra_pulo])
        linha = aval.iloc[0]
        # Condição "Não": respondentes 2, 4, 4(dup) = 3 linhas
        assert linha["Respondentes na condição"] == 3
        # Violação: respondeu P02 mesmo com "Não" → só o id 2
        assert linha["Violações (linhas)"] == 1
        assert linha["Células a limpar"] == 1

    def test_match_por_prefixo(self, perguntas_limpeza):
        df = pd.DataFrame({
            "respondent_id": ["1"],
            "Tem filhos?": ["Não (AGRADEÇA E ENCERRE)"],
            "Quantos filhos?": [5],
        })
        regra = {
            "id": "R1", "tipo": "pulo", "descricao": "x",
            "se_pergunta": "P01", "se_valores": ["Não"],
            "perguntas_alvo": ["P02"], "ativa": True,
        }
        aval = avaliar_regras(df, perguntas_limpeza, [regra])
        assert aval.iloc[0]["Violações (linhas)"] == 1


@pytest.fixture
def regra_encerramento():
    return {
        "id": "R2", "tipo": "encerramento",
        "descricao": "Quem não tem filhos não é qualificado",
        "se_pergunta": "P01", "se_valores": ["Não"],
        "perguntas_alvo": ["P02"], "excluir_linha": True, "ativa": True,
    }


class TestAvaliarEncerramento:
    def test_acao_e_linhas_afetadas(self, df_limpeza, perguntas_limpeza,
                                    regra_encerramento):
        aval = avaliar_regras(df_limpeza, perguntas_limpeza, [regra_encerramento])
        linha = aval.iloc[0]
        assert linha["Ação"] == "excluir linha (não qualificado)"
        # Toda linha na condição é afetada, respondeu ou não as seguintes
        assert linha["Violações (linhas)"] == 3
        assert linha["Células a limpar"] == 0


class TestAplicarLimpeza:
    def test_encerramento_remove_linha(self, df_limpeza, perguntas_limpeza,
                                       regra_encerramento):
        df_limpo, relatorio, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [regra_encerramento],
            remover_sem_resposta=False, remover_duplicados=False,
        )
        # ids 2, 4 e 4(dup) responderam "Não" → linhas removidas da base
        assert resumo["linhas_encerramento_removidas"] == 3
        assert "2" not in list(df_limpo["respondent_id"])
        assert "4" not in list(df_limpo["respondent_id"])
        assert len(df_limpo) == 3
        acao = "linha removida (não qualificado — encerramento)"
        assert (relatorio["acao"] == acao).sum() == 3

    def test_encerramento_opcional_vira_pulo(self, df_limpeza, perguntas_limpeza,
                                             regra_encerramento):
        df_limpo, _, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [regra_encerramento],
            remover_sem_resposta=False, remover_duplicados=False,
            excluir_nao_qualificados=False,
        )
        # Com a opção desligada, só limpa as células (comportamento antigo)
        assert resumo["linhas_encerramento_removidas"] == 0
        assert len(df_limpo) == 6
        assert resumo["celulas_limpas"] == 1

    def test_total_e_base_qualificada(self, df_limpeza, perguntas_limpeza,
                                      regra_encerramento):
        # "Total de respostas obtidas" = base qualificada final
        df_limpo, _, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [regra_encerramento],
        )
        assert resumo["linhas_depois"] == len(df_limpo)
        assert (df_limpo["Tem filhos?"] == "Não").sum() == 0

    def test_regra_de_pulo_limpa_celulas(self, df_limpeza, perguntas_limpeza, regra_pulo):
        df_limpo, relatorio, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [regra_pulo],
            remover_sem_resposta=False, remover_duplicados=False,
        )
        # id 2 respondeu "Não" mas tinha 3 filhos → célula apagada
        linha_2 = df_limpo[df_limpo["respondent_id"] == "2"]
        assert pd.isna(linha_2["Quantos filhos?"].iloc[0])
        assert resumo["celulas_limpas"] == 1
        assert (relatorio["acao"] == "respostas removidas (pulo não respeitado)").sum() == 1

    def test_regra_inativa_nao_aplica(self, df_limpeza, perguntas_limpeza, regra_pulo):
        regra = dict(regra_pulo, ativa=False)
        _, _, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [regra],
            remover_sem_resposta=False, remover_duplicados=False,
        )
        assert resumo["celulas_limpas"] == 0

    def test_remove_duplicados(self, df_limpeza, perguntas_limpeza):
        df_limpo, _, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [],
            remover_sem_resposta=False, remover_duplicados=True,
        )
        assert resumo["linhas_duplicadas_removidas"] == 1
        assert df_limpo["respondent_id"].duplicated().sum() == 0

    def test_remove_testes_de_campo(self, df_limpeza, perguntas_limpeza):
        df_limpo, relatorio, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [],
            remover_sem_resposta=False, remover_duplicados=False,
            col_teste="Pesquisador:",
        )
        # id 3 (TESTE) e id 6 (vazio) removidos
        assert resumo["linhas_teste_removidas"] == 2
        assert "3" not in list(df_limpo["respondent_id"])
        assert "6" not in list(df_limpo["respondent_id"])

    def test_exclusao_manual(self, df_limpeza, perguntas_limpeza):
        df_limpo, _, resumo = aplicar_limpeza(
            df_limpeza, perguntas_limpeza, [],
            remover_sem_resposta=False, remover_duplicados=False,
            ids_excluir=["1", "999"],
        )
        assert resumo["linhas_excluidas_manual"] == 1
        assert "1" not in list(df_limpo["respondent_id"])

    def test_remove_linhas_vazias(self, perguntas_limpeza):
        df = pd.DataFrame({
            "respondent_id": ["1", "2"],
            "Tem filhos?": ["Sim", None],
            "Quantos filhos?": [2, None],
        })
        df_limpo, _, resumo = aplicar_limpeza(df, perguntas_limpeza, [])
        assert resumo["linhas_vazias_removidas"] == 1
        assert len(df_limpo) == 1

    def test_resumo_completo(self, df_limpeza, perguntas_limpeza, regra_pulo):
        _, _, resumo = aplicar_limpeza(df_limpeza, perguntas_limpeza, [regra_pulo])
        assert resumo["linhas_antes"] == 6
        assert set(resumo) >= {
            "linhas_antes", "linhas_depois", "celulas_limpas",
            "linhas_vazias_removidas", "linhas_duplicadas_removidas",
        }

    def test_indice_resetado(self, df_limpeza, perguntas_limpeza):
        df_limpo, _, _ = aplicar_limpeza(df_limpeza, perguntas_limpeza, [])
        assert list(df_limpo.index) == list(range(len(df_limpo)))


class TestExtrairJson:
    def test_json_puro(self):
        assert extrair_json('{"regras": []}') == {"regras": []}

    def test_json_com_cerca_markdown(self):
        texto = '```json\n{"regras": [{"tipo": "pulo"}]}\n```'
        assert extrair_json(texto)["regras"][0]["tipo"] == "pulo"

    def test_json_com_texto_em_volta(self):
        texto = 'Aqui está:\n{"regras": []}\nEspero ter ajudado!'
        assert extrair_json(texto) == {"regras": []}

    def test_invalido_levanta(self):
        with pytest.raises(Exception):
            extrair_json("nada de json")


class TestDocx:
    def test_extrair_texto_docx(self):
        from docx import Document

        doc = Document()
        doc.add_paragraph("P1. Você tem filhos?")
        doc.add_paragraph("Se NÃO, pule para a P10.")
        tabela = doc.add_table(rows=1, cols=2)
        tabela.rows[0].cells[0].text = "Sim"
        tabela.rows[0].cells[1].text = "Não"
        bio = BytesIO()
        doc.save(bio)

        texto = extrair_texto_docx(bio.getvalue())
        assert "P1. Você tem filhos?" in texto
        assert "Se NÃO, pule para a P10." in texto
        assert "Sim | Não" in texto


class TestResumoPerguntas:
    def test_resumo_inclui_valores(self, df_limpeza, perguntas_limpeza):
        resumo = montar_resumo_perguntas(df_limpeza, perguntas_limpeza)
        assert 'P01 [RU] "Tem filhos?"' in resumo
        assert "Sim" in resumo and "Não" in resumo
