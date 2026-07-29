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

### Base de conhecimento
Envie planilhas de codificações já validadas — aceita tanto o formato próprio
do dicionário histórico quanto a saída direta da tela Codificador (uma aba
por pergunta, sem precisar reformatar; veja `core/conhecimento.py`). Elas
viram uma base de conhecimento (vector store da OpenAI) consultada
automaticamente pelo Codificador via `file_search` em toda codificação
futura, para manter o padrão entre pesquisas. Diferente do few-shot manual, o
tamanho do prompt não cresce conforme a base cresce — a OpenAI busca e
injeta só os trechos relevantes.

Para não precisar subir os arquivos toda vez: coloque as planilhas em
`dados/base_conhecimento/` (ou aponte `CONHECIMENTO_PASTA` para uma pasta já
existente, ex.: de rede) — a pasta é sincronizada automaticamente na primeira
codificação de cada sessão do app, e também pode ser sincronizada na hora
pelo botão da tela "Base de conhecimento".

O `file_search` só busca exemplos parecidos com a pergunta atual — bom para
manter consistência quando o mesmo tema se repete entre pesquisas, mas não
ensina o padrão geral para uma pergunta de assunto novo. Para isso, a tela
"Base de conhecimento" também tem um botão "Gerar/atualizar resumo com IA":
analisa uma amostra da pasta e escreve um resumo curto (granularidade das
categorias, consolidação de sinônimos, nomenclatura), editável manualmente,
que passa a entrar em toda codificação com custo fixo e pequeno — sem reler
a base inteira a cada chamada.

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
  codificacao.py      CodificadorIA (2 agentes OpenAI, Responses API)
  pipeline.py         Lógica do pipeline (merge, dedupe, notas)
  aprendizado.py      Banco de aprendizado (Supabase + SQLite)
  conhecimento.py     Base de conhecimento (vector store OpenAI, file_search)
  biblioteca.py       Biblioteca histórica de codificação (Excel, legado)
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
- `CONHECIMENTO_VECTOR_STORE_ID` — opcional, fixa o vector store da base de
  conhecimento. Sem essa variável, o app procura por nome
  ("IFec - Biblioteca de Codificacao") e cria automaticamente se não existir.
- `CONHECIMENTO_PASTA` — opcional, pasta sincronizada automaticamente com a
  base de conhecimento. Padrão: `dados/base_conhecimento/` (já ignorada pelo
  git). Use para apontar direto para uma pasta de rede já existente com os
  arquivos de codificação, sem precisar copiá-los para dentro do projeto.

## Desenvolvimento

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py   # rodar o app
python -m pytest tests/ -q       # rodar a suite de testes
```
