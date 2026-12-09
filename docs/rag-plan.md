# Plan: pipeline RAG (pgvector + Ollama + FastAPI + LangChain/LangGraph + assistant-ui)

Powiązane: [rag-spec.md](rag-spec.md) (wymagania) · [rag-architecture.md](rag-architecture.md) (architektura)

## Decyzje

| Obszar | Wybór |
|---|---|
| Uruchomienie | Infra w docker compose (ollama + pgvector); API i frontend lokalnie (`uv`, `npm`) |
| LLM | `qwen2.5:1.5b` (ten sam co w compose), nazwa w `.env` |
| Embeddingi | `bge-m3` bezpośrednio z Ollamy (1024 wym., domyślne parametry, bez własnych Modelfiles) |
| PDF | Tekstowe, `pymupdf` bezpośrednio (strona = `Document` z metadanymi); `langchain-community` jest wygaszany |
| Ingest | CLI na folder, przyrostowo po SHA-256 |
| Wyszukiwanie | Hybrydowe: pgvector cosine + `pg_trgm` → RRF → reranker → top-k |
| Filtry | Z UI (twarde) + self-query LLM (miękkie, walidowane) |
| Reranker | `BAAI/bge-reranker-v2-m3` przez sentence-transformers CrossEncoder, w procesie FastAPI |
| Orkiestracja | LangGraph + `PostgresSaver` (trwałe wątki) |
| Czat | Streaming, cytowania (plik + strona), wiele tur, wątki w Postgres |
| Frontend | Vite + React + TS + assistant-ui |
| Jakość | Ewaluacja retrievalu (hit@k, MRR); bez Alembic, auth i pytest w v1 |
| Tooling | `uv` + Python 3.12, `ruff` |

## Architektura

```
             ┌──────────── docker compose ────────────┐
PDF folder → │ ollama (qwen2.5:1.5b, bge-m3)          │
  rag-ingest │ pgvector (pg17 + vector + pg_trgm)     │
     │       └────────────────────────────────────────┘
     ▼                     ▲            ▲
  documents/chunks ────────┘            │
                                        │
React (assistant-ui) ──SSE──► FastAPI ──► LangGraph:
                                          condense → self_query → retrieve(hybrid) → rerank → generate
                                          checkpointer: PostgresSaver
```

## Struktura katalogów

```
rag/
  db/init.sql                  # rozszerzenia, tabele, indeksy (montowane do docker-entrypoint-initdb.d)
  backend/
    pyproject.toml             # uv, py3.12; skrypty: rag-ingest, rag-eval, rag-api
    .env.example
    src/rag/
      config.py                # pydantic-settings
      db.py                    # psycopg3 AsyncConnectionPool
      ingest/   loader.py chunking.py indexer.py cli.py
      retrieval/ vector.py trigram.py hybrid.py filters.py rerank.py retriever.py
      graph/    state.py prompts.py nodes.py graph.py
      api/      main.py routes/{chat,threads,documents,health}.py sse.py
      eval/     run_eval.py
  eval/questions.jsonl
  frontend/                    # Vite + React + TS + Tailwind + assistant-ui
data/pdfs/<kategoria>/*.pdf    # podfolder = kategoria w metadanych
```

## Docker compose (rozszerzenie głównego pliku)

```yaml
  pgvector:
    image: pgvector/pgvector:0.8.1-pg17  # pgvector >= 0.8 (iterative index scans)
    environment: [POSTGRES_USER=rag, POSTGRES_PASSWORD=rag, POSTGRES_DB=rag]
    ports: ["${PG_PORT:-5432}:5432"]
    volumes:
      - ${PG_DATA:-./data/pgvector}:/var/lib/postgresql/data
      - ./rag/db/init.sql:/docker-entrypoint-initdb.d/01-init.sql:ro
    healthcheck: { test: ["CMD", "pg_isready", "-U", "rag"], interval: 5s }
```

Uwaga: `init.sql` wykonuje się tylko na pustym wolumenie. Bez Alembic każda zmiana schematu to ręczny skrypt albo `docker compose down -v`.

