# Codificador IFec

App em produção: [codificador.streamlit.app](https://codificador.streamlit.app/)

## Modos de uso

### Pipeline completo
Automatiza o fluxo inteiro: base bruta do SurveyMonkey → base final + tabulação.

1. **Upload** — base exportada do SurveyMonkey (.xlsx/.csv, cabeçalho em 2 linhas)
   e o questionário em Word (.docx). O questionário deve descrever os pulos
   (ex.: "Se NÃO, pule para a P10", "AGRADEÇA E ENCERRE A PESQUISA").
2. **Limpeza** *(checkpoint)* — a IA lê o questionário, extrai as regras de pulo
   e mostra quantas violações cada uma encontra. Você aprova/desativa regras
   antes de aplicar. Também remove linhas vazias, respondentes duplicados,
   testes de campo (coluna Pesquisador vazia ou "TESTE") e aceita uma lista de
   respondent_ids para exclusão manual. Gera relatório de tudo que foi alterado.
3. **Codificação** — as colunas abertas ("Outro. Qual?", subcampos "1:/2:/3:")
   são detectadas automaticamente; subcolunas da mesma pergunta recebem o mesmo
   conjunto de categorias, e categorias repetidas do mesmo respondente contam
   uma vez só.
4. **Categorias** *(checkpoint)* — revise, renomeie ou una as categorias criadas
   pela IA antes do merge.
5. **Base final** — as colunas codificadas (`_cod`) entram ao lado das originais;
   escolha as colunas de sistema a excluir e as aberturas (cruzamentos, ex.:
   Localização) e baixe a base final, o relatório de limpeza e a tabulação em
   Excel + PowerPoint. As notas de pulo das regras aprovadas entram nas tabelas.

### Codificador
Fluxo original: arquivo com uma aba por pergunta aberta → codificação IA →
base codificada.

### Tabulação automática
Tabulação direta de uma base (sem codificar): detecta perguntas RU/RM/Grid/
Aberta/Média/NPS e gera Excel + PowerPoint.

## Arquitetura

```
streamlit_app.py      Entrada do deploy (sidebar + roteamento)
ui/                   Telas Streamlit
  theme.py            Identidade visual IFec (CSS e componentes)
  pipeline.py         Pipeline completo (5 etapas)
  codificador.py      Wizard do Codificador (4 passos)
  tabulacao.py        Tabulação automática
  util.py             Helpers de sessão/IO/exportação
core/                 Lógica de negócio pura (sem Streamlit, 100% testável)
  leitura.py          set_header e leitura de bases SurveyMonkey
  perguntas.py        Detecção de perguntas (RU/RM/GRID/ABERTA/MEDIA/NPS)
  tabela.py           Tabulação
  excel.py            Exportação Excel formatada
  ppt.py              PowerPoint no template Sesc/IFec
  limpeza.py          Regras de pulo (IA) + motor de limpeza
  codificacao.py      CodificadorIA (2 agentes OpenAI)
  pipeline.py         Lógica do pipeline (merge, dedupe, notas)
  aprendizado.py      Banco de aprendizado (Supabase + SQLite)
  biblioteca.py       Biblioteca histórica de codificação (Excel)
tests/                Suite pytest (174 testes; OpenAI mockado)
```

Os módulos antigos (`tabulador.py`, `codificador.py`, `limpeza.py`,
`gerador_ppt.py`, `aprendizado.py`, `biblioteca_codificacao.py`) viraram
shims finos que reexportam a API de `core/` — o app legado em Tkinter
(`legacy_tkinter_app.py`) continua funcionando.

## Configuração

- `OPENAI_API_KEY` — obrigatória para limpeza por questionário e codificação.
  Local: arquivo `.env` na pasta do projeto. Deploy: Secrets do Streamlit.
  (Importar os módulos **não** exige a chave; ela só é validada ao chamar a IA.)
- `TEMPLATE_PPT_PATH` — opcional, caminho de um template .pptx alternativo.
- `SUPABASE_URL` / `SUPABASE_KEY` — opcionais, banco de aprendizado coletivo.

## Desenvolvimento

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py   # rodar o app
python -m pytest tests/ -q       # rodar a suite de testes
```
