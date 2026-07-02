"""
core.aprendizado — Banco de aprendizado coletivo.

Supabase (nuvem compartilhada) quando configurado; SQLite local como
fallback offline. Exemplos validados por humanos alimentam o few-shot
da codificação — correções (onde a IA errou) são as mais valiosas.

Setup Supabase (uma vez): criar a tabela `exemplos` com colunas
(tipo, resposta, categoria_ia, categoria_humana, correto, data) e
definir SUPABASE_URL / SUPABASE_KEY no .env.
"""

from __future__ import annotations

import os
import random
import sqlite3
from datetime import date
from pathlib import Path

# Banco local (fallback offline) — sobrescrevível para testes
DB_PATH = Path(__file__).resolve().parent.parent / "dados" / "aprendizado.db"


def _conectar_supabase():
    """Tenta conectar ao Supabase. Retorna cliente ou None se falhar."""
    url = os.getenv("SUPABASE_URL", "")
    key = os.getenv("SUPABASE_KEY", "")
    if not url or not key or "SEU-PROJETO" in url or "sua-anon-key" in key:
        return None
    try:
        from supabase import create_client
    except ImportError:
        print("[Aprendizado] Pacote supabase não instalado.")
        return None

    try:
        client = create_client(url, key)
        client.table("exemplos").select("id").limit(1).execute()  # conectividade real
        return client
    except Exception as e:
        print(f"[Aprendizado] Conexão Supabase falhou: {type(e).__name__}: {str(e)[:120]}")
        return None


class BancoAprendizado:
    """
    Interface única para salvar/buscar exemplos validados.
    Usa Supabase se disponível, senão SQLite local.
    """

    def __init__(self, db_path: str | Path | None = None, usar_supabase: bool = True):
        self._supabase = _conectar_supabase() if usar_supabase else None
        self._modo = "supabase" if self._supabase else "sqlite"

        caminho = Path(db_path) if db_path else DB_PATH
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(caminho), check_same_thread=False)
        self._criar_tabela_local()

    def _criar_tabela_local(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS exemplos (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo             TEXT    NOT NULL,
                resposta         TEXT    NOT NULL,
                categoria_ia     TEXT    NOT NULL,
                categoria_humana TEXT    NOT NULL,
                correto          INTEGER NOT NULL DEFAULT 1,
                data             TEXT    NOT NULL
            )
        """)
        self._conn.commit()

    # ── Salvar ────────────────────────────────────────────────────────────────

    def salvar(self, tipo: str, resposta: str,
               categoria_ia: str, categoria_humana: str) -> None:
        """Salva no SQLite local (sempre) e no Supabase (se conectado)."""
        correto = categoria_ia.strip().lower() == categoria_humana.strip().lower()
        hoje = str(date.today())

        self._conn.execute(
            """
            INSERT INTO exemplos
                (tipo, resposta, categoria_ia, categoria_humana, correto, data)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (tipo, resposta.strip(), categoria_ia.strip(),
             categoria_humana.strip(), int(correto), hoje),
        )
        self._conn.commit()

        if self._supabase:
            try:
                self._supabase.table("exemplos").insert({
                    "tipo": tipo,
                    "resposta": resposta.strip(),
                    "categoria_ia": categoria_ia.strip(),
                    "categoria_humana": categoria_humana.strip(),
                    "correto": correto,
                    "data": hoje,
                }).execute()
            except Exception as e:
                print(f"[Aprendizado] Erro ao salvar no Supabase: {e}")

    # ── Buscar few-shot ───────────────────────────────────────────────────────

    def buscar_exemplos(self, tipo: str, n: int = 20) -> list[dict]:
        """
        Exemplos validados para o tipo — corrigidos primeiro (mais
        instrutivos), depois aprovados; máx. 3 por categoria para variedade.

        Cada item: {resposta, categoria, categoria_ia, correto}
        """
        rows: list[tuple] = []

        if self._supabase:
            try:
                resp = (
                    self._supabase.table("exemplos")
                    .select("resposta, categoria_ia, categoria_humana, correto")
                    .eq("tipo", tipo)
                    .order("id", desc=True)
                    .limit(300)
                    .execute()
                )
                rows = [
                    (r["resposta"], r["categoria_ia"], r["categoria_humana"], r["correto"])
                    for r in resp.data
                ]
            except Exception:
                pass

        if not rows:
            cur = self._conn.execute(
                """
                SELECT resposta, categoria_ia, categoria_humana, correto
                FROM exemplos WHERE tipo = ?
                ORDER BY id DESC LIMIT 300
                """,
                (tipo,),
            )
            rows = cur.fetchall()

        if not rows:
            return []

        corrigidos = [r for r in rows if not r[3]]
        aprovados = [r for r in rows if r[3]]

        vistos: dict[str, int] = {}
        selecionados: list[dict] = []
        for resposta, cat_ia, cat_humana, correto in corrigidos + aprovados:
            if vistos.get(cat_humana, 0) < 3:
                selecionados.append({
                    "resposta": resposta,
                    "categoria": cat_humana,   # sempre a categoria correta
                    "categoria_ia": cat_ia,
                    "correto": bool(correto),
                })
                vistos[cat_humana] = vistos.get(cat_humana, 0) + 1
            if len(selecionados) >= n:
                break
        return selecionados

    # ── Selecionar para revisão humana ────────────────────────────────────────

    def selecionar_para_revisao(self, resultados: list[dict], n: int = 5) -> list[dict]:
        """
        Seleciona n exemplos representativos para revisão humana:
        1 por categoria (diversidade), priorizando respostas curtas.
        """
        if not resultados:
            return []

        por_categoria: dict[str, list] = {}
        for item in resultados:
            cat = item.get("categoria", "")
            if cat and cat not in ("SEM_RESPOSTA", "ERRO"):
                por_categoria.setdefault(cat, []).append(item)

        candidatos = [
            sorted(itens, key=lambda x: len(x.get("resposta", "")))[0]
            for itens in por_categoria.values()
        ]
        random.shuffle(candidatos)
        selecionados = candidatos[:n]

        if len(selecionados) < n:
            restantes = [
                i for i in resultados
                if i not in selecionados
                and i.get("categoria") not in ("SEM_RESPOSTA", "ERRO")
            ]
            random.shuffle(restantes)
            selecionados += restantes[: n - len(selecionados)]

        return selecionados[:n]

    # ── Estatísticas ──────────────────────────────────────────────────────────

    def stats(self) -> dict:
        if self._supabase:
            try:
                resp = self._supabase.table("exemplos").select("correto").execute()
                rows = resp.data
                total = len(rows)
                acertos = sum(1 for r in rows if r["correto"])
                taxa = round(acertos / total * 100, 1) if total else 0
                return {"total": total, "acertos": acertos,
                        "taxa_acerto": taxa, "modo": "☁️ compartilhado"}
            except Exception:
                pass

        cur = self._conn.execute("SELECT COUNT(*), SUM(correto) FROM exemplos")
        total, acertos = cur.fetchone()
        acertos = acertos or 0
        taxa = round(acertos / total * 100, 1) if total else 0
        return {"total": total, "acertos": acertos,
                "taxa_acerto": taxa, "modo": "💾 local"}

    def fechar(self):
        self._conn.close()
