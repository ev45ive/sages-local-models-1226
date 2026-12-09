# Frontend RAG (Vite + React + TS + assistant-ui)

Czat nad dokumentami: streaming odpowiedzi, cytowania [n] ze źródłami, wątki (zmiana nazwy, archiwum, usuwanie), filtry po kategoriach i dokumentach.
Kontrakt API: [docs/rag-api-contract.md](../../docs/rag-api-contract.md).

```bash
cd rag/frontend
npm install
npm run dev          # http://localhost:5173, /api -> http://127.0.0.1:8000 (backend: uv run rag-api)
```

Bez backendu, na mocku (Node bez zależności, dane w pamięci):

```bash
npm run mock                                              # mock API na :8000
npm run dev

# gdy :8000 jest zajęty:
MOCK_PORT=8010 npm run mock
VITE_API_TARGET=http://127.0.0.1:8010 npm run dev
```

W mocku wiadomość zawierająca „błąd” zwraca zdarzenie `error`, a zawierająca „nic” daje odpowiedź bez źródeł.

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `VITE_API_TARGET` | `http://127.0.0.1:8000` | cel proxy `/api` w `npm run dev` |
| `MOCK_PORT` | `8000` | port mocka |
| `MOCK_TOKEN_DELAY_MS` / `MOCK_STAGE_DELAY_MS` | `35` / `400` | tempo streamu w mocku |

Inne skrypty: `npm run build` (typecheck + build do `dist/`), `npm run typecheck`, `npm run lint` (oxlint).

## Struktura

```
src/api/types.ts        typy z kontraktu (odwzorowanie rag/backend/src/rag/contracts.py)
src/api/sse.ts          parser SSE dla POST (fetch + ReadableStream, komentarze ": ping", AbortSignal)
src/api/client.ts       klient REST + api.chat() jako async generator zdarzeń
src/state/useRagChat.ts stan: wątki, wiadomości per wątek, stream, filtry
src/App.tsx             useExternalStoreRuntime (assistant-ui) + układ
src/components/         Sidebar (wątki, status API), ChatThread (wiadomości, composer, filtry),
                        Messages (status etapu, błąd, źródła), citations ([n] -> źródło)
mock/server.mjs         mock API zgodny z kontraktem
```

Runtime: `useExternalStoreRuntime` z `@assistant-ui/react`. Historię trzyma backend (checkpointy LangGraph), więc frontend przechowuje własny stan wiadomości, a własne dane (źródła, etap, błąd, użyte filtry) przekazuje w `metadata.custom` każdej wiadomości.
