"""
core.codificacao — Motor de codificação com IA (fluxo de 2 agentes OpenAI).

  Agente 1 (Categorizador): lê TODAS as respostas e cria as categorias
  Agente 2 (Classificador): associa cada resposta a uma categoria

Melhorias sobre a versão original:
  - importar este módulo NUNCA exige OPENAI_API_KEY (cliente é lazy);
  - prompts reescritos (o arquivo antigo estava corrompido por encoding);
  - banco de aprendizado e base de conhecimento injetáveis (testáveis sem rede).

Todas as chamadas passam por _chamar_gpt, que usa a Responses API da OpenAI.
Quando há uma base de conhecimento (core.conhecimento.BaseConhecimento) com
API configurada, a ferramenta file_search é anexada automaticamente — a
OpenAI busca e injeta só os trechos relevantes, sem crescer o prompt
conforme a base de conhecimento cresce.
"""

from __future__ import annotations

import json
import os
import re
from difflib import SequenceMatcher

from core.config import api_key_openai

# ── Modelos por agente ────────────────────────────────────────────────────────
MODELO_AGENTE1 = os.getenv("MODELO_AGENTE1", "gpt-4o")   # cria as categorias
MODELO_AGENTE2 = os.getenv("MODELO_AGENTE2", "gpt-4o")   # classifica respostas

# ── Modos de resposta (estrutura da resposta) ────────────────────────────────
MODOS_RESPOSTA = {
    "simples": {
        "label": "Simples",
        "descricao": "Uma resposta → uma categoria",
    },
    "multipla": {
        "label": "Múltipla",
        "descricao": "Separa por ', ' e codifica cada parte individualmente",
    },
    "semiaberta_simples": {
        "label": "Semiaberta | Simples",
        "descricao": "Categoriza em predefinidas (imputação) ou cria nova coluna",
    },
    "semiaberta_multipla": {
        "label": "Semiaberta | Múltipla",
        "descricao": "Separa por ', ' + categoriza em predefinidas ou cria nova",
    },
}

# ── Tipos de pergunta predefinidos ───────────────────────────────────────────
TIPOS_PERGUNTA = {
    "reconhecimento_marca": {
        "label": "Reconhecimento de Marca",
        "descricao": "Quais marcas o participante lembrou de ter visto",
        "instrucoes": """Você está codificando respostas de uma pergunta de reconhecimento de marca espontânea.
O participante respondeu quais marcas lembrou de ter visto em um evento.

REGRAS OBRIGATÓRIAS:
1. Extraia APENAS os nomes das marcas mencionadas
2. Se houver mais de uma marca, separe com ", " (vírgula espaço)
3. Normalize o nome: capitalize corretamente (ex: "coca cola" → "Coca-Cola")
4. Ignore palavras que não são marcas (ex: "não lembro", "nenhuma")
5. Se não houver marca identificável, use a categoria: Não soube responder
6. Cada categoria deve ser o nome da marca normalizado
7. Entenda de fato qual é a marca informada, e não reescreva o que foi respondido
8. Verifique as diferentes formas escritas e reescreva de forma correta
   (ex: "riaxuelo", "riachuello", "eiachuelo" → todas são Riachuelo)

Exemplos de classificação:
  "vi a coca cola e a pepsi"  →  Coca-Cola, Pepsi
  "brahma"                    →  Brahma
  "não lembro de nenhuma"     →  Não soube responder
  "Nike e Adidas estavam lá"  →  Nike, Adidas""",
    },

    "satisfacao": {
        "label": "Satisfação / Motivo",
        "descricao": "Por que o participante gostou do evento",
        "instrucoes": """Você está codificando respostas abertas de satisfação de evento.
O participante explicou por que gostou (ou não gostou) do evento.

REGRAS OBRIGATÓRIAS:
1. Crie UMA categoria temática que resuma a resposta
2. A categoria deve ter NO MÁXIMO 3 palavras, ser uma frase curta e direta
3. Use substantivos/adjetivos descritivos (ex: "boa organização", "atrações diversas", "atendimento ruim")
4. Agrupe respostas com o MESMO TEMA na mesma categoria
5. Seja consistente: respostas similares = mesma categoria

Exemplos de classificação:
  "adorei a organização do evento, tudo muito bem feito"  →  boa organização
  "as atrações foram incríveis"                           →  atrações diversas
  "o atendimento foi péssimo"                             →  atendimento ruim
  "gostei muito da música ao vivo"                        →  música ao vivo
  "estava muito cheio e desorganizado"                    →  superlotação desorganizada""",
    },

    "definicao_palavra": {
        "label": "Definição em Uma Palavra",
        "descricao": "Uma palavra que define a experiência",
        "instrucoes": """Você está codificando respostas de uma pergunta "defina em uma palavra".
O participante escolheu uma palavra para descrever sua experiência.

REGRAS OBRIGATÓRIAS:
1. Normalize a palavra: corrija grafia, capitalize apenas a primeira letra
2. Agrupe palavras com o MESMO significado ou raiz em uma categoria única:
   - "lindo", "linda", "lindíssimo" → Lindo
   - "ótimo", "ótima", "otimo" → Ótimo
   - "incrível", "incrivel", "incredivel" → Incrível
3. Use sempre o masculino singular como forma canônica
4. Se a resposta tiver mais de uma palavra, use apenas a mais relevante

Exemplos de classificação:
  "linda"       →  Lindo
  "INCRIVEL"    →  Incrível
  "muito bom"   →  Bom
  "maravilhoso" →  Maravilhoso
  "otimo"       →  Ótimo""",
    },

    "local_moradia": {
        "label": "Local de Moradia",
        "descricao": "Cidade, estado ou país onde mora",
        "instrucoes": """Você está codificando respostas de uma pergunta sobre local de moradia.

REGRAS OBRIGATÓRIAS:
1. Extraia APENAS o nome do estado ou país
2. Se a pessoa mencionou cidade, retorne o ESTADO correspondente
3. Use o nome completo do estado (ex: "SP" → "São Paulo")
4. Se for fora do Brasil, retorne o nome do PAÍS
5. Normalize a grafia: capitalize corretamente
6. Se não for possível identificar, use a categoria: Não sabe

Exemplos de classificação:
  "moro em São Paulo capital"  →  São Paulo
  "Rio de Janeiro, Copacabana" →  Rio de Janeiro
  "sou de BH"                  →  Minas Gerais
  "moro em SP"                 →  São Paulo
  "Argentina"                  →  Argentina
  "não sei"                    →  Não sabe""",
    },

    "livre": {
        "label": "Personalizado",
        "descricao": "Usar contexto personalizado que você escrever",
        "instrucoes": None,
    },
}

