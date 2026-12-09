// Stan czatu po stronie przeglądarki: wątki, wiadomości per wątek, bieżący stream.
// Źródłem prawdy dla historii jest backend (checkpointy LangGraph); tutaj trzymamy kopię
// do wyświetlania + stan trwającej odpowiedzi (status etapu, źródła, błąd).
// Dane trafiają do assistant-ui przez useExternalStoreRuntime (App.tsx).

import type { AppendMessage, ThreadMessageLike } from '@assistant-ui/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import {
  EMPTY_FILTERS,
  type ChatMessage,
  type Filters,
  type Source,
  type Stage,
  type Thread,
} from '../api/types'

export type UiStatus = 'running' | 'complete' | 'error' | 'cancelled'

export interface UiMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
  appliedFilters?: Filters
  stage?: Stage | null
  status: UiStatus
  error?: string
  serverId?: string
}

/** Dane własne dołączane do wiadomości assistant-ui (metadata.custom). */
export interface MessageCustom {
  sources: Source[]
  appliedFilters?: Filters
  stage?: Stage | null
  uiStatus: UiStatus
  error?: string
  [key: string]: unknown
}

export function convertMessage(m: UiMessage): ThreadMessageLike {
  const custom: MessageCustom = {
    sources: m.sources,
    appliedFilters: m.appliedFilters,
    stage: m.stage,
    uiStatus: m.status,
    error: m.error,
  }
  return {
    id: m.id,
    role: m.role,
    content: [{ type: 'text', text: m.content }],
    status:
      m.role === 'user'
        ? undefined
        : m.status === 'running'
          ? { type: 'running' }
          : m.status === 'complete'
            ? { type: 'complete', reason: 'stop' }
            : m.status === 'cancelled'
              ? { type: 'incomplete', reason: 'cancelled' }
              : { type: 'incomplete', reason: 'error', error: m.error ?? 'Błąd' },
    metadata: { custom },
  }
}

function fromServer(m: ChatMessage): UiMessage {
  return {
    id: m.id,
    serverId: m.id,
    role: m.role,
    content: m.content,
    sources: m.sources ?? [],
    status: 'complete',
  }
}

function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

const newId = () => crypto.randomUUID()

