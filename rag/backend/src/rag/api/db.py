"""Dostęp do tabel `threads` i `documents` (async psycopg). Checkpointy LangGraph obsługuje ChatService."""

from datetime import datetime
from uuid import UUID

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel

from rag.config import Settings


class Thread(BaseModel):
    id: UUID
    title: str | None
    archived: bool
    created_at: datetime
    updated_at: datetime


class DocumentFacet(BaseModel):
    source: str
    filename: str
    category: str | None
    title: str | None


class Facets(BaseModel):
    sources: list[DocumentFacet]
    categories: list[str]


TITLE_MAX = 60
_COLUMNS = "id, title, archived, created_at, updated_at"


def make_pool(settings: Settings) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=10,
        kwargs={"autocommit": True, "row_factory": dict_row},
        open=False,
    )


def title_from_message(message: str) -> str:
    text = " ".join(message.split())
    return text if len(text) <= TITLE_MAX else text[: TITLE_MAX - 1].rstrip() + "…"


async def ping(pool: AsyncConnectionPool) -> bool:
    async with pool.connection(timeout=3) as conn:
        await conn.execute("SELECT 1")
    return True


async def list_threads(pool: AsyncConnectionPool, archived: bool) -> list[Thread]:
    async with pool.connection() as conn:
        cur = await conn.execute(
            f"SELECT {_COLUMNS} FROM threads WHERE archived = %s ORDER BY updated_at DESC",
            (archived,),
        )
        return [Thread(**r) for r in await cur.fetchall()]


async def get_thread(pool: AsyncConnectionPool, thread_id: UUID) -> Thread | None:
    async with pool.connection() as conn:
        cur = await conn.execute(f"SELECT {_COLUMNS} FROM threads WHERE id = %s", (thread_id,))
        row = await cur.fetchone()
        return Thread(**row) if row else None


async def create_thread(pool: AsyncConnectionPool, thread_id: UUID, title: str | None) -> tuple[Thread, bool]:
    """Zwraca (wątek, czy_utworzony). Istniejące id -> istniejący wątek bez zmian."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            f"""
            INSERT INTO threads (id, title) VALUES (%s, %s)
            ON CONFLICT (id) DO NOTHING
            RETURNING {_COLUMNS}
            """,
            (thread_id, title),
        )
        row = await cur.fetchone()
        if row:
            return Thread(**row), True
        cur = await conn.execute(f"SELECT {_COLUMNS} FROM threads WHERE id = %s", (thread_id,))
        return Thread(**(await cur.fetchone())), False


async def update_thread(pool: AsyncConnectionPool, thread_id: UUID, changes: dict) -> Thread | None:
    # Kolumny z białej listy; wartości jako parametry.
    sets = [f"{col} = %({col})s" for col in ("title", "archived") if col in changes]
    if not sets:
        return await get_thread(pool, thread_id)
    async with pool.connection() as conn:
        cur = await conn.execute(
            f"""
            UPDATE threads SET {", ".join(sets)}, updated_at = now()
            WHERE id = %(id)s
            RETURNING {_COLUMNS}
            """,
            {**changes, "id": thread_id},
        )
        row = await cur.fetchone()
        return Thread(**row) if row else None


async def touch_for_chat(pool: AsyncConnectionPool, thread_id: UUID, message: str) -> Thread | None:
    """Przed /chat: updated_at = now(), tytuł z pierwszej wiadomości, jeśli go brak."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            f"""
            UPDATE threads SET updated_at = now(), title = COALESCE(title, %s)
            WHERE id = %s
            RETURNING {_COLUMNS}
            """,
            (title_from_message(message), thread_id),
        )
        row = await cur.fetchone()
        return Thread(**row) if row else None


async def delete_thread(pool: AsyncConnectionPool, thread_id: UUID) -> bool:
    async with pool.connection() as conn:
        cur = await conn.execute("DELETE FROM threads WHERE id = %s", (thread_id,))
        return cur.rowcount > 0


async def facets(pool: AsyncConnectionPool) -> Facets:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT source_path AS source, filename, category, title FROM documents ORDER BY source_path"
        )
        sources = [DocumentFacet(**r) for r in await cur.fetchall()]
    categories = sorted({s.category for s in sources if s.category})
    return Facets(sources=sources, categories=categories)
