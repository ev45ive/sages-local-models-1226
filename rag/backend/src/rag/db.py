"""Połączenia z Postgresem (pgvector)."""

from functools import lru_cache

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from rag.config import get_settings


def connect() -> psycopg.Connection:
    """Synchroniczne połączenie z zarejestrowanym typem `vector` (dla CLI).

    autocommit=True: transakcje otwieramy jawnie przez `conn.transaction()`.
    """
    conn = psycopg.connect(get_settings().database_url, autocommit=True)
    register_vector(conn)
    return conn


def _configure(conn: psycopg.Connection) -> None:
    conn.autocommit = True
    register_vector(conn)


@lru_cache
def get_pool() -> ConnectionPool:
    """Pula połączeń dla retrievalu (API, ewaluacja). Zamknij przez `get_pool().close()`."""
    return ConnectionPool(
        get_settings().database_url,
        min_size=1,
        max_size=10,
        configure=_configure,
        open=True,
    )