export function useRagChat() {
  const [threads, setThreads] = useState<Thread[]>([])
  const [archivedThreads, setArchivedThreads] = useState<Thread[]>([])
  const [threadsLoading, setThreadsLoading] = useState(true)
  const [activeId, setActiveIdState] = useState<string | null>(null)
  const [messagesByThread, setMessagesByThread] = useState<Record<string, UiMessage[]>>({})
  const [loadingThreadId, setLoadingThreadId] = useState<string | null>(null)
  const [runningThreadId, setRunningThreadId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [filters, setFiltersState] = useState<Filters>(EMPTY_FILTERS)

  // Refy dla callbacków wywoływanych asynchronicznie (onNew trwa przez cały stream).
  const activeIdRef = useRef<string | null>(null)
  const filtersRef = useRef<Filters>(EMPTY_FILTERS)
  const abortRef = useRef<AbortController | null>(null)
  const loadedRef = useRef<Set<string>>(new Set())

  const setActiveId = useCallback((id: string | null) => {
    activeIdRef.current = id
    setActiveIdState(id)
  }, [])

  const setFilters = useCallback((f: Filters) => {
    filtersRef.current = f
    setFiltersState(f)
  }, [])

  const refreshThreads = useCallback(async () => {
    try {
      const [regular, archived] = await Promise.all([api.listThreads(false), api.listThreads(true)])
      setThreads(regular)
      setArchivedThreads(archived)
      setError(null)
    } catch (e) {
      setError(`Nie udało się pobrać listy rozmów: ${errorText(e)}`)
    } finally {
      setThreadsLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshThreads()
  }, [refreshThreads])

  const loadMessages = useCallback(async (id: string) => {
    setLoadingThreadId(id)
    try {
      const msgs = await api.getMessages(id)
      loadedRef.current.add(id)
      setMessagesByThread((prev) => ({ ...prev, [id]: msgs.map(fromServer) }))
    } catch (e) {
      setError(`Nie udało się wczytać rozmowy: ${errorText(e)}`)
    } finally {
      setLoadingThreadId((cur) => (cur === id ? null : cur))
    }
  }, [])

  const switchToThread = useCallback(
    (id: string) => {
      setActiveId(id)
      // Wątek z trwającą odpowiedzią ma aktualny stan lokalnie - nie nadpisuj go z serwera.
      if (!loadedRef.current.has(id) && runningThreadId !== id) void loadMessages(id)
    },
    [loadMessages, runningThreadId, setActiveId],
  )

  const newThread = useCallback(() => setActiveId(null), [setActiveId])

  const renameThread = useCallback(
    async (id: string, title: string) => {
      try {
        await api.updateThread(id, { title })
      } catch (e) {
        setError(`Nie udało się zmienić nazwy: ${errorText(e)}`)
      }
      await refreshThreads()
    },
    [refreshThreads],
  )

  const setArchived = useCallback(
    async (id: string, archived: boolean) => {
      try {
        await api.updateThread(id, { archived })
      } catch (e) {
        setError(`Nie udało się ${archived ? 'zarchiwizować' : 'przywrócić'} rozmowy: ${errorText(e)}`)
      }
      await refreshThreads()
    },
    [refreshThreads],
  )

  const deleteThread = useCallback(
    async (id: string) => {
      if (runningThreadId === id) abortRef.current?.abort()
      try {
        await api.deleteThread(id)
      } catch (e) {
        setError(`Nie udało się usunąć rozmowy: ${errorText(e)}`)
      }
      loadedRef.current.delete(id)
      setMessagesByThread((prev) => {
        const next = { ...prev }
        delete next[id]
        return next
      })
      if (activeIdRef.current === id) setActiveId(null)
      await refreshThreads()
    },
    [refreshThreads, runningThreadId, setActiveId],
  )

  const updateMessage = useCallback(
    (threadId: string, msgId: string, fn: (m: UiMessage) => UiMessage) => {
      setMessagesByThread((prev) => {
        const list = prev[threadId]
        if (!list) return prev
        return { ...prev, [threadId]: list.map((m) => (m.id === msgId ? fn(m) : m)) }
      })
    },
    [],
  )

  const onNew = useCallback(
    async (message: AppendMessage) => {
      const text = message.content
        .map((p) => (p.type === 'text' ? p.text : ''))
        .join('\n')
        .trim()
      if (!text) return

      let threadId = activeIdRef.current
      if (!threadId) {
        try {
          const t = await api.createThread()
          threadId = t.id
          loadedRef.current.add(t.id)
          setMessagesByThread((prev) => ({ ...prev, [t.id]: [] }))
          setThreads((prev) => [t, ...prev])
          setActiveId(t.id)
        } catch (e) {
          setError(`Nie udało się utworzyć rozmowy: ${errorText(e)}`)
          return
        }
      }

      const tid = threadId
      const userMsg: UiMessage = { id: newId(), role: 'user', content: text, sources: [], status: 'complete' }
      const asstId = newId()
      const asstMsg: UiMessage = {
        id: asstId,
        role: 'assistant',
        content: '',
        sources: [],
        stage: null,
        status: 'running',
      }
      setMessagesByThread((prev) => ({ ...prev, [tid]: [...(prev[tid] ?? []), userMsg, asstMsg] }))

      const ctrl = new AbortController()
      abortRef.current = ctrl
      setRunningThreadId(tid)
      const patch = (fn: (m: UiMessage) => UiMessage) => updateMessage(tid, asstId, fn)

      try {
        for await (const ev of api.chat(tid, text, filtersRef.current, ctrl.signal)) {
          switch (ev.type) {
            case 'status':
              patch((m) => ({ ...m, stage: ev.stage }))
              break
            case 'sources':
              patch((m) => ({ ...m, sources: ev.sources, appliedFilters: ev.applied_filters }))
              break
            case 'token':
              patch((m) => ({ ...m, content: m.content + ev.text }))
              break
            case 'done':
              patch((m) => ({ ...m, status: 'complete', stage: null, serverId: ev.message_id }))
              break
            case 'error':
              patch((m) => ({ ...m, status: 'error', error: ev.message, stage: ev.stage ?? m.stage }))
              break
          }
        }
        // Strumień zamknięty bez done/error: przerwany przez użytkownika albo zerwane połączenie.
        // (Parser SSE kończy się bez wyjątku po abort, więc sprawdzamy sygnał tutaj.)
        patch((m) =>
          m.status !== 'running'
            ? m
            : ctrl.signal.aborted
              ? { ...m, status: 'cancelled', stage: null }
              : { ...m, status: 'error', error: 'Połączenie zamknięte przed końcem odpowiedzi.' },
        )
      } catch (e) {
        if (ctrl.signal.aborted) {
          patch((m) => ({ ...m, status: 'cancelled', stage: null }))
        } else {
          patch((m) => ({ ...m, status: 'error', error: errorText(e) }))
        }
      } finally {
        if (abortRef.current === ctrl) abortRef.current = null
        setRunningThreadId(null)
        void refreshThreads() // tytuł wątku ustawia serwer po pierwszej wiadomości
      }
    },
    [refreshThreads, setActiveId, updateMessage],
  )

  const onCancel = useCallback(async () => {
    abortRef.current?.abort()
  }, [])

  const messages = useMemo(
    () => (activeId ? (messagesByThread[activeId] ?? []) : []),
    [activeId, messagesByThread],
  )

  const allThreads = useMemo(() => [...threads, ...archivedThreads], [threads, archivedThreads])
  const activeThread = allThreads.find((t) => t.id === activeId) ?? null

  return {
    // wątki
    threads,
    archivedThreads,
    threadsLoading,
    activeId,
    activeThread,
    switchToThread,
    newThread,
    renameThread,
    setArchived,
    deleteThread,
    refreshThreads,
    // wiadomości
    messages,
    isLoading: loadingThreadId !== null && loadingThreadId === activeId,
    isRunning: runningThreadId !== null && runningThreadId === activeId,
    // jedna odpowiedź naraz: blokuj wysyłanie, gdy stream trwa w innym wątku
    isSendDisabled: runningThreadId !== null,
    runningThreadId,
    onNew,
    onCancel,
    // filtry
    filters,
    setFilters,
    // błędy globalne
    error,
    clearError: () => setError(null),
  }
}

export type RagChat = ReturnType<typeof useRagChat>