_TAMANHO_LOTE = 200

# Modelos de raciocínio não aceitam system role / temperature / max_tokens
_MODELOS_RACIOCINIO = ("o1", "o1-mini", "o1-preview", "o3", "o3-mini",
                       "o4-mini", "gpt-5", "gpt-5.")


def _formatar_few_shot(exemplos: list) -> str:
    if not exemplos:
        return ""

    corrigidos = [e for e in exemplos if not e.get("correto", True)]
    aprovados = [e for e in exemplos if e.get("correto", True)]

    linhas: list[str] = []
    if corrigidos:
        linhas.append("\nExemplos onde a IA ERROU — aprenda com estes casos:")
        for e in corrigidos:
            cat_ia = e.get("categoria_ia", "?")
            linhas.append(
                f'  "{e["resposta"]}"  [IA disse: {cat_ia}]  →  CORRETO: {e["categoria"]}'
            )
    if aprovados:
        linhas.append("\nExemplos validados pelos pesquisadores:")
        for e in aprovados:
            linhas.append(f'  "{e["resposta"]}"  →  {e["categoria"]}')

    return "\n".join(linhas) + "\n"


class CodificadorIA:
    """Motor de codificação. Sem chave OpenAI só falha ao chamar a API."""

    # Tipos que NÃO precisam de categorização — só normalização:
    # a própria resposta já é a categoria (marcas, definição em 1 palavra).
    TIPOS_NORMALIZACAO = {"reconhecimento_marca", "definicao_palavra"}

    def __init__(self, banco=None, conhecimento=None, api_key: str | None = None):
        self.codigos_base: dict = {}
        self.categorias: list[str] = []
        self._cache: dict[str, str] = {}
        self._client = None
        self._api_key = api_key
        self._banco = banco
        self._conhecimento = conhecimento

    # ── Dependências lazy ─────────────────────────────────────────────────────

    @property
    def banco(self):
        if self._banco is None:
            from core.aprendizado import BancoAprendizado
            self._banco = BancoAprendizado()
        return self._banco

    @property
    def conhecimento(self):
        if self._conhecimento is None:
            from core.conhecimento import BaseConhecimento
            self._conhecimento = BaseConhecimento(api_key=self._api_key)
        return self._conhecimento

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

    def _chamar_gpt(self, system: str, user: str, max_tokens: int = 2000,
                    modelo: str | None = None) -> str:
        """
        Chamada à OpenAI via Responses API — compatível com modelos GPT e de
        raciocínio. Anexa a base de conhecimento quando disponível, para
        todos os fluxos que passam por este método: file_search (busca por
        casos parecidos com a pergunta atual) + resumo de estilo cacheado
        (padrão geral de codificação, custo fixo e pequeno — não relê a
        base a cada chamada).
        """
        modelo = modelo or MODELO_AGENTE1
        eh_raciocinio = any(modelo.startswith(m) for m in _MODELOS_RACIOCINIO)

        ferramenta = self.conhecimento.ferramenta()
        tools = [ferramenta] if ferramenta else []
        if tools:
            system = (
                f"{system}\n\nVocê também tem acesso a uma base de conhecimento "
                "(busca de arquivos) com exemplos reais de como pesquisadores "
                "humanos já codificaram respostas abertas em pesquisas anteriores. "
                "Consulte-a para casos parecidos com a pergunta atual e mantenha "
                "consistência quando o mesmo tema se repetir entre pesquisas."
            )

        resumo_estilo = self.conhecimento.resumo_estilo()
        if resumo_estilo:
            system = (
                f"{system}\n\nPadrão de estilo de codificação da equipe (extraído "
                "das codificações validadas da base de conhecimento — aplique esta "
                "MESMA lógica ao criar categorias, mesmo para uma pergunta de "
                f"assunto diferente destes exemplos):\n{resumo_estilo}"
            )

        params: dict = {
            "model": modelo,
            "instructions": system,
            "input": user,
            "max_output_tokens": max_tokens,
            "tools": tools,
        }
        if not eh_raciocinio:
            params["temperature"] = 0.1

        resp = self._get_client().responses.create(**params)
        return (resp.output_text or "").strip()

    # ── Alimentação (few-shot) ────────────────────────────────────────────────

    def carregar_codigos(self, dados: dict):
        self.codigos_base.update(dados)

    def adicionar_categoria(self, categoria: str):
        cat = categoria.strip()
        if cat and cat not in self.categorias:
            self.categorias.append(cat)

    # ── Fluxo principal por modo ──────────────────────────────────────────────

    def codificar_lote_modo(self, respostas: list, tipo: str = "livre",
                            modo: str = "simples",
                            contexto_custom: str = "",
                            categorias_imputacao: list | None = None,
                            categorias_anteriores: list | None = None,
                            callback_progresso=None) -> dict:
        """
        Codifica um lote respeitando o modo de resposta.

        Retorna dict com chaves dependendo do modo:
          simples/multipla → {"resultado": [str, ...]}
          semiaberta_*     → {"imputado": [str, ...], "novo": [str, ...]}
        """
        categorias_imputacao = categorias_imputacao or []
        categorias_anteriores = categorias_anteriores or []

        # ── Múltipla: explode por ",", codifica cada parte, reagrupa ─────────
        if modo == "multipla":
            expandidas: list[str] = []
            mapa: list[int] = []
            for i, r in enumerate(respostas):
                partes = [
                    p.strip() for p in str(r).split(",")
                    if p.strip() and str(r).lower() not in ("nan", "none", "")
                ]
                if not partes:
                    partes = [str(r)]
                for p in partes:
                    expandidas.append(p)
                    mapa.append(i)

            if not expandidas:
                return {"resultado": ["SEM_RESPOSTA"] * len(respostas)}

            cats_expandidas = self.codificar_lote(
                expandidas, tipo=tipo,
                contexto_custom=contexto_custom,
                categorias_anteriores=categorias_anteriores,
                callback_progresso=None,
            )

            grupos: list[list[str]] = [[] for _ in respostas]
            for k, cat in enumerate(cats_expandidas):
                grupos[mapa[k]].append(cat)

            resultado = [
                ", ".join(dict.fromkeys(g)) if g else "SEM_RESPOSTA" for g in grupos
            ]

            if callback_progresso:
                for i, (r, c) in enumerate(zip(respostas, resultado)):
                    callback_progresso(i, len(respostas), str(r), c)

            return {"resultado": resultado}

        # ── Semiaberta: o modelo decide se encaixa ou cria nova ──────────────
        if "semi" in modo:
            return self._codificar_semiaberta(
                respostas, tipo=tipo, modo=modo,
                contexto_custom=contexto_custom,
                categorias_imputacao=categorias_imputacao,
                categorias_anteriores=categorias_anteriores,
                callback_progresso=callback_progresso,
            )

        # ── Simples (padrão) ─────────────────────────────────────────────────
        resultado = self.codificar_lote(
            respostas, tipo=tipo,
            contexto_custom=contexto_custom,
            categorias_anteriores=categorias_anteriores,
            callback_progresso=callback_progresso,
        )
        return {"resultado": resultado}

    # ── Semiaberta ────────────────────────────────────────────────────────────

    def _codificar_semiaberta(self, respostas: list, tipo: str, modo: str,
                              contexto_custom: str,
                              categorias_imputacao: list,
                              categorias_anteriores: list | None = None,
                              callback_progresso=None) -> dict:
        """
        Agente 1 vê as categorias pré-definidas + todas as respostas e decide,
        para cada uma, se encaixa em categoria existente ou cria nova.

        Retorna {"imputado": [...], "novo": [...]}.
        """
        respostas_str = [str(r).strip() for r in respostas]
        indices_validos = [
            i for i, r in enumerate(respostas_str)
            if r and r.lower() not in ("nan", "none", "")
        ]
        respostas_validas = [respostas_str[i] for i in indices_validos]

        col_imputado = [""] * len(respostas_str)
        col_novo = [""] * len(respostas_str)

        if not respostas_validas:
            return {"imputado": col_imputado, "novo": col_novo}

        config = TIPOS_PERGUNTA.get(tipo, TIPOS_PERGUNTA["livre"])
        instrucoes = config["instrucoes"] or contexto_custom or ""

        few_shot = _formatar_few_shot(self.banco.buscar_exemplos(tipo, n=20))

        categorias_anteriores = categorias_anteriores or []
        if categorias_anteriores:
            ant_lista = "\n".join(f"  - {c}" for c in categorias_anteriores)
            bloco_anterior = f"""
CATEGORIAS DA PESQUISA ANTERIOR — PRIORIDADE MÁXIMA
Estas categorias foram validadas em uma rodada anterior da MESMA pesquisa.
Você DEVE encaixar cada resposta em uma delas sempre que houver qualquer
compatibilidade semântica — mesmo que a correspondência não seja perfeita.
Só crie categoria nova se a resposta expressar uma dimensão completamente
ausente nesta lista (caso EXTREMAMENTE raro).

{ant_lista}
"""
        else:
            bloco_anterior = ""

        cats_lista = (
            "\n".join(f"  - {c}" for c in categorias_imputacao)
            if categorias_imputacao else "  (nenhuma categoria pré-definida)"
        )

        # Múltipla: expande por vírgula antes de classificar
        multipla = "multipla" in modo
        if multipla:
            expandidas: list[str] = []
            mapa_expand: list[int] = []
            for i, r in enumerate(respostas_validas):
                partes = [p.strip() for p in r.split(",") if p.strip()] or [r]
                for p in partes:
                    expandidas.append(p)
                    mapa_expand.append(i)
            respostas_para_classificar = expandidas
        else:
            respostas_para_classificar = respostas_validas
            mapa_expand = list(range(len(respostas_validas)))

        todas_enumeradas = "\n".join(
            f"{i+1}. {r}" for i, r in enumerate(respostas_para_classificar)
        )

        system_a1 = (
            "Você é um especialista em análise qualitativa de pesquisas brasileiras. "
            "Você entende a intenção por trás de respostas abertas e sabe quando uma "
            "resposta se encaixa semanticamente em uma categoria mesmo que as palavras "
            "sejam diferentes. Responda SEMPRE em JSON válido, sem texto fora do JSON."
        )

        user_a1 = f"""Contexto da pesquisa:
{instrucoes}
{few_shot}
{bloco_anterior}
═════════════════════════════════════════════════
CATEGORIAS PRÉ-DEFINIDAS — leia com atenção:
{cats_lista}
═════════════════════════════════════════════════

COMO DECIDIR (siga esta ordem de raciocínio para cada resposta):

PASSO 1 — Tente encaixar em uma categoria pré-definida.
  Encaixe por INTENÇÃO e SEMÂNTICA, não só por palavras iguais.
  Exemplos de encaixe correto (validados pelos pesquisadores):
  - "Por conta do meu trabalho" → "Queria complementar minha formação (adquirir novos conhecimentos)"
  - "Soft skill de comunicação" → "Queria complementar minha formação (adquirir novos conhecimentos)"
  - "Jovem aprendiz" → "Queria entrar no mercado de trabalho"
  - "Atualização de currículo" → "Queria entrar no mercado de trabalho"
  - "Banho e tosa" → "Procurava um hobby"
  - "Eu já desenho e queria melhorar" → "Procurava um hobby"

PASSO 2 — SÓ crie categoria nova se a resposta expressar uma intenção que
  GENUINAMENTE não tem equivalente em nenhuma das categorias pré-definidas.
  Exemplos que SÃO categorias novas legítimas:
  - "Segunda renda" → "Complementar renda"
  - "Obrigação escolar / trabalho acadêmico"
  - "Indicação médica / terapia ocupacional"

PASSO 3 — Use null apenas para respostas vazias, ininteligíveis ou "não sei".

Respostas para classificar ({len(respostas_para_classificar)} no total):
{todas_enumeradas}

Retorne SOMENTE este JSON:
{{"classificacoes": [
  {{"indice": 1, "categoria": "nome EXATO da categoria pré-definida", "nova": false}},
  {{"indice": 2, "categoria": "nome da categoria nova criada", "nova": true}},
  {{"indice": 3, "categoria": null, "nova": false}}
]}}

REGRAS FINAIS:
- "nova": false → use o nome EXATAMENTE como está nas categorias pré-definidas
- "nova": true  → categoria nova, 2 a 5 palavras, objetiva
- Classifique TODAS as {len(respostas_para_classificar)} respostas
- Na dúvida entre encaixar ou criar nova → ENCAIXE na mais próxima"""

        texto_a1 = self._chamar_gpt(system_a1, user_a1,
                                    max_tokens=4000, modelo=MODELO_AGENTE1)

        decisoes: dict[int, dict] = {}
        try:
            txt = re.sub(r"```[a-z]*", "", texto_a1).strip("`").strip()
            m = re.search(r'\{.*"classificacoes".*\}', txt, re.DOTALL)
            dados = json.loads(m.group() if m else txt)
            for item in dados.get("classificacoes", []):
                decisoes[item["indice"]] = {
                    "categoria": item.get("categoria"),
                    "nova": item.get("nova", False),
                }
        except Exception:
            pass

        # ── Monta resultados ─────────────────────────────────────────────────
        if multipla:
            grupos_imp: list[list[str]] = [[] for _ in respostas_validas]
            grupos_nov: list[list[str]] = [[] for _ in respostas_validas]
            for k, idx_orig in enumerate(mapa_expand):
                dec = decisoes.get(k + 1, {})
                cat = dec.get("categoria")
                if cat:
                    cat = self._capitalizar(cat)
                    (grupos_nov if dec.get("nova", False) else grupos_imp)[idx_orig].append(cat)
            for i, idx_orig in enumerate(indices_validos):
                col_imputado[idx_orig] = ", ".join(dict.fromkeys(grupos_imp[i])) if grupos_imp[i] else ""
                col_novo[idx_orig] = ", ".join(dict.fromkeys(grupos_nov[i])) if grupos_nov[i] else ""
        else:
            for i, idx_orig in enumerate(indices_validos):
                dec = decisoes.get(i + 1, {})
                cat = dec.get("categoria")
                if cat:
                    cat = self._capitalizar(cat)
                    if dec.get("nova", False):
                        col_novo[idx_orig] = cat
                    else:
                        col_imputado[idx_orig] = cat

        if callback_progresso:
            for i, idx_orig in enumerate(indices_validos):
                imp, nov = col_imputado[idx_orig], col_novo[idx_orig]
                resultado_str = f"IMP:{imp}" if imp else (f"NOVO:{nov}" if nov else "—")
                callback_progresso(i, len(indices_validos),
                                   respostas_validas[i], resultado_str)

        return {"imputado": col_imputado, "novo": col_novo}

    # ── Vinculação com lista fechada (pesquisa anterior) ─────────────────────

    def _vincular_com_lista_anterior(self, respostas: list, lista: list,
                                     instrucoes: str, few_shot: str,
                                     callback_progresso=None) -> list:
        """
        Vincula cada resposta ao item EXATO da lista anterior que melhor a
        representa. Não cria categorias novas — a lista é o universo completo.
        """
        resultados = ["SEM_RESPOSTA"] * len(respostas)

        lista_lower = {c.lower(): c for c in lista}
        cats_formatada = "\n".join(f"  {i+1}. {c}" for i, c in enumerate(lista))

        system = (
            "Você é um especialista em vincular respostas abertas a categorias "
            "pré-definidas. Sua tarefa é encontrar, para cada resposta, qual "
            "categoria da lista melhor a representa — por significado, abreviação, "
            "sinônimo ou variação ortográfica. NUNCA invente categorias fora da "
            "lista. Responda SEMPRE em JSON válido, sem texto fora do JSON."
        )

        classificacoes: list[dict] = []
        for inicio in range(0, len(respostas), _TAMANHO_LOTE):
            fim = min(inicio + _TAMANHO_LOTE, len(respostas))
            lote = respostas[inicio:fim]
            lote_enum = "\n".join(f"  {inicio+i+1}. {r}" for i, r in enumerate(lote))

            user = f"""Contexto da pesquisa:
{instrucoes}
{few_shot}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LISTA FECHADA — ESTES SÃO OS ÚNICOS VALORES DE SAÍDA PERMITIDOS:
{cats_formatada}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REGRAS DE VINCULAÇÃO:
1. Para cada resposta, encontre qual item da lista acima melhor a representa.
2. Considere: abreviações ("Facha" → "Faculdades Integradas Hélio Alves"),
   siglas ("CIEE" → "CIEE"), nomes parciais ("Celso Lisboa" → "Centro Universitário Celso Lisboa"),
   sinônimos e variações ortográficas.
3. Copie o nome do item da lista EXATAMENTE como está escrito — sem alterar uma letra.
4. Se a resposta for vazia, ilegível ou "não sei" → use "SEM_RESPOSTA".
5. Se genuinamente não tiver nenhum equivalente na lista → use "SEM_RESPOSTA".
6. NUNCA escreva um valor que não esteja na lista acima (exceto "SEM_RESPOSTA").

Respostas para vincular:
{lote_enum}

Retorne SOMENTE este JSON:
{{"classificacoes": [{{"indice": {inicio+1}, "categoria": "nome exato da lista"}}, ...]}}
Classifique TODAS as {len(lote)} respostas."""

            texto = self._chamar_gpt(system, user, max_tokens=4000,
                                     modelo=MODELO_AGENTE2)
            classificacoes += self._parsear_classificacoes(texto)

        for item in classificacoes:
            idx = item.get("indice", 0) - 1
            if 0 <= idx < len(respostas):
                cat_raw = (item.get("categoria") or "SEM_RESPOSTA").strip()
                cat = lista_lower.get(cat_raw.lower(), cat_raw)
                resultados[idx] = cat
                if callback_progresso:
                    callback_progresso(idx, len(respostas), respostas[idx], cat)

        return resultados

    # ── Normalização (marcas / 1 palavra) ─────────────────────────────────────

    def _normalizar_lote(self, respostas: list, tipo: str,
                         instrucoes: str, few_shot: str,
                         callback_progresso=None) -> list:
        """
        Normalização em 2 passos:
          1. Agente monta um dicionário de-para {variação: nome_oficial}
             a partir dos valores únicos;
          2. O dicionário é aplicado mecanicamente em cada resposta.
        """
        resultados_norm = ["SEM_RESPOSTA"] * len(respostas)

        unicos = sorted(set(
            r.strip() for r in respostas
            if r.strip() and r.strip().lower() not in
            ("nan", "none", "", "nenhuma", "não lembra",
             "nao lembra", "não sei", "nao sei")
        ))
        if not unicos:
            return resultados_norm

        lista_unicos = "\n".join(f"- {v}" for v in unicos)

        system_dict = (
            "Você é um especialista em padronização de nomes de instituições, "
            "marcas e entidades brasileiras. Seu trabalho é criar um dicionário "
            "de-para que converte variações informais/erradas para o nome oficial "
            "correto. Responda SEMPRE em JSON válido, sem texto fora do JSON."
        )

        user_dict = f"""Contexto da pesquisa:
{instrucoes}
{few_shot}
Abaixo estão todos os valores únicos encontrados nas respostas da pesquisa.
Muitos são a mesma entidade escrita de formas diferentes.

Valores únicos encontrados:
{lista_unicos}

Sua tarefa: para CADA valor, identifique a entidade real e defina o nome oficial padronizado.

REGRAS DE PADRONIZAÇÃO:
1. Siglas ficam em MAIÚSCULO: senai→SENAI, sesc→SESC, sesi→SESI, fgv→FGV,
   puc→PUC, ufrj→UFRJ, uerj→UERJ, ibmec→Ibmec, faetec→FAETEC, cefet→CEFET
2. Nomes próprios: primeira letra maiúscula — "estacio"→"Estácio"
3. Agrupe variações da mesma entidade: "Ibemc", "Ibemec", "Ibmec" → todos "Ibmec"
4. Agrupe com e sem complemento: "Faculdade Unirio", "Unirio", "UNIRIO" → todos "UNIRIO"
5. Corrija acentos: "Estacio"→"Estácio", "Catolica"→"Católica", "Galpao"→"Galpão"
6. NÃO invente nomes — se não reconhecer, mantenha capitalizado corretamente
7. Respostas como "Nenhuma", "Não lembra", "Não sei" → use "SEM_MARCA"

Retorne SOMENTE este JSON:
{{"dicionario": {{"valor_original": "nome_oficial", "outro_valor": "nome_oficial", ...}}}}

IMPORTANTE: inclua TODOS os {len(unicos)} valores únicos no dicionário."""

        texto_dict = self._chamar_gpt(system_dict, user_dict,
                                      max_tokens=3000, modelo=MODELO_AGENTE2)

        dicionario: dict = {}
        try:
            texto_limpo = re.sub(r"```[a-z]*", "", texto_dict).strip("`").strip()
            match = re.search(r'\{.*"dicionario".*\}', texto_limpo, re.DOTALL)
            dados = json.loads(match.group() if match else texto_limpo)
            dicionario = dados.get("dicionario", {})
        except Exception:
            pass

        for i, resp in enumerate(respostas):
            r = resp.strip()
            if not r or r.lower() in ("nan", "none", ""):
                resultados_norm[i] = "SEM_RESPOSTA"
            else:
                norm = (
                    dicionario.get(r)
                    or dicionario.get(r.lower())
                    or next((v for k, v in dicionario.items()
                             if k.lower() == r.lower()), None)
                )
                resultados_norm[i] = norm if norm else r.strip().title()

            if callback_progresso:
                callback_progresso(i, len(respostas), r, resultados_norm[i])

        return resultados_norm

    # ── Fluxo de 2 agentes ────────────────────────────────────────────────────

    def codificar_lote(self, respostas: list, tipo: str = "livre",
                       contexto_custom: str = "",
                       categorias_anteriores: list | None = None,
                       callback_progresso=None) -> list:
        """
        1. Agente Categorizador — lê todas as respostas e define as categorias
        2. Agente Classificador — associa cada resposta a uma categoria

        Retorna lista de categorias na mesma ordem das respostas de entrada.
        """
        respostas_str = [str(r).strip() for r in respostas]
        indices_validos = [
            i for i, r in enumerate(respostas_str)
            if r and r.lower() not in ("nan", "none", "")
        ]
        respostas_validas = [respostas_str[i] for i in indices_validos]
        resultados = ["SEM_RESPOSTA"] * len(respostas_str)

        if not respostas_validas:
            return resultados

        config = TIPOS_PERGUNTA.get(tipo, TIPOS_PERGUNTA["livre"])
        instrucoes = config["instrucoes"] or contexto_custom or \
            "Categorize as respostas em categorias padronizadas e concisas."

        few_shot = _formatar_few_shot(self.banco.buscar_exemplos(tipo, n=20))

        # Tipos de normalização (sem lista anterior): agente único
        if tipo in self.TIPOS_NORMALIZACAO and not categorias_anteriores:
            norm = self._normalizar_lote(respostas_validas, tipo, instrucoes,
                                         few_shot, callback_progresso)
            for i, idx_orig in enumerate(indices_validos):
                resultados[idx_orig] = norm[i]
            return resultados

        # Com pesquisa anterior: vinculador dedicado com lista fechada.
        # Não chama o Agente 1 — a única garantia de não criar categorias
        # novas é não pedir para criá-las.
        if categorias_anteriores:
            vinculados = self._vincular_com_lista_anterior(
                respostas_validas, categorias_anteriores,
                instrucoes, few_shot, callback_progresso,
            )
            for i, idx_orig in enumerate(indices_validos):
                resultados[idx_orig] = vinculados[i]
            return resultados

        # ── Agente 1: Categorizador ──────────────────────────────────────────
        cats_hint = ""
        if self.categorias:
            cats_hint = ("\nCategorias já usadas (reutilize se adequado): "
                         f"{', '.join(self.categorias)}\n")

        todas_enumeradas = "\n".join(
            f"{i+1}. {r}" for i, r in enumerate(respostas_validas)
        )

        system_cat = (
            "Você é um especialista em análise qualitativa de pesquisas. "
            "Seu trabalho é ler respostas abertas e definir um conjunto enxuto "
            "de categorias temáticas. "
            "Responda SEMPRE em JSON válido, sem texto fora do JSON."
        )
        user_cat = f"""Contexto da pesquisa:
{instrucoes}
{cats_hint}{few_shot}
Todas as respostas coletadas ({len(respostas_validas)} no total):
{todas_enumeradas}

Analise TODAS as respostas acima e defina as categorias necessárias para cobri-las.
Retorne SOMENTE este JSON (sem markdown, sem explicação):
{{"categorias": ["categoria1", "categoria2", ...]}}

Regras:
- Crie QUANTAS categorias forem necessárias para cobrir todas as respostas
- Prefira entre 10 e 30 categorias — use mais se a base for diversa
- Cada categoria: 1 a 4 palavras, clara e objetiva
- Cubra TODOS os temas — nenhuma resposta deve ficar sem encaixe
- NÃO crie a categoria "SEM_RESPOSTA" — ela só existe para respostas literalmente em branco"""

        texto_cats = self._chamar_gpt(system_cat, user_cat, max_tokens=1500,
                                      modelo=MODELO_AGENTE1)
        categorias_criadas = self._parsear_categorias(texto_cats)
        if not categorias_criadas:
            categorias_criadas = self.categorias[:] or \
                ["positivo", "negativo", "neutro", "SEM_RESPOSTA"]

        categorias_criadas = [self._capitalizar(c) for c in categorias_criadas]

        # ── Agente 2: Classificador em lotes ─────────────────────────────────
        system_clf = (
            "Você é um classificador de texto preciso e consistente para análise "
            "qualitativa de pesquisas. Classifique cada resposta em exatamente uma "
            "das categorias fornecidas, seguindo rigorosamente as regras e exemplos "
            "do contexto. Responda SEMPRE em JSON válido, sem texto fora do JSON."
        )
        cats_lista = "\n".join(f"- {c}" for c in categorias_criadas)

        classificacoes: list[dict] = []
        for inicio in range(0, len(respostas_validas), _TAMANHO_LOTE):
            fim = min(inicio + _TAMANHO_LOTE, len(respostas_validas))
            lote = respostas_validas[inicio:fim]
            lote_enumerado = "\n".join(
                f"{inicio+i+1}. {r}" for i, r in enumerate(lote)
            )

            user_clf = f"""Regras e contexto da codificação:
{instrucoes}
{few_shot}
Categorias disponíveis (copie o nome EXATAMENTE como está escrito abaixo):
{cats_lista}

Respostas para classificar:
{lote_enumerado}

Classifique CADA resposta em exatamente UMA categoria da lista acima.
Retorne SOMENTE este JSON (sem markdown, sem explicação):
{{"classificacoes": [{{"indice": 1, "categoria": "..."}}, {{"indice": 2, "categoria": "..."}}, ...]}}

Regras adicionais:
- Os índices devem começar em {inicio+1}
- Classifique TODAS as {len(lote)} respostas deste lote
- O valor de "categoria" deve ser COPIADO LITERALMENTE da lista — nenhuma alteração permitida
- É PROIBIDO usar "SEM_RESPOSTA" se a resposta tiver qualquer conteúdo reconhecível
- Se não se encaixar perfeitamente, escolha a categoria MAIS PRÓXIMA da lista
- "SEM_RESPOSTA" só para resposta completamente vazia, ilegível ou "não sei\""""

            texto_clf = self._chamar_gpt(system_clf, user_clf, max_tokens=4000,
                                         modelo=MODELO_AGENTE2)
            classificacoes += self._parsear_classificacoes(texto_clf)

        # ── Montar resultados na ordem original ──────────────────────────────
        for item in classificacoes:
            idx_local = item.get("indice", 0) - 1
            if 0 <= idx_local < len(indices_validos):
                idx_original = indices_validos[idx_local]
                cat = self._capitalizar(item.get("categoria", "Nao_classificado"))
                resultados[idx_original] = cat

                chave = f"{tipo}::{respostas_validas[idx_local].lower()}"
                self._cache[chave] = cat

                if callback_progresso:
                    callback_progresso(idx_local, len(respostas_validas),
                                       respostas_validas[idx_local], cat)

        for cat in categorias_criadas:
            if cat and cat not in self.categorias and cat != "SEM_RESPOSTA":
                self.categorias.append(cat)

        return resultados

    # ── Codificação individual (fallback) ─────────────────────────────────────

    def codificar(self, resposta: str, tipo: str = "livre",
                  contexto_custom: str = "") -> str:
        """Codifica uma resposta individual (prefira codificar_lote)."""
        resposta = str(resposta).strip()
        if not resposta or resposta.lower() in ("nan", "none", ""):
            return "SEM_RESPOSTA"

        chave = f"{tipo}::{resposta.lower()}"
        if chave in self._cache:
            return self._cache[chave]

        if tipo in ("livre", "satisfacao"):
            match = self.codigos_base.get(resposta.lower())
            if match:
                self._cache[chave] = match
                return match
            match_fuzzy = self._buscar_fuzzy(resposta)
            if match_fuzzy:
                self._cache[chave] = match_fuzzy
                return match_fuzzy

        resultado = self._classificar_individual(resposta, tipo, contexto_custom)
        self._cache[chave] = resultado
        return resultado

    def _classificar_individual(self, resposta: str, tipo: str,
                                contexto_custom: str) -> str:
        config = TIPOS_PERGUNTA.get(tipo, TIPOS_PERGUNTA["livre"])
        instrucoes = config["instrucoes"] or contexto_custom or \
            "Categorize a resposta em uma categoria padronizada e concisa."

        cats_str = ""
        if self.categorias:
            unique = list(dict.fromkeys(self.categorias))[:20]
            cats_str = f"\nCategorias já usadas (prefira reutilizar): {', '.join(unique)}\n"

        system = ("Você é especialista em análise qualitativa. Responda APENAS "
                  "com o nome da categoria, sem explicações.")
        user = f"""{instrucoes}
{cats_str}
Resposta: "{resposta}"
Categoria:"""

        return self._limpar(self._chamar_gpt(system, user, max_tokens=60))

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _buscar_fuzzy(self, resposta: str):
        resp_lower = resposta.lower()
        melhor: tuple[float, str | None] = (0.0, None)
        for hist, categoria in self.codigos_base.items():
            r = SequenceMatcher(None, resp_lower, hist.lower()).ratio()
            if r > melhor[0]:
                melhor = (r, categoria)
        return melhor[1] if melhor[0] > 0.85 else None

    @staticmethod
    def _parsear_categorias(texto: str) -> list:
        try:
            texto_limpo = re.sub(r"```[a-z]*", "", texto).strip("`").strip()
            dados = json.loads(texto_limpo)
            return [str(c).strip() for c in dados.get("categorias", []) if c]
        except Exception:
            return []

    @staticmethod
    def _parsear_classificacoes(texto: str) -> list:
        try:
            texto_limpo = re.sub(r"```[a-z]*", "", texto).strip("`").strip()
            match = re.search(r'\{.*"classificacoes".*\}', texto_limpo, re.DOTALL)
            dados = json.loads(match.group() if match else texto_limpo)
            return dados.get("classificacoes", [])
        except Exception:
            return []

    def _limpar(self, texto: str) -> str:
        cat = texto.strip().strip("\"'").strip(".").split("\n")[0]
        for prefixo in ["categoria:", "resposta:", "categoria é", "a categoria é"]:
            if cat.lower().startswith(prefixo.lower()):
                cat = cat[len(prefixo):].strip()
        cat = cat.strip()
        if not cat:
            return "Nao_classificado"
        return cat[0].upper() + cat[1:]

    @staticmethod
    def _capitalizar(cat: str) -> str:
        """Garante que a primeira letra da categoria seja maiúscula."""
        cat = cat.strip()
        if not cat:
            return cat
        return cat[0].upper() + cat[1:]

    # ── Cache ─────────────────────────────────────────────────────────────────

    def exportar_cache(self, caminho: str):
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(self._cache, f, ensure_ascii=False, indent=2)

    def importar_cache(self, caminho: str):
        with open(caminho, encoding="utf-8") as f:
            self._cache.update(json.load(f))
        self.codigos_base.update(self._cache)
