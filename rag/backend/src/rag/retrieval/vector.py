"""Gałąź wektorowa: cosine distance na indeksie HNSW."""

import numpy as np
import psycopg

from rag.retrieval.types import Candidate, Filters


def vector_search(
    conn: psycopg.Connection,
    query_vector: np.ndarray,
    filters: Filters,
    k: int,
    ef_search: int,
) -> list[Candidate]:
    where, params = filters.where()
    with conn.transaction():
        # set_config(..., true) = SET LOCAL, ale przyjmuje parametry.
        conn.execute("SELECT set_config('hnsw.ef_search', %s, true)", (str(max(ef_search, k)),))
        # pgvector >= 0.8: przy filtrze HNSW skanuje dalej, zamiast zwrócić za mało wyników.
        # relaxed_order może lekko pomieszać kolejność, więc sortujemy ponownie na zewnątrz.
        conn.execute("SELECT set_config('hnsw.iterative_scan', 'relaxed_order', true)")
        rows = conn.execute(
            f"""
            WITH ranked AS MATERIALIZED (
                SELECT c.id, c.document_id, c.page, c.content, c.metadata,
                       c.embedding <=> %(q)s AS distance
                FROM chunks c
                WHERE {where}
                ORDER BY c.embedding <=> %(q)s
                LIMIT %(k)s
            )
            SELECT * FROM ranked ORDER BY distance
            """,
            {"q": query_vector, "k": k, **params},
        ).fetchall()
    return [
        Candidate(
            chunk_id=r[0],
            document_id=r[1],
            page=r[2],
            content=r[3],
            metadata=r[4],
            vector_rank=rank,
            vector_distance=float(r[5]),
        )
        for rank, r in enumerate(rows, start=1)
    ]
