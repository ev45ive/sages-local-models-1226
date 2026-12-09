# Architektura: lokalny asystent RAG

Status: **wersja wstępna (v0.1)**, 2026-12-09
Powiązane: [rag-spec.md](rag-spec.md) · [rag-plan.md](rag-plan.md)

## 1. Przegląd

```mermaid
flowchart LR
    subgraph host["Maszyna lokalna"]
        PDF[/"data/pdfs/kategoria/*.pdf"/]
        CLI["rag-ingest (CLI)"]
        EVAL["rag-eval (CLI)"]
        WEB["Frontend<br/>Vite + React + assistant-ui<br/>:5173"]
        API["API FastAPI + LangGraph<br/>reranker w procesie<br/>:8000"]
    end
    subgraph compose["docker compose (infra)"]
        OLL["Ollama :11434<br/>qwen2.5:1.5b, bge-m3"]
        PG[("Postgres 17 :5432<br/>pgvector + pg_trgm<br/>+ checkpointy LangGraph")]
    end

    PDF --> CLI
    CLI -- embeddingi --> OLL
    CLI -- documents / chunks --> PG
    WEB -- "REST + SSE (/api, proxy Vite)" --> API
    API -- "czat, embeddingi" --> OLL
    API -- "wyszukiwanie, wątki, checkpointy" --> PG
    EVAL --> API
```

`rag-eval` importuje moduł retrievalu bezpośrednio, nie odpytuje API przez HTTP. Strzałka oznacza wspólny kod.

## 2. Komponenty

| Komponent | Technologia | Odpowiedzialność |
|---|---|---|
| **Ollama** | kontener z [docker-compose.yml](../docker-compose.yml) | Generowanie (`qwen2.5:1.5b`) i embeddingi (`bge-m3`, domyślne parametry, bez własnych Modelfiles). |
| **pgvector** | `pgvector/pgvector:0.8.1-pg17` (kontener `rag-pgvector`) | Dokumenty, chunki z wektorami, indeksy HNSW / trigram / JSONB, wątki, checkpointy LangGraph. |
| **rag-ingest** | Python, `pymupdf` → `Document` z langchain-core, `RecursiveCharacterTextSplitter`, `OllamaEmbeddings` | Przyrostowe indeksowanie folderu PDF. |
| **Retrieval** | SQL (psycopg3) + `BaseRetriever` LangChain + sentence-transformers | Wyszukiwanie hybrydowe, filtry, RRF, reranking. |
| **Graf czatu** | LangGraph + `AsyncPostgresSaver` | Przepisanie pytania, self-query, retrieval, rerank, generowanie. Stan wątków. |
| **API** | FastAPI, SSE | Endpointy wątków, czatu, facetów i health. Streaming zdarzeń z grafu. |
| **Frontend** | Vite + React + TS + Tailwind + assistant-ui | Czat, lista wątków, panel filtrów, prezentacja cytowań. |
| **rag-eval** | Python | Metryki retrievalu dla wariantów wyszukiwania. |

## 3. Struktura kodu

```
rag/
  db/init.sql
  backend/
    pyproject.toml          # uv, Python 3.12; entry points: rag-ingest, rag-eval, rag-api
    .env.example
    src/rag/
      config.py             # Settings (pydantic-settings)
      db.py                 # AsyncConnectionPool
      ingest/   loader.py  chunking.py  indexer.py  cli.py
      retrieval/ vector.py trigram.py  hybrid.py   filters.py  rerank.py  retriever.py
      graph/    state.py   prompts.py  nodes.py    graph.py
      api/      main.py    sse.py      routes/{chat,threads,documents,health}.py
      eval/     run_eval.py
  eval/questions.jsonl
  frontend/
```

Zależności między modułami idą w jedną stronę: `api → graph → retrieval → db`, a `ingest → db`. Moduł `retrieval` nie zna LangGraph, więc korzysta z niego również `rag-eval`.

## 4. Przepływ: ingest

