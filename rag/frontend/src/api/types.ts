// Odwzorowanie docs/rag-api-contract.md i rag/backend/src/rag/contracts.py.
// Zmiana kontraktu = zmiana w obu miejscach.

export type Stage = 'condense' | 'self_query' | 'retrieve' | 'rerank' | 'generate'

export interface Filters {
  sources: string[]
  categories: string[]
}

export interface Source {
  n: number
  chunk_id: number
  document_id: string
  source: string
  filename: string
  category: string | null
  title: string | null
  page: number
  snippet: string
  score: number | null
}

export interface Thread {
  id: string
  title: string | null
  archived: boolean
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
}

export interface FacetSource {
  source: string
  filename: string
  category: string | null
  title: string | null
}

export interface Facets {
  sources: FacetSource[]
  categories: string[]
}

export interface Health {
  status: 'ok' | 'degraded'
  db: boolean
  ollama: boolean
}

// --- Zdarzenia SSE (pole `type` = nazwa zdarzenia) ---

export interface StatusEvent {
  type: 'status'
  stage: Stage
}

export interface SourcesEvent {
  type: 'sources'
  sources: Source[]
  applied_filters: Filters
}

export interface TokenEvent {
  type: 'token'
  text: string
}

export interface DoneEvent {
  type: 'done'
  message_id: string
}

export interface ErrorEvent {
  type: 'error'
  message: string
  stage: Stage | null
}

export type ChatEvent = StatusEvent | SourcesEvent | TokenEvent | DoneEvent | ErrorEvent

export const EMPTY_FILTERS: Filters = { sources: [], categories: [] }
