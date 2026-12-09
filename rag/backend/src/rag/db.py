"""Połączenia z Postgresem (pgvector)."""

import psycopg
from pgvector.psycopg import register_vector

from rag.config import get_settings


def connect() -> psycopg.Connection:
    """Synchroniczne połączenie z zarejestrowanym typem `vector` (dla CLI).

    autocommit=True: transakcje otwieramy jawnie przez `conn.transaction()`.
    """
    conn = psycopg.connect(get_settings().database_url, autocommit=True)
    register_vector(conn)
    return conn