```mermaid
flowchart TD
    A[Skan katalogu *.pdf] --> B[SHA-256 każdego pliku]
    B --> C{Porównanie z tabelą documents}
    C -- nowy --> E[Indeksuj]
    C -- inny hash --> D[DELETE document<br/>kaskada chunków] --> E
    C -- brak pliku na dysku --> F[DELETE document]
    C -- bez zmian --> G[Pomiń]
    E --> E1[pymupdf: strony + metadane]
    E1 --> E2[Czyszczenie tekstu]
    E2 --> E3[Split per strona<br/>~1000 znaków / overlap 150]
    E3 --> E4[Embeddingi partiami przez Ollamę]
    E4 --> E5[INSERT documents + chunks<br/>jedna transakcja na plik]
    E5 & F & G --> R[Raport]
```

## 5. Przepływ: pytanie w czacie

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as FastAPI
    participant G as LangGraph
    participant O as Ollama
    participant DB as Postgres
    participant RR as Reranker (w procesie)

    UI->>API: POST /api/threads/{id}/chat {message, filters}
    API->>G: astream(input, thread_id)
    G->>DB: wczytaj checkpoint (historia)
    G->>O: condense (jeśli jest historia)
    G->>O: self_query → FilterSpec (JSON)
    G-->>API: status: retrieve
    API-->>UI: event: status
    G->>O: embedding pytania
    par gałąź wektorowa
        G->>DB: ORDER BY embedding <=> q LIMIT 30
    and gałąź trigramowa
        G->>DB: WHERE q <% content LIMIT 30
    end
    G->>G: RRF → top 20
    G->>RR: predict(pytanie, chunk) ×20
    G-->>API: sources (top 5)
    API-->>UI: event: sources
    G->>O: generate (stream)
    loop tokeny
        API-->>UI: event: token
    end
    G->>DB: zapis checkpointu (wiadomości + źródła)
    API-->>UI: event: done
