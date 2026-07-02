# Padrão de pesquisa IFec — do dado bruto ao entregável

Referência extraída da comparação entre a saída do Codificador (pipeline
completo) e o trabalho manual do pesquisador na pesquisa **Novo Ensino Médio
2025 (Senac / Icaraí)**:

| Gerado pelo Codificador | Feito à mão (padrão-ouro) |
|---|---|
| `tabulacao_CODIFICADOR.xlsx`, `base_final_CODIFICADOR.xlsx`, `apresentacao_CODIFICADOR.pptx` | `tabulação_V2.xlsx`, `3_Base_Imputacoes_Saída.xlsx`, `Apresentação Ensino Médio_2025.pptx` + `Tabelas_Cruzamentos.Rmd` (TabIFec/R) |

Este documento é o **padrão de pensamento** para qualquer pesquisa futura:
tudo que o processo manual faz e o automático ainda não faz (ou faz
diferente) está registrado aqui como regra.

---

## 1. Universo da base final: só qualificados e completos

**A diferença mais importante de todas.** O gerado tabulou 2.117
respondentes; o manual, 227.

- Respondente que cai em **encerramento de triagem** ("Nenhum dos citados
  acima (ENCERRE)", "Não (AGRADEÇA E ENCERRE A PESQUISA)", escola pública
  quando o alvo é particular) **sai da base inteira** — a linha é removida,
  não apenas as células posteriores.
- "Total de respostas obtidas" = base qualificada final (227), nunca o total
  coletado.
- Toda tabela tem % calculado sobre a base de quem respondeu a pergunta
  (respondentes válidos), que após o filtro tende a ser a base cheia.

> Regra prática: regras de tipo "encerramento" ⇒ excluir a linha.
> Regras de tipo "pulo" ⇒ limpar as células das perguntas puladas.

## 2. Higiene de rótulos (títulos e opções)

Instruções operacionais de campo **nunca aparecem no entregável**:

- Nos **títulos das perguntas**, remover sufixos: `(RESPOSTA ÚNICA)`,
  `(RESPOSTA MÚLTIPLA - ESTIMULADA)`, `(RESPOSTA ABERTA)`, `(ESPONTÂNEA)`,
  `(MOSTRAR O TABLET)`, `(ATÉ TRÊS RESPOSTAS – ...)` etc.
- Nas **opções de resposta**, remover `(ENCERRE)` e
  `(AGRADEÇA E ENCERRE A PESQUISA)`:
  - "Pública (do governo...) (AGRADEÇA E ENCERRE A PESQUISA)" → "Pública (do governo...)"
  - "Acho que não prepara adequadamente para o vestibular (ENCERRE)" → sem o sufixo
- Opções compostas com follow-up voltam à opção-mãe: **"Não. Por quê?" → "Não"**
  (o "por quê" vira a tabela aberta seguinte).
- Numeração de pergunta sem zero à esquerda: `P1.`, `P2.`, ... (não `P01.`).

## 3. Imputações (antes de tabular)

- Opção "Mais de 5. Quantas?" → substituir pelo valor do campo aberto +
  sufixo da unidade (ex.: "6 pessoas", "7 pessoas").
- Semiabertas: a resposta aberta classificada em opção existente é imputada
  na própria coluna da pergunta (por isso a base manual se chama
  `Base_Imputacoes`).

## 4. Ordenação das opções nas tabelas

| Tipo de pergunta | Ordem |
|---|---|
| Escala 1–5 | **5 → 4 → 3 → 2 → 1** (decrescente) |
| Sim/Não/Talvez | **Sim, Não, Talvez** (fixa) |
| Faixas de preço/renda | ordem crescente natural da faixa ("Até R$..." → "Acima de R$...") |
| Nº de pessoas no domicílio | "Somente eu", "2 pessoas", ... crescente |
| Abertas codificadas | frequência decrescente |
| 0–10 (recomendação) | frequência decrescente |

## 5. Perguntas de grade (escala por item)

Para cada item da grade 1–5 (ex.: "Qualidade de ensino", "Proximidade"...):

1. Tabela de distribuição (ordenada 5→1, com Total);
2. **Tabela de Média logo abaixo** (Média + Total) — o gerado hoje não emite
   a média por item.

A escala 0–10 de recomendação neste projeto foi tratada como distribuição
simples (sem blocos NPS) — blocos NPS são opcionais, decisão por projeto.

## 6. Curadoria das categorias da IA

- **Consolidar sinônimos**: "Vontade dos filhos" + "Escolha do neto" +
  "Objetivo dos filhos" viraram uma só categoria "Decisão dos filhos" no
  manual. Preferir menos categorias, mais fortes (o manual raramente passa
  de ~15 categorias relevantes por pergunta; cauda de menções únicas é
  aceitável em abertas de nome próprio).
- Em pergunta **fechada RU**, categorias inventadas pela IA que não são
  opções do questionário são removidas ou fundidas na opção correta
  (ex.: P30 manteve só Sim/Não/Talvez; "Não conhece o ensino do Senac",
  "Não sabe" etc. saíram, e todo "Não..." colapsou em "Não").
