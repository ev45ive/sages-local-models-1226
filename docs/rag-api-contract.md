# Kontrakt API RAG (HTTP + SSE)

Status: v0.1, 2026-12-09. Źródło prawdy dla typów: [rag/backend/src/rag/contracts.py](../rag/backend/src/rag/contracts.py).
Frontend odwzorowuje je w `rag/frontend/src/api/types.ts`.

Bazowy adres: `http://127.0.0.1:8000`, wszystkie ścieżki z prefiksem `/api`. W dev frontend używa proxy Vite (`/api` → `:8000`).
JSON w `snake_case`. Błędy HTTP: `{"detail": "komunikat"}` (format FastAPI). Identyfikatory wątków: UUID v4 jako string.

## Typy

```ts
type Stage = "condense" | "self_query" | "retrieve" | "rerank" | "generate";

interface Filters { sources: string[]; categories: string[] }      // puste listy = bez filtra

interface Source {
  n: number;                 // numer odnośnika [n] w tekście odpowiedzi
  chunk_id: number;
  document_id: string;
  source: string;            // "szkolenie/slajdy.pdf"
  filename: string;          // "slajdy.pdf"
  category: string | null;
  title: string | null;
  page: number;              // od 1
  snippet: string;           // pełny fragment; UI przycina
  score: number | null;
}

interface Thread {
  id: string;
  title: string | null;      // null do pierwszej wiadomości; potem pierwsze pytanie przycięte do 60 znaków
  archived: boolean;
  created_at: string;        // ISO 8601
  updated_at: string;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];         // tylko assistant; dla user []
}
```

## Endpointy

| Metoda | Ścieżka | Body | Odpowiedź |
|---|---|---|---|
| `GET` | `/api/health` | – | `200 {"status": "ok" \| "degraded", "db": bool, "ollama": bool}` |
| `GET` | `/api/documents/facets` | – | `200 {"sources": [{"source", "filename", "category", "title"}], "categories": string[]}` |
| `GET` | `/api/threads?archived=false` | – | `200 Thread[]`, sortowane po `updated_at` malejąco |
| `POST` | `/api/threads` | `{"id"?: string, "title"?: string}` | `201 Thread` (gdy `id` podane i istnieje → `200` z istniejącym) |
| `GET` | `/api/threads/{id}` | – | `200 Thread` / `404` |
| `PATCH` | `/api/threads/{id}` | `{"title"?: string, "archived"?: bool}` | `200 Thread` / `404` |
| `DELETE` | `/api/threads/{id}` | – | `204` (usuwa wiersz i checkpointy) / `404` |
| `GET` | `/api/threads/{id}/messages` | – | `200 ChatMessage[]` / `404` |
| `POST` | `/api/threads/{id}/chat` | `{"message": string, "filters"?: Filters}` | `200 text/event-stream` / `404` / `422` (pusta wiadomość) |

`POST /chat` aktualizuje `updated_at` wątku, a gdy `title` jest `null`, ustawia go z pierwszej wiadomości.

## Stream SSE (`POST /api/threads/{id}/chat`)

To `POST`, więc przeglądarkowy `EventSource` nie wystarczy: klient czyta odpowiedź przez `fetch` + `ReadableStream` i parsuje format SSE. Każde zdarzenie ma `event:` = pole `type` i `data:` = JSON całego obiektu (razem z `type`):

```
event: status
data: {"type":"status","stage":"retrieve"}

event: sources
data: {"type":"sources","sources":[Source...],"applied_filters":{"sources":[],"categories":["szkolenie"]}}

event: status
data: {"type":"status","stage":"generate"}

event: token
data: {"type":"token","text":"Ollama "}

event: done
data: {"type":"done","message_id":"run-…"}
```

Kolejność: `status`* → `sources` → `status(generate)` → `token`* → `done`.
Błąd w trakcie: `event: error` / `data: {"type":"error","message":"…","stage":"retrieve"}` jako ostatnie zdarzenie (HTTP nadal 200).
`sources` może być pustą listą: model odpowiada wtedy, że nie znalazł informacji w dokumentach.
Serwer wysyła co 15 s komentarz `: ping` (keep-alive), który klient ignoruje. Zamknięcie połączenia przez klienta przerywa generowanie.