## Schemat bazy

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE documents (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source_path text UNIQUE NOT NULL,      -- względna ścieżka w data/pdfs
  filename    text NOT NULL,
  category    text,                      -- z nazwy podfolderu
  title       text,                      -- z metadanych PDF
  sha256      text NOT NULL,
  page_count  int,
  metadata    jsonb NOT NULL DEFAULT '{}',
  indexed_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chunks (
  id          bigserial PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index int  NOT NULL,
  page        int  NOT NULL,
  content     text NOT NULL,
  embedding   vector(1024) NOT NULL,
  metadata    jsonb NOT NULL DEFAULT '{}'  -- kopia source/category/title dla filtrów
);

CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ON chunks USING gin (content gin_trgm_ops);
CREATE INDEX ON chunks USING gin (metadata jsonb_path_ops);
CREATE INDEX ON chunks (document_id);

CREATE TABLE threads (                      -- metadane listy wątków dla UI
  id         uuid PRIMARY KEY,
  title      text,
  archived   boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
-- Treść rozmów: tabele checkpointów LangGraph (tworzy je checkpointer.setup()).
```

## Etap 1: ingest (`uv run rag-ingest ./data/pdfs`)

1. Przejdź rekurencyjnie po `*.pdf`, policz SHA-256.
2. Porównaj z `documents`: **nowy** → indeksuj; **zmieniony hash** → usuń dokument (kaskada chunków) i indeksuj ponownie; **brak pliku** → usuń; **bez zmian** → pomiń.
3. `pymupdf` → strony; czyszczenie (łączenie dzielenia wyrazów `-\n`, białe znaki, puste strony).
4. `RecursiveCharacterTextSplitter` per strona (start: ~1000 znaków, overlap 150). Chunk nie przekracza strony, więc cytowanie strony jest dokładne.
5. `OllamaEmbeddings(model="bge-m3")` partiami (np. 32), zapis jedną transakcją na dokument.
6. Raport: dodane / zmienione / usunięte / pominięte, liczba chunków, czas.

Weryfikacja: drugie uruchomienie bez zmian = 0 operacji; podmiana pliku = tylko jego chunki się zmieniają.

## Etap 2: retrieval

- **Filtry**: `Filters(sources, categories)` → `WHERE metadata @> ...` stosowane w obu gałęziach.
- **Wektor**: `ORDER BY embedding <=> :q LIMIT 30`; przy filtrach `SET LOCAL hnsw.iterative_scan = relaxed_order`, żeby HNSW nie zwracał za mało wyników.
- **Trigramy**: `WHERE :q <% content ORDER BY word_similarity(:q, content) DESC LIMIT 30` (dobre dla nazw własnych, kodów i numerów, odporne na odmianę i literówki).
- **RRF**: `score = Σ 1/(60 + rank)` → top 20.
- **Reranker**: CrossEncoder `bge-reranker-v2-m3` na (pytanie, chunk) → top 5 z progiem. Model ładowany raz w `lifespan`, wywołanie w `run_in_threadpool`. Torch CPU z indeksu `download.pytorch.org/whl/cpu` (bez kilku GB kół CUDA).
- Całość jako `BaseRetriever` z LangChain, żeby dało się go użyć w ewaluacji i w grafie.

## Etap 3: graf LangGraph

Stan: `messages`, `question`, `standalone_question`, `ui_filters`, `llm_filters`, `candidates`, `sources`.

| Węzeł | Działanie |
|---|---|
| `condense` | Jeśli jest historia: przepisz pytanie na samodzielne. Bez historii: przepuść. |
| `self_query` | `with_structured_output(FilterSpec)`; w prompcie lista dozwolonych źródeł i kategorii z bazy. Nieznane wartości są odrzucane, błąd → brak filtra. |
| `retrieve` | Filtry z UI są twarde; filtry LLM zawężają je (część wspólna). Jeśli z filtrem LLM wyjdzie 0 wyników → ponów bez niego. |
| `rerank` | top 20 → top 5, zapis `sources` (id, plik, strona, fragment) w stanie. |
| `generate` | Prompt po polsku, kontekst numerowany `[1]..[n]`; model ma cytować `[n]`, a gdy odpowiedzi nie ma w kontekście, powiedzieć, że nie wie. `ChatOllama(num_ctx=8192)` (domyślny kontekst jest za mały na 5 chunków + historię). |

Checkpointer: `AsyncPostgresSaver` (pakiet `langgraph-checkpoint-postgres`), `thread_id` = id wątku. Źródła zapisywane przy wiadomości AI (np. `additional_kwargs["sources"]`), żeby wracały po przeładowaniu wątku.

## Etap 4: API FastAPI

| Endpoint | Opis |
|---|---|
| `POST /api/threads` | nowy wątek |
| `GET /api/threads` | lista (bez zarchiwizowanych) |
| `PATCH /api/threads/{id}` | tytuł / archiwizacja |
| `DELETE /api/threads/{id}` | usuń wątek + checkpointy |
| `GET /api/threads/{id}/messages` | historia z `graph.aget_state` (z cytowaniami) |
| `POST /api/threads/{id}/chat` | `{message, filters}` → SSE |
| `GET /api/documents/facets` | źródła i kategorie do panelu filtrów |
| `GET /api/health` | db + ollama + reranker |

Zdarzenia SSE: `status` (etap grafu), `sources` (po reranku), `token` (z `astream(stream_mode="messages")`, tylko węzeł `generate`), `done`, `error`. Tytuł wątku: pierwsze pytanie przycięte do 60 znaków (bez dodatkowego wywołania LLM).

## Etap 5: frontend (Vite + React + TS + assistant-ui)

- Runtime lokalny assistant-ui z własnym adapterem modelu: generator czytający SSE z `/api/threads/{id}/chat` i emitujący tekst oraz źródła.
- Lista wątków przez adapter zdalnej listy wątków podpięty pod `/api/threads`.
- Cytowania: części wiadomości typu „source” lub własny komponent (plik, strona, rozwijany fragment); `[n]` w tekście podświetla odpowiadające źródło.
- Panel filtrów nad polem wiadomości (multi-select źródeł i kategorii z `/facets`), przekazywany w żądaniu.
- Proxy Vite `/api` → `localhost:8000` (bez CORS w dev).

> Do weryfikacji w aktualnej dokumentacji assistant-ui: nazwy runtime'ów, adapterów listy wątków i typów części wiadomości (API zmienia się między wersjami). Tak samo importy `AsyncPostgresSaver`.

## Etap 6: ewaluacja retrievalu (`uv run rag-eval`)

- `rag/eval/questions.jsonl`: `{question, expected_source, expected_pages, filters?}`; na start 20–30 pytań pisanych ręcznie do własnych PDF-ów.
- Warianty: wektor, trigramy, hybryda (RRF), hybryda + reranker.
- Metryki: hit@1/@5, MRR@10, opóźnienie p50/p95; wynik w tabeli i w `eval/results/<data>.json`.
- Służy do strojenia: rozmiar chunka, k w każdej gałęzi, próg rerankera.

## Kolejność prac

1. Compose + `init.sql` + szkielet `uv` + `config.py`
2. Ingest CLI (sprawdzenie idempotencji)
3. Retrieval + ewaluacja (bazowe liczby **przed** budową czatu)
4. Graf LangGraph + API SSE + wątki
5. Frontend: czat, streaming, cytowania, wątki, filtry
6. README: uruchomienie end-to-end, zmienne `.env`

## Ryzyka

- **qwen2.5:1.5b** jest słaby w przepisywaniu pytań, self-query i trzymaniu się cytowań. Na to są: walidacja filtrów, fallback bez filtra LLM i nazwy modeli w `.env`, żeby łatwo podmienić model na większy.
- **Trigramy na długich chunkach**: `word_similarity` działa dobrze dla krótkich fraz i nazw, słabiej dla długich pytań. Ewaluacja pokaże, czy gałąź trigramowa coś wnosi.
- **Reranker na CPU**: 20 par to około 1–3 s. Jeśli to za wolno, zmniejszyć liczbę kandydatów albo użyć GPU.
- **Brak migracji**: zmiany schematu wymagają ręcznego SQL albo odtworzenia wolumenu.
