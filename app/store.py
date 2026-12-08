"""Accès à PostgreSQL : embeddings, ingestion et recherche hybride."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from . import config
from .rag import MODES, order_by_scores, with_title


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(config.EMBEDDING_MODEL)


def embed(texts: list[str], kind: str = "passage") -> np.ndarray:
    """Encode des textes. Les modèles E5 attendent un préfixe « query: » ou « passage: »."""
    prefix = config.QUERY_PREFIX if kind == "query" else config.PASSAGE_PREFIX
    return _model().encode([prefix + t for t in texts], normalize_embeddings=True, convert_to_numpy=True)


def connect(admin: bool = False) -> psycopg.Connection:
    """admin=True : rôle propriétaire (schéma, ingestion). Par défaut : rôle applicatif, soumis à la RLS."""
    url = config.DATABASE_URL if admin else config.APP_DATABASE_URL
    conn = psycopg.connect(url, autocommit=True)
    register_vector(conn)
    return conn

# Fusion RRF (Reciprocal Rank Fusion) des deux classements, entièrement en SQL.
HYBRID_SQL = """
WITH vec AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> %(emb)s) AS r
    FROM chunks
    WHERE tenant_id = %(tenant)s
    ORDER BY embedding <=> %(emb)s
    LIMIT %(pool)s
),
txt AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY ts_rank_cd(tsv, q) DESC) AS r
    -- Requête en OU sur les mots normalisés de la question (une requête en ET ratait trop de passages).
    FROM chunks, to_tsquery('french', NULLIF(array_to_string(ARRAY(
        SELECT quote_literal(w) FROM unnest(tsvector_to_array(to_tsvector('french', %(q)s))) AS w
    ), ' | '), '')) AS q
    WHERE tenant_id = %(tenant)s AND tsv @@ q
    ORDER BY ts_rank_cd(tsv, q) DESC
    LIMIT %(pool)s
),
fused AS (
    SELECT id, SUM(score) AS score FROM (
        SELECT id, %(wv)s::float / (%(rrf_k)s + r) AS score FROM vec
        UNION ALL
        SELECT id, %(wt)s::float / (%(rrf_k)s + r) AS score FROM txt
    ) s
    GROUP BY id
)
SELECT c.id, c.content, d.title, d.source, f.score
FROM fused f
JOIN chunks c    ON c.id = f.id
JOIN documents d ON d.id = c.document_id
WHERE f.score > 0
ORDER BY f.score DESC, c.id  -- départage stable des égalités de score RRF
LIMIT %(top_k)s
"""


@lru_cache(maxsize=1)
def _reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(config.RERANK_MODEL)


def rerank(question: str, hits: list[dict], top_k: int) -> list[dict]:
    """Le cross-encoder lit chaque paire (question, passage) en entier et note sa pertinence."""
    if not hits:
        return hits
    scores = _reranker().predict([(question, with_title(h["title"], h["content"])) for h in hits])
    return order_by_scores(hits, scores, top_k)


def search(conn, question: str, tenant: str = "demo", mode: str = "hybrid", top_k: int = 5,
           use_reranker: bool = False) -> list[dict]:
    wv, wt = MODES[mode]
    n = config.RERANK_POOL if use_reranker else top_k  # le reranker a besoin de plus de candidats
    params = {
        "emb": embed([question], kind="query")[0],
        "q": question,
        "tenant": tenant,
        "wv": wv,
        "wt": wt,
        "rrf_k": config.RRF_K,
        "pool": max(n * 4, 20),
        "top_k": n,
    }
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """SELECT set_config('app.tenant_id', %s, true),
                      set_config('hnsw.ef_search', %s, true),
                      set_config('hnsw.iterative_scan', 'strict_order', true)""",
            (tenant, str(config.HNSW_EF_SEARCH)),
        )
        cur.execute(HYBRID_SQL, params)
        cols = [c.name for c in cur.description]
        hits = [dict(zip(cols, row)) for row in cur.fetchall()]
    return rerank(question, hits, top_k) if use_reranker else hits
