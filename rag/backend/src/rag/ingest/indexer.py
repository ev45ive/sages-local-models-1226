"""Przyrostowe indeksowanie folderu PDF (docs/rag-architecture.md, sekcja 4).

Plan zmian liczony jest z SHA-256 pliku względem tabeli `documents`:
nowy -> indeksuj, inny hash -> podmień, brak pliku -> usuń, bez zmian -> pomiń.
Embeddingi liczone są PRZED transakcją; podmiana dokumentu to jedna transakcja,
więc błąd w trakcie zostawia w bazie poprzednią wersję.
"""

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import numpy as np
import psycopg
from langchain_core.embeddings import Embeddings
from psycopg.types.json import Jsonb

from rag.config import Settings
from rag.ingest.chunking import split_pages
from rag.ingest.loader import load_pdf


@dataclass(frozen=True)
class PdfFile:
    path: Path
    source_path: str  # względna, z "/" niezależnie od systemu
    filename: str
    category: str | None
    sha256: str


@dataclass(frozen=True)
class StoredDocument:
    id: UUID
    source_path: str
    sha256: str


@dataclass
class IngestPlan:
    new: list[PdfFile] = field(default_factory=list)
    changed: list[tuple[PdfFile, StoredDocument]] = field(default_factory=list)
    deleted: list[StoredDocument] = field(default_factory=list)
    unchanged: list[PdfFile] = field(default_factory=list)

    @property
    def has_work(self) -> bool:
        return bool(self.new or self.changed or self.deleted)


@dataclass
class IndexResult:
    chunks: int
    pages: int
    empty_pages: list[int]
    seconds: float


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def scan(root: Path) -> list[PdfFile]:
    files = []
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"):
        rel = path.relative_to(root)
        files.append(
            PdfFile(
                path=path,
                source_path=rel.as_posix(),
                filename=path.name,
                category=rel.parts[0] if len(rel.parts) > 1 else None,
                sha256=sha256_file(path),
            )
        )
    return files


def load_stored(conn: psycopg.Connection) -> dict[str, StoredDocument]:
    rows = conn.execute("SELECT id, source_path, sha256 FROM documents").fetchall()
    return {r[1]: StoredDocument(id=r[0], source_path=r[1], sha256=r[2]) for r in rows}


def make_plan(files: list[PdfFile], stored: dict[str, StoredDocument], force: bool = False) -> IngestPlan:
    plan = IngestPlan()
    on_disk = {f.source_path for f in files}
    for f in files:
        old = stored.get(f.source_path)
        if old is None:
            plan.new.append(f)
        elif force or old.sha256 != f.sha256:
            plan.changed.append((f, old))
        else:
            plan.unchanged.append(f)
    plan.deleted = [d for path, d in stored.items() if path not in on_disk]
    return plan


def embed_texts(embeddings: Embeddings, texts: list[str], batch_size: int, dim: int) -> list[np.ndarray]:
    vectors: list[np.ndarray] = []
    for start in range(0, len(texts), batch_size):
        for v in embeddings.embed_documents(texts[start : start + batch_size]):
            if len(v) != dim:
                raise ValueError(
                    f"Model embeddingów zwrócił wektor {len(v)}-wym., schemat oczekuje {dim} (EMBED_DIM)."
                )
            vectors.append(np.asarray(v, dtype=np.float32))
    return vectors


def check_embeddings(embeddings: Embeddings, dim: int) -> None:
    """Szybki test przed startem: czy Ollama odpowiada i czy wymiar zgadza się ze schematem."""
    embed_texts(embeddings, ["test"], batch_size=1, dim=dim)


def index_file(
    conn: psycopg.Connection,
    embeddings: Embeddings,
    settings: Settings,
    pdf: PdfFile,
    replace: StoredDocument | None = None,
) -> IndexResult:
    started = time.perf_counter()
    loaded = load_pdf(pdf.path)
    chunks = split_pages(loaded.pages, settings.chunk_size, settings.chunk_overlap)
    vectors = embed_texts(
        embeddings, [c.page_content for c in chunks], settings.embed_batch_size, settings.embed_dim
    )

    doc_meta: dict = {}
    if loaded.empty_pages:
        doc_meta["empty_pages"] = loaded.empty_pages
    if not chunks:
        doc_meta["warnings"] = ["no_text"]  # np. skan bez OCR; zapisujemy, żeby kolejny ingest go pominął

    chunk_meta = {
        "source": pdf.source_path,
        "filename": pdf.filename,
        "category": pdf.category,
        "title": loaded.title,
    }

    with conn.transaction():
        if replace is not None:
            conn.execute("DELETE FROM documents WHERE id = %s", (replace.id,))
        (doc_id,) = conn.execute(
            """
            INSERT INTO documents (source_path, filename, category, title, sha256, page_count, metadata)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                pdf.source_path,
                pdf.filename,
                pdf.category,
                loaded.title,
                pdf.sha256,
                loaded.page_count,
                Jsonb(doc_meta),
            ),
        ).fetchone()
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO chunks (document_id, chunk_index, page, content, embedding, metadata)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        doc_id,
                        c.metadata["chunk_index"],
                        c.metadata["page"],
                        c.page_content,
                        vec,
                        Jsonb(chunk_meta),
                    )
                    for c, vec in zip(chunks, vectors, strict=True)
                ],
            )

    return IndexResult(
        chunks=len(chunks),
        pages=loaded.page_count,
        empty_pages=loaded.empty_pages,
        seconds=time.perf_counter() - started,
    )


def delete_document(conn: psycopg.Connection, doc: StoredDocument) -> None:
    with conn.transaction():
        conn.execute("DELETE FROM documents WHERE id = %s", (doc.id,))
