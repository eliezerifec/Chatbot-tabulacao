"""Testes de core.tabela — tabulação de perguntas."""

import pandas as pd
import pytest

from core.tabela import (
    auto_ordenar,
    ordem_fixa,
    preparar_aberturas,
    tabular_aberta,
    tabular_grid_item,
    tabular_grid_media,
    tabular_media,
    tabular_nps,
    tabular_pergunta,
    tabular_ru_rm,
)


def _linha(tab: pd.DataFrame, label: str) -> pd.Series:
    filtro = tab[tab[" "] == label]
    assert not filtro.empty, f"linha '{label}' não encontrada em {list(tab[' '])}"
    return filtro.iloc[0]


class TestTabularRU:
    def test_contagens_e_percentuais(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        p_ru = next(p for p in perguntas_sm if p["tipo"] == "RU")
        tab = tabular_ru_rm(df, p_ru)

        assert int(_linha(tab, "Sim")["Total"]) == 6
        assert int(_linha(tab, "Não")["Total"]) == 2
        assert int(_linha(tab, "Total")["Total"]) == 8
        assert _linha(tab, "Sim")["%"] == pytest.approx(6 / 8)
        assert _linha(tab, "Total")["%"] == 1.0

    def test_exclui_valores_vazios_e_nao_se_aplica(self):
        df = pd.DataFrame({"Q?": ["Sim", "-", "NÃO SE APLICA (teste)", "Não", None]})
        p = {"tipo": "RU", "colunas": ["Q?"], "cols_outros": []}
        tab = tabular_ru_rm(df, p)
        labels = list(tab[" "])
        assert "Sim" in labels and "Não" in labels
        assert "-" not in labels
        assert not any(l.startswith("NÃO SE APLICA") for l in labels)

    def test_exclui_nao_soube_avaliar(self):
        df = pd.DataFrame({"Q?": ["Bom", "Não soube avaliar", "Bom"]})
        p = {"tipo": "RU", "colunas": ["Q?"], "cols_outros": []}
        tab = tabular_ru_rm(df, p)
        assert "Não soube avaliar" not in list(tab[" "])

    def test_ordem_manual(self):
        df = pd.DataFrame({"Q?": ["B", "A", "B", "C", "B", "A"]})
        p = {"tipo": "RU", "colunas": ["Q?"], "cols_outros": [],
             "ordem": ["C", "A", "B"]}
        tab = tabular_ru_rm(df, p)
        assert list(tab[" "])[:3] == ["C", "A", "B"]

    def test_sim_nao_talvez_ordem_fixa(self):
        df = pd.DataFrame({"Q?": ["Talvez", "Não", "Não", "Não", "Sim"]})
        p = {"tipo": "RU", "colunas": ["Q?"], "cols_outros": []}
        tab = tabular_ru_rm(df, p)
        assert list(tab[" "])[:3] == ["Sim", "Não", "Talvez"]

    def test_escala_1a5_decrescente(self):
        df = pd.DataFrame({"Q?": ["1", "1", "1", "3", "5", "2"]})
        p = {"tipo": "RU", "colunas": ["Q?"], "cols_outros": []}
        tab = tabular_ru_rm(df, p)
        assert list(tab[" "])[:4] == ["5", "3", "2", "1"]

    def test_opcoes_com_encerre_limpas_e_agregadas(self):
        df = pd.DataFrame({"Q?": [
            "Não (AGRADEÇA E ENCERRE A PESQUISA)",
            "Não. Por quê?",
            "Sim",
        ]})
        p = {"tipo": "RU", "colunas": ["Q?"], "cols_outros": []}
        tab = tabular_ru_rm(df, p)
        # Sufixos removidos e variantes de "Não" agregadas na opção-mãe
        assert list(tab[" "])[:2] == ["Sim", "Não"]
        assert int(_linha(tab, "Não")["Total"]) == 2
        assert not any("ENCERRE" in l for l in tab[" "])


class TestTabularRM:
    def test_outro_com_subitens(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        p_rm = next(p for p in perguntas_sm if p["tipo"] == "RM")
        tab = tabular_ru_rm(df, p_rm)

        # Esporte marcado por 101,102,104,107 = 4; Cultura por 101,103,104,108 = 4
        assert int(_linha(tab, "Esporte")["Total"]) == 4
        assert int(_linha(tab, "Cultura")["Total"]) == 4
        # Outro preenchido por 104 (Dança) e 105 (Culinária)
        assert int(_linha(tab, "Outro")["Total"]) == 2
        # Sub-itens codificados aparecem com is_sub=True
        assert bool(_linha(tab, "Dança")["is_sub"]) is True
        assert bool(_linha(tab, "Culinária")["is_sub"]) is True
        # Base: respondentes com pelo menos uma marcação = 101..105,107,108 = 7
        assert int(_linha(tab, "Total")["Total"]) == 7

    def test_mostrar_outro_false_oculta_subitens(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        p_rm = dict(next(p for p in perguntas_sm if p["tipo"] == "RM"))
        p_rm["mostrar_outro"] = False
        tab = tabular_ru_rm(df, p_rm)
        assert "Outro" in list(tab[" "])
        assert "Dança" not in list(tab[" "])


class TestTabularAberta:
    def test_explode_por_virgula(self):
        df = pd.DataFrame({"A_cod": ["Preço, Qualidade", "Preço", None, "-"]})
        p = {"tipo": "ABERTA", "colunas": ["A_cod"], "col_cod": "A_cod"}
        tab = tabular_aberta(df, p)
        assert int(_linha(tab, "Preço")["Total"]) == 2
        assert int(_linha(tab, "Qualidade")["Total"]) == 1
        assert int(_linha(tab, "Total")["Total"]) == 2  # respondentes válidos

    def test_soma_subcampos_cols_cod(self):
        df = pd.DataFrame({
            "C1_cod": ["Bom", "Ruim", None],
            "C2_cod": ["Bom", None, None],
        })
        p = {"tipo": "ABERTA", "colunas": ["C1", "C2"],
             "cols_cod": ["C1_cod", "C2_cod"]}
        tab = tabular_aberta(df, p)
        assert int(_linha(tab, "Bom")["Total"]) == 2
        # Respondentes: linhas com resposta em qualquer subcampo = 2
        assert int(_linha(tab, "Total")["Total"]) == 2


class TestTabularMedia:
    def test_media(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        p = next(p for p in perguntas_sm if p["tipo"] == "MEDIA")
        tab = tabular_media(df, p)
        # (3+1+2+5+1+0+4+2)/8 = 2.25
        assert _linha(tab, "Média")["Total"] == pytest.approx(2.25)
        assert int(_linha(tab, "Total")["Total"]) == 8

    def test_media_vazia(self):
        df = pd.DataFrame({"N": [None, None]})
        tab = tabular_media(df, {"colunas": ["N"]})
        assert _linha(tab, "Média")["Total"] == 0


class TestTabularNPS:
    def test_blocos_e_calculo(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        p = next(p for p in perguntas_sm if p["tipo"] == "NPS")
        tab = tabular_nps(df, p)

        # Notas: 10,9,7,8,3,6,10,10 → prom(>=9)=4, neut(7-8)=2, detr(<=6)=2
        assert int(_linha(tab, "Promotores")["Total"]) == 4
        assert int(_linha(tab, "Neutros")["Total"]) == 2
        assert int(_linha(tab, "Detratores")["Total"]) == 2
        # NPS = (4-2)/8*100 = 25.0
        assert _linha(tab, "NPS")["Total"] == pytest.approx(25.0)
        # Separadores presentes
        assert tab["is_sep"].sum() == 3

    def test_nps_vazio(self):
        df = pd.DataFrame({"N": [None]})
        tab = tabular_nps(df, {"colunas": ["N"]})
        assert tab.empty


class TestTabularGrid:
    def test_escala_numerica_decrescente(self, df_grid):
        # Padrão IFec: escala 1-5 exibida de 5 → 1
        tab = tabular_grid_item(df_grid, "Avalie os itens…Atendimento")
        labels = [l for l in tab[" "] if l != "Total"]
        assert labels == ["5", "4", "3", "2", "1"]
        assert int(_linha(tab, "Total")["Total"]) == 8
        assert _linha(tab, "5")["%"] == pytest.approx(2 / 8)

    def test_sim_nao_ordem_fixa(self):
        df = pd.DataFrame({"Item": ["Não", "Sim", "Não", "Não", "Talvez"]})
        tab = tabular_grid_item(df, "Item")
        labels = [l for l in tab[" "] if l != "Total"]
        assert labels == ["Sim", "Não", "Talvez"]

    def test_escala_texto(self):
        df = pd.DataFrame({"Item": ["Sim", "Não", "Sim", "Sim"]})
        tab = tabular_grid_item(df, "Item")
        assert int(_linha(tab, "Sim")["Total"]) == 3


class TestTabularPergunta:
    def test_dispatch(self, base_sm, perguntas_sm):
        df, _, _ = base_sm
        for p in perguntas_sm:
            tab = tabular_pergunta(df, p)
            assert not tab.empty

    def test_tipo_desconhecido_vazio(self, base_sm):
        df, _, _ = base_sm
        tab = tabular_pergunta(df, {"tipo": "IGNORAR", "colunas": []})
        assert tab.empty


class TestTabularGridMedia:
    def test_media_por_item(self, df_grid):
        tab = tabular_grid_media(df_grid, "Avalie os itens…Atendimento")
        # (1+2+3+4+5+5+4+3)/8 = 3.375 → 3.38
        assert _linha(tab, "Média")["Total"] == pytest.approx(3.38)
        assert int(_linha(tab, "Total")["Total"]) == 8

    def test_escala_nao_numerica_vazia(self):
        df = pd.DataFrame({"Item": ["Sim", "Não", "Sim"]})
        tab = tabular_grid_media(df, "Item")
        assert tab.empty


class TestOrdemFixa:
    def test_sim_nao_talvez(self):
        assert ordem_fixa(["Não", "Sim"]) == ["Sim", "Não"]
        assert ordem_fixa(["Talvez", "Sim", "Não"]) == ["Sim", "Não", "Talvez"]

    def test_escala_numerica_decrescente(self):
        assert ordem_fixa(["3", "1", "5"]) == ["5", "3", "1"]

    def test_fora_do_padrao_retorna_none(self):
        assert ordem_fixa(["Banana", "Sim"]) is None
        assert ordem_fixa(["7", "12"]) is None  # não é escala 1-5
        assert ordem_fixa([]) is None


class TestAutoOrdenar:
    def test_faixas_salariais(self):
        labels = [
            "De R$ 2.001 a R$ 5.000",
            "Até R$ 1.000",
            "Acima de R$ 5.000",
            "Não tenho renda",
        ]
        ordenado = auto_ordenar(labels)
        assert ordenado[0] == "Não tenho renda"
        assert ordenado[-1] == "Acima de R$ 5.000"

    def test_sem_padrao_mantem(self):
        labels = ["Banana", "Abacaxi"]
        assert auto_ordenar(labels) == labels


class TestPrepararAberturas:
    def test_total_primeiro(self, base_sm):
        df, _, _ = base_sm
        ab = preparar_aberturas(df, ["Você já visitou o Sesc?"])
        assert ab[0][0] == "Total"
        assert len(ab[0][1]) == len(df)
        labels = [a[0] for a in ab[1:]]
        assert labels == ["Não", "Sim"]  # ordenado
        assert len(ab[1][1]) == 2  # Não
        assert len(ab[2][1]) == 6  # Sim

    def test_coluna_inexistente_ignorada(self, base_sm):
        df, _, _ = base_sm
        ab = preparar_aberturas(df, ["nao_existe"])
        assert len(ab) == 1