- Categorias iniciando com "Não" que são variações da opção "Não" → "Não".
- "Prefiro não responder" é uma linha legítima e permanece.
- Sob "Outro": as categorias codificadas aparecem recuadas abaixo da linha
  "Outro" com a contagem de quem marcou (padrão já atendido pelo gerado).

## 7. Estrutura da base final

- **Convenção de colunas**: a coluna original da pergunta aberta passa a
  conter **as categorias** ("A, B, C"); o texto verbatim é preservado em
  uma coluna **`Original_<nome da pergunta>`** ao lado.
  (O gerado hoje faz o inverso: verbatim na original + `<col>_cod` — ao
  padronizar, adotar a convenção `Original_`.)
- Colunas de sistema (collector_id, ip_address, e-mail, nomes) permanecem
  na base de trabalho interna; só saem no envio a cliente.
- Nomes de coluna = texto completo da pergunta (padrão SurveyMonkey
  combinado), sem renomear.

## 8. Tabulação (Excel/Word)

- Cabeçalho: título da pesquisa + **"Período do campo: DD/MM/AAAA a
  DD/MM/AAAA - Total de respostas obtidas: N"**.
- Metodologia: "Pesquisa do tipo quantitativa com coleta de dados através de
  questionário (com perguntas abertas e fechadas) aplicado de forma
  presencial."
- Rodapé padrão: **"Todas as perguntas não abertas foram obrigatórias."**
  (não "Todas as perguntas foram obrigatórias") + notas de múltipla/Outro.
- **Cruzamento padrão**: toda tabela sai com Total + abertura pela pergunta
  de localização/segmento (ex.: bairro) — `aberturas1 = TOTAL + P1`.
- Nota por pergunta: "Pergunta com resposta única/múltipla/aberta para todos
  os entrevistados." (ou o recorte real, ex.: "para quem respondeu Não na P13").
- RM: linha Total com "%" = "-" (soma passa de 100%).
- Formato numérico brasileiro: vírgula decimal, ponto de milhar.

## 9. Apresentação (PowerPoint)

O manual **não é um slide por pergunta** — é uma narrativa analítica:

1. **Capa** com mês/ano do relatório.
2. **Metodologia** — reescrita para a pesquisa (universo, amostra, campo,
   margem). *Nunca* herdar o texto de outro projeto do template.
3. **Objetivo** + nota "*Podem ocorrer diferenças nos percentuais em função
   de arredondamento".
4. **Resumo executivo** com os achados-chave.
5. Divisor "Análise dos Dados" e **seções temáticas** (não a ordem do
   questionário): Perfil dos entrevistados → tema central → recortes por
   segmento (ex.: "Residentes Icaraí / Jardim Icaraí / Entorno") →
   mensalidades/preço → perfil socioeconômico.
6. Padrões de slide:
   - **Número grande + frase interpretativa** ("79,7% dos entrevistados tem
     filho...") em vez de título = pergunta.
   - Gráficos com leitura ao lado, top-5 quando a lista é longa;
   - **Nuvem de palavras** para abertas de nomes (escolas): PNG fundo
     transparente, sem rotação, ordenada por frequência, paleta
     `#918B78 #8BC2C4 #00afcb #004C99 #241A58`;
   - Comparações lado a lado por segmento/praça;
   - Rodapé com nº da pergunta e base ("P9. ... (Base - 227 entrevistados)").
7. Encerramento "Obrigada!".
8. Decimais com vírgula em todos os rótulos de dados.

## 10. Defeitos do gerado observados nesta comparação (backlog)

- [x] Encerramento não remove a linha da base (2.117 vs 227) —
      `aplicar_limpeza(excluir_nao_qualificados=True)`; regras de
      encerramento ganham `excluir_linha` e removem o respondente inteiro.
- [x] Sufixos operacionais não são limpos de títulos/opções —
      `limpar_rotulo_pergunta` / `limpar_rotulo_opcao` em `core.perguntas`
      (inclui "Não. Por quê?" → "Não" e numeração `P1.` sem zero à esquerda).
- [x] Escalas sem ordem fixa (1→5 em vez de 5→1; Sim/Não/Talvez instável) —
      `ordem_fixa` em `core.tabela` (escala numérica decrescente,
      Sim/Não/Talvez fixa).
- [x] Grade 1–5 sem tabela de média por item — `tabular_grid_media` +
      linha "Média" após cada distribuição no Excel.
- [x] Número de slide corrompido no PPT ("124", "1210"...) — `_set_text`
      agora remove os campos `<a:fld>` do placeholder do template.
- [x] Slide de metodologia herdado do template Carnaval — cards são
      esvaziados (ou preenchidos via `gerar_ppt(metodologia_cards=...)`).
- [x] Nota de base errada em pergunta aberta com subcampos ("Base: 1") —
      `_base_respondentes` conta quem respondeu qualquer coluna da pergunta.
- [ ] Categorias da IA mais fragmentadas que o padrão do pesquisador
      (falta passo de consolidação de sinônimos).
- [x] Cabeçalho sem "Período do campo" — `exportar_excel(periodo=...)`;
      rodapé "Todas as perguntas não abertas foram obrigatórias.".
- [x] Convenção `_cod` ≠ convenção `Original_` do padrão manual —
      `montar_base_final(convencao="original")` (padrão da tela do pipeline).
