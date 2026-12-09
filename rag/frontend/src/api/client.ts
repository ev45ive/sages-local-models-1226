// Klient HTTP dla API RAG (docs/rag-api-contract.md). Ścieżki względne: w dev obsługuje je proxy Vite.

import { parseSse } from './sse'
import type { ChatEvent, ChatMessage, Facets, Filters, Health, Thread } from './types'

const BASE = '/api'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

async function errorFrom(res: Response): Promise<ApiError> {
  let detail = `${res.status} ${res.statusText}`
  try {
    const body = await res.json()
    if (typeof body?.detail === 'string') detail = body.detail
    else if (body?.detail) detail = JSON.stringify(body.detail)
  } catch {
    // brak JSON w odpowiedzi
  }
  return new ApiError(res.status, detail)
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) throw await errorFrom(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const api = {
  health: () => request<Health>('/health'),
  facets: () => request<Facets>('/documents/facets'),

  listThreads: (archived = false) => request<Thread[]>(`/threads?archived=${archived}`),
  createThread: (body: { id?: string; title?: string } = {}) =>
    request<Thread>('/threads', { method: 'POST', body: JSON.stringify(body) }),
  getThread: (id: string) => request<Thread>(`/threads/${encodeURIComponent(id)}`),
  updateThread: (id: string, patch: { title?: string; archived?: boolean }) =>
    request<Thread>(`/threads/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteThread: (id: string) =>
    request<void>(`/threads/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getMessages: (id: string) => request<ChatMessage[]>(`/threads/${encodeURIComponent(id)}/messages`),

  /** POST /chat jako strumień zdarzeń. Abort sygnału przerywa generowanie po stronie serwera. */
  async *chat(
    threadId: string,
    message: string,
    filters: Filters,
    signal: AbortSignal,
  ): AsyncGenerator<ChatEvent, void, undefined> {
    const res = await fetch(`${BASE}/threads/${encodeURIComponent(threadId)}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ message, filters }),
      signal,
    })
    if (!res.ok) throw await errorFrom(res)
    if (!res.body) throw new ApiError(res.status, 'Pusta odpowiedź serwera')

    for await (const msg of parseSse(res.body, signal)) {
      let parsed: ChatEvent
      try {
        parsed = JSON.parse(msg.data) as ChatEvent
      } catch {
        continue // uszkodzone zdarzenie - pomijamy
      }
      // `type` w data jest źródłem prawdy; nazwa `event:` powinna być taka sama.
      if (!parsed.type) parsed = { ...(parsed as object), type: msg.event } as ChatEvent
      yield parsed
    }
  },
}
