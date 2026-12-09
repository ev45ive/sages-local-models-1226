# RAG: lokalny asystent nad PDF-ami

Dokumentacja: [specyfikacja](../docs/rag-spec.md) · [architektura](../docs/rag-architecture.md) · [plan](../docs/rag-plan.md)

## Etap 1: infra + ingest

```bash
# 1. Infra: Ollama + Postgres/pgvector (schemat z rag/db/init.sql przy pierwszym starcie)
docker compose up -d ollama pgvector
docker exec ollama ollama pull bge-m3        # embeddingi
docker exec ollama ollama pull qwen2.5:1.5b  # czat (etapy 3+)

# 2. Backend
cd rag/backend
cp .env.example .env    # opcjonalnie, domyślne wartości działają lokalnie
uv sync

# 3. PDF-y: data/pdfs/<kategoria>/*.pdf (podfolder = kategoria, pliki w katalogu głównym bez kategorii)
uv run rag-ingest --dry-run   # plan zmian
uv run rag-ingest             # indeksowanie przyrostowe (SHA-256)
uv run rag-ingest --force     # ponownie wszystko
```

Kody wyjścia `rag-ingest`: `0` ok, `1` błąd części plików, `2` brak katalogu, `3` inny ingest działa, `4` Ollama / model embeddingów niedostępny.

Podgląd bazy:

```bash
docker exec -it rag-pgvector psql -U rag -d rag \
  -c "select source_path, category, page_count, (select count(*) from chunks c where c.document_id = d.id) from documents d"
```

Zmiana schematu (`init.sql` działa tylko na pustym wolumenie): `docker compose rm -sf pgvector && docker volume rm sages-local-models-1226_pgvector-data`, potem `docker compose up -d pgvector` i `rag-ingest`.

## Etap 2: retrieval + ewaluacja

```bash
cd rag/backend
uv run rag-eval                        # 4 warianty: vector, trigram, hybrid, rerank
uv run rag-eval --modes vector hybrid  # bez rerankera (szybko)
uv run rag-eval --misses               # pytania bez trafienia w top-FINAL_K
```

Pytania: [eval/questions.jsonl](eval/questions.jsonl) (do slajdów z `data/pdfs/szkolenie/slajdy.pdf` i testowego `data/pdfs/cennik.pdf`).
Wyniki: `eval/results/<data>.json` (poza gitem). Pierwsze użycie rerankera pobiera model z Hugging Face (~2,3 GB).

Użycie w kodzie:

```python
from rag.retrieval.retriever import HybridRetriever, RagRetriever
from rag.retrieval.types import Filters

r = HybridRetriever()
r.search("Ile kosztuje bilet?", Filters(categories=("szkolenie",)), mode="hybrid").candidates
RagRetriever(hybrid=r, mode="hybrid").invoke("Ile kosztuje bilet?")   # list[Document]
```
