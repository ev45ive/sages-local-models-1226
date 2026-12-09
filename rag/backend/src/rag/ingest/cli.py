"""rag-ingest: przyrostowe indeksowanie folderu PDF.

uv run rag-ingest                    # katalog z PDF_DIR (.env)
uv run rag-ingest ../../data/pdfs    # jawny katalog
uv run rag-ingest --dry-run          # tylko pokaż plan zmian
uv run rag-ingest --force            # zaindeksuj ponownie wszystko
"""

import argparse
import sys
import time
from pathlib import Path

from langchain_ollama import OllamaEmbeddings

from rag.config import get_settings
from rag.db import connect
from rag.ingest.indexer import (
    IngestPlan,
    check_embeddings,
    delete_document,
    index_file,
    load_stored,
    make_plan,
    scan,
)

# Blokada na poziomie bazy: dwa równoległe ingesty mogłyby podwoić dokument.
_LOCK_KEY = "rag-ingest"


def _print_plan(plan: IngestPlan) -> None:
    print(
        f"Plan: nowe {len(plan.new)}, zmienione {len(plan.changed)}, "
        f"usunięte {len(plan.deleted)}, bez zmian {len(plan.unchanged)}"
    )
    for f in plan.new:
        print(f"  + {f.source_path}")
    for f, _ in plan.changed:
        print(f"  ~ {f.source_path}")
    for d in plan.deleted:
        print(f"  - {d.source_path}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    settings = get_settings()
    parser = argparse.ArgumentParser(prog="rag-ingest", description="Indeksowanie PDF-ów do pgvector.")
    parser.add_argument("pdf_dir", nargs="?", type=Path, default=settings.pdf_dir, help="katalog z PDF-ami")
    parser.add_argument("--dry-run", action="store_true", help="pokaż plan zmian bez zapisu")
    parser.add_argument("--force", action="store_true", help="zaindeksuj ponownie także niezmienione pliki")
    args = parser.parse_args(argv)

    root: Path = args.pdf_dir.resolve()
    if not root.is_dir():
        print(f"Błąd: katalog {root} nie istnieje.", file=sys.stderr)
        return 2

    started = time.perf_counter()
    with connect() as conn:
        (locked,) = conn.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (_LOCK_KEY,)).fetchone()
        if not locked:
            print("Błąd: inny rag-ingest już działa.", file=sys.stderr)
            return 3

        print(f"Katalog: {root}")
        plan = make_plan(scan(root), load_stored(conn), force=args.force)
        _print_plan(plan)
        if args.dry_run or not plan.has_work:
            return 0

        embeddings = OllamaEmbeddings(model=settings.embed_model, base_url=settings.ollama_base_url)
        try:
            check_embeddings(embeddings, settings.embed_dim)
        except Exception as exc:  # noqa: BLE001 - komunikat dla użytkownika zamiast stack trace
            print(
                f"Błąd: model embeddingów '{settings.embed_model}' pod {settings.ollama_base_url} "
                f"niedostępny lub niezgodny: {exc}",
                file=sys.stderr,
            )
            return 4

        errors: list[str] = []
        total_chunks = 0

        for doc in plan.deleted:
            delete_document(conn, doc)
            print(f"  usunięto  {doc.source_path}")

        work = [(f, None) for f in plan.new] + plan.changed
        for i, (pdf, old) in enumerate(work, start=1):
            prefix = f"  [{i}/{len(work)}] {pdf.source_path}"
            try:
                result = index_file(conn, embeddings, settings, pdf, replace=old)
            except Exception as exc:  # noqa: BLE001 - błąd jednego pliku nie przerywa całości (FR-6)
                errors.append(f"{pdf.source_path}: {exc}")
                print(f"{prefix}: BŁĄD {exc}")
                continue
            total_chunks += result.chunks
            note = ""
            if result.chunks == 0:
                note = "  (UWAGA: brak warstwy tekstowej, pominięto)"
            elif result.empty_pages:
                note = f"  (puste strony: {len(result.empty_pages)})"
            print(f"{prefix}: {result.pages} str., {result.chunks} fragm., {result.seconds:.1f} s{note}")

    elapsed = time.perf_counter() - started
    indexed = len(work) - len(errors)
    print(
        f"Gotowe w {elapsed:.1f} s: zaindeksowano {indexed}, fragmentów {total_chunks}, "
        f"usunięto {len(plan.deleted)}, błędów {len(errors)}"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