```

## 6. Model danych

```mermaid
erDiagram
    documents ||--o{ chunks : "ON DELETE CASCADE"
    documents {
        uuid id PK
        text source_path UK "ścieżka względna"
        text filename
        text category "z podfolderu"
        text title
        text sha256
        int page_count
        jsonb metadata
        timestamptz indexed_at
    }
    chunks {
        bigserial id PK
        uuid document_id FK
        int chunk_index
        int page
        text content
        vector_1024 embedding
        jsonb metadata "source, category, title"
    }
    threads {
        uuid id PK
        text title
        boolean archived
        timestamptz created_at
        timestamptz updated_at
    }
```

**Indeksy na `chunks`**: `hnsw (embedding vector_cosine_ops)`, `gin (content gin_trgm_ops)`, `gin (metadata jsonb_path_ops)`, `btree (document_id)`.

**Checkpointy LangGraph**: tabele tworzone przez `AsyncPostgresSaver.setup()` w tej samej bazie. `threads.id` = `thread_id` w konfiguracji grafu. Tabela `threads` trzyma tylko metadane listy wątków, a treść rozmów jest w checkpointach.

`metadata` w `chunks` jest celowo zdenormalizowane (kopia pól dokumentu), żeby filtr był pojedynczym `metadata @> '{...}'` bez JOIN-a w zapytaniu wektorowym.

## 7. Wyszukiwanie hybrydowe

| Krok | Implementacja | Parametr (`.env`) |
|---|---|---|
| Filtr | `metadata->>'source' = ANY(:sources) AND metadata->>'category' = ANY(:categories)` (OR w obrębie pola) | – |
| Wektor | `ORDER BY embedding <=> :q`, `hnsw.iterative_scan = relaxed_order` + ponowne sortowanie | `RETRIEVE_K_VECTOR=30`, `HNSW_EF_SEARCH=100` |
| Trigramy | **per słowo** pytania (bez stop-słów): `term <% content`, wynik = `Σ word_similarity × ln(1 + N/df)` | `RETRIEVE_K_TRIGRAM=30`, `TRIGRAM_THRESHOLD=0.5` |
| Fuzja | RRF: `Σ 1 / (RRF_K + rank)` | `RRF_K=60`, `RERANK_CANDIDATES=20` |
| Rerank | `CrossEncoder("BAAI/bge-reranker-v2-m3").predict(pairs)`, wynik po sigmoidzie 0..1 | `FINAL_K=5`, `RERANK_MIN_SCORE` |

Każdy wariant (`vector`, `trigram`, `hybrid`, `rerank`) da się wywołać osobno przez `HybridRetriever.search(mode=...)`, z czego korzysta `rag-eval`. `RagRetriever` opakowuje go jako `BaseRetriever` z LangChain.

**Dlaczego trigramy per słowo:** `word_similarity(całe_pytanie, fragment)` wymaga, żeby prawie całe pytanie wystąpiło w tekście („ile kosztuje bilet” vs „Cena biletu…” = 0.28 przy progu 0.6). Pojedyncze słowa łapią odmianę („bilet” vs „biletu” = 0.83), a waga IDF obniża znaczenie słów częstych w korpusie.

**Wywołania synchroniczne:** retrieval używa `psycopg_pool.ConnectionPool` i synchronicznych funkcji. API (etap 4) wywoła je w puli wątków, bo reranker i tak blokuje CPU/GPU.

## 8. Graf LangGraph

```mermaid
stateDiagram-v2
    [*] --> condense
    condense --> self_query
    self_query --> retrieve
    retrieve --> retrieve_fallback: 0 wyników z filtrem LLM
    retrieve_fallback --> rerank
    retrieve --> rerank
    rerank --> generate
    generate --> [*]
```

**Stan** (`TypedDict`): `messages` (reducer `add_messages`), `question`, `standalone_question`, `ui_filters`, `llm_filters`, `candidates`, `sources`.

| Węzeł | Wejście → wyjście | Uwagi |
|---|---|---|
| `condense` | `messages`, `question` → `standalone_question` | Pomijany przy pierwszym pytaniu. |
| `self_query` | `standalone_question` + dozwolone wartości z DB → `llm_filters` | `with_structured_output`, walidacja wartości, wyłączany flagą `SELF_QUERY_ENABLED`. |
| `retrieve` | pytanie + `ui_filters ∩ llm_filters` → `candidates` | Gdy filtr LLM daje 0 wyników, ponowienie z samym `ui_filters`. |
| `rerank` | `candidates` → `sources` (top-k) | |
| `generate` | `sources`, `messages` → `AIMessage` | `ChatOllama(num_ctx=8192)`; źródła w `additional_kwargs["sources"]`. |

## 9. API

| Metoda | Ścieżka | Opis |
|---|---|---|
| `POST` | `/api/threads` | Utwórz wątek → `{id}` |
| `GET` | `/api/threads` | Lista niezarchiwizowanych |
| `PATCH` | `/api/threads/{id}` | `{title?, archived?}` |
| `DELETE` | `/api/threads/{id}` | Usuń wątek i jego checkpointy |
| `GET` | `/api/threads/{id}/messages` | Historia z `graph.aget_state()`, z `sources` |
| `POST` | `/api/threads/{id}/chat` | `{message, filters: {sources?, categories?}}` → `text/event-stream` |
| `GET` | `/api/documents/facets` | `{sources: [...], categories: [...]}` |
| `GET` | `/api/health` | `{db, ollama, reranker}` |

### Kontrakt SSE (`/chat`)

```
event: status
data: {"stage": "condense" | "self_query" | "retrieve" | "rerank" | "generate"}

event: sources
data: [{"n": 1, "chunk_id": 123, "document_id": "…", "filename": "regulamin.pdf",
        "category": "prawo", "page": 4, "snippet": "…", "score": 0.87}]

event: token
data: {"text": "…"}

event: done
data: {"message_id": "…"}

event: error
data: {"message": "…", "stage": "…"}
```

Tokeny pochodzą z `graph.astream(stream_mode="messages")`, filtrowane do węzła `generate`. Rozłączenie klienta przerywa generowanie.

## 10. Frontend

- **Runtime**: lokalny runtime assistant-ui z własnym adapterem modelu. Adapter to async generator czytający SSE i aktualizujący treść wiadomości (tekst i źródła).
- **Wątki**: adapter zdalnej listy wątków mapujący operacje na `/api/threads`. Historia z `/messages`.
- **Cytowania**: lista źródeł pod wiadomością (plik, strona, rozwijany fragment). `[n]` w tekście linkuje do źródła.
- **Filtry**: multi-select źródeł i kategorii (z `/facets`) nad polem wiadomości. Wartości dołączane do żądania `/chat`.
- **Dev**: proxy Vite `/api` → `http://localhost:8000`, bez CORS.

> Do weryfikacji w aktualnej dokumentacji assistant-ui: nazwy runtime'ów i adapterów (lista wątków, części wiadomości typu źródło). API biblioteki zmienia się między wersjami.

## 11. Konfiguracja (`rag/backend/.env`)

```dotenv
DATABASE_URL=postgresql://rag:rag@localhost:5432/rag
OLLAMA_BASE_URL=http://localhost:11434
CHAT_MODEL=qwen2.5:1.5b
CHAT_NUM_CTX=8192
EMBED_MODEL=bge-m3
EMBED_DIM=1024
RERANK_MODEL=BAAI/bge-reranker-v2-m3
RERANK_DEVICE=cpu
PDF_DIR=../../data/pdfs
CHUNK_SIZE=1000
CHUNK_OVERLAP=150
RETRIEVE_K_VECTOR=30
RETRIEVE_K_TRIGRAM=30
RRF_K=60
RERANK_CANDIDATES=20
FINAL_K=5
# RERANK_MIN_SCORE=0.1
HNSW_EF_SEARCH=100
TRIGRAM_THRESHOLD=0.5
RERANK_MAX_LENGTH=512
SELF_QUERY_ENABLED=true
```

## 12. Decyzje architektoniczne

| # | Decyzja | Odrzucone alternatywy | Uzasadnienie |
|---|---|---|---|
| D1 | Własny schemat SQL zamiast `langchain-postgres` PGVector | PGVector store | Potrzebne trigramy, JSONB z indeksem, kasowanie per dokument i jeden SQL dla hybrydy. |
| D2 | `pg_trgm` jako gałąź leksykalna | `tsvector` `simple`, słownik hunspell polish | Brak polskiego słownika w Postgres. Trigramy są odporne na odmianę i literówki bez dodatkowej konfiguracji. |
| D3 | Reranker w procesie API | kontener TEI, FlashRank | Brak dodatkowej usługi. Wielojęzyczny model dobrej jakości. Koszt: PyTorch (CPU) w zależnościach. |
| D4 | LangGraph + `AsyncPostgresSaver` | LCEL + własne tabele historii | Trwałe wątki i historia bez własnego kodu, a etapy grafu łatwo streamować jako statusy. |
| D5 | Chunk w obrębie jednej strony | split całego dokumentu | Dokładne cytowanie strony. Koszt: zdania na granicy stron są rozcięte. |
| D6 | Infra w compose, aplikacja lokalnie | wszystko w compose | Szybszy cykl developerski (hot reload). Konteneryzacja API później. |
| D7 | Schemat w `init.sql`, bez migracji | Alembic | Prostota v1. Zmiany schematu na razie ręcznie albo przez odtworzenie wolumenu. |
| D8 | Filtr UI twardy, self-query miękki z fallbackiem | tylko jedno źródło filtrów | Mały model może się mylić. Błędny filtr LLM nie może wyzerować wyników. |

## 13. Ryzyka

| Ryzyko | Wpływ | Mitygacja |
|---|---|---|
| `qwen2.5:1.5b` słabo przepisuje pytania, filtruje i cytuje | niższa trafność, brak `[n]` | walidacja filtrów, fallback, flaga self-query, model w `.env` |
| Trigramy słabe dla długich pytań | gałąź leksykalna tylko dodaje szum | pomiar w `rag-eval`, możliwość wyłączenia |
| Reranker na CPU: **zmierzone ~21 s / 20 par** (i9-12900HK, p95 26 s) | nieakceptowalny czas odpowiedzi | GPU (`RERANK_DEVICE=cuda`, torch z CUDA), mniej kandydatów albo reranker wyłączony |
| HNSW + filtr zwraca za mało wyników | puste odpowiedzi przy filtrach | `hnsw.iterative_scan` (pgvector ≥ 0.8) |
| `init.sql` działa tylko na pustym wolumenie | zmiana schematu nie wchodzi | udokumentowane, docelowo Alembic |
| Zmiana modelu embeddingów | niespójne wektory | `EMBED_DIM` + pełny re-ingest |
