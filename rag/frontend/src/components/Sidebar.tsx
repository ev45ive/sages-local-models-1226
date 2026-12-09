// Lista wątków: nowy, przełączanie, zmiana nazwy, archiwizacja, usuwanie.
// Bez window.confirm: usuwanie wymaga drugiego kliknięcia („Na pewno?”).

import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { Health, Thread } from '../api/types'
import type { RagChat } from '../state/useRagChat'
import { threadTitle } from './labels'

function ThreadItem({
  thread,
  active,
  running,
  chat,
}: {
  thread: Thread
  active: boolean
  running: boolean
  chat: RagChat
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  useEffect(() => {
    if (!confirmDelete) return
    const t = setTimeout(() => setConfirmDelete(false), 3000)
    return () => clearTimeout(t)
  }, [confirmDelete])

  const save = () => {
    const title = draft.trim()
    setEditing(false)
    if (title && title !== thread.title) void chat.renameThread(thread.id, title)
  }

  if (editing) {
    return (
      <li className="px-2 py-1">
        <input
          autoFocus
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => {
            if (e.key === 'Enter') save()
            if (e.key === 'Escape') setEditing(false)
          }}
          className="w-full rounded border border-sky-400 px-2 py-1 text-sm outline-none"
          aria-label="Nowa nazwa rozmowy"
        />
      </li>
    )
  }

  return (
    <li
      className={`group flex items-center gap-1 rounded-lg px-2 py-1.5 text-sm ${
        active ? 'bg-slate-200 font-medium' : 'hover:bg-slate-100'
      }`}
    >
      <button
        type="button"
        onClick={() => chat.switchToThread(thread.id)}
        className="min-w-0 flex-1 truncate text-left"
        title={threadTitle(thread.title)}
      >
        {running && <span className="mr-1 inline-block h-2 w-2 animate-pulse rounded-full bg-sky-500" />}
        {threadTitle(thread.title)}
      </button>
      <div className={`flex shrink-0 gap-0.5 ${confirmDelete ? '' : 'opacity-0 group-hover:opacity-100'}`}>
        {!confirmDelete && (
          <>
            <IconButton
              label="Zmień nazwę"
              onClick={() => {
                setDraft(thread.title ?? '')
                setEditing(true)
              }}
            >
              ✎
            </IconButton>
            <IconButton
              label={thread.archived ? 'Przywróć' : 'Archiwizuj'}
              onClick={() => void chat.setArchived(thread.id, !thread.archived)}
            >
              {thread.archived ? '↺' : '⤓'}
            </IconButton>
          </>
        )}
        <IconButton
          label={confirmDelete ? 'Kliknij ponownie, aby usunąć' : 'Usuń'}
          danger={confirmDelete}
          onClick={() => {
            if (confirmDelete) void chat.deleteThread(thread.id)
            else setConfirmDelete(true)
          }}
        >
          {confirmDelete ? 'Na pewno?' : '🗑'}
        </IconButton>
      </div>
    </li>
  )
}

function IconButton({
  label,
  onClick,
  danger,
  children,
}: {
  label: string
  onClick: () => void
  danger?: boolean
  children: ReactNode
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      className={`rounded px-1.5 text-xs ${
        danger ? 'bg-red-600 text-white hover:bg-red-700' : 'text-slate-500 hover:bg-slate-300 hover:text-slate-800'
      }`}
    >
      {children}
    </button>
  )
}

function HealthBadge() {
  const [health, setHealth] = useState<Health | null>(null)
  const [down, setDown] = useState(false)

  useEffect(() => {
    let alive = true
    const check = () =>
      api
        .health()
        .then((h) => alive && (setHealth(h), setDown(false)))
        .catch(() => alive && setDown(true))
    void check()
    const t = setInterval(check, 30_000)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [])

  const [color, text] = down
    ? ['bg-red-500', 'API niedostępne']
    : !health
      ? ['bg-slate-300', 'Sprawdzam API…']
      : health.status === 'ok'
        ? ['bg-emerald-500', 'Wszystko działa']
        : ['bg-amber-500', `Problem: ${[!health.db && 'baza', !health.ollama && 'Ollama'].filter(Boolean).join(', ')}`]

  return (
    <div className="flex items-center gap-2 px-3 py-2 text-xs text-slate-500">
      <span className={`h-2 w-2 rounded-full ${color}`} />
      {text}
    </div>
  )
}

export function Sidebar({ chat }: { chat: RagChat }) {
  const [showArchived, setShowArchived] = useState(false)

  return (
    <aside className="flex w-72 shrink-0 flex-col border-r border-slate-200 bg-slate-50">
      <div className="p-3">
        <h1 className="mb-3 px-1 text-lg font-semibold">Asystent RAG</h1>
        <button
          type="button"
          onClick={chat.newThread}
          className={`w-full rounded-lg border px-3 py-2 text-sm font-medium ${
            chat.activeId === null
              ? 'border-sky-500 bg-sky-50 text-sky-800'
              : 'border-slate-300 bg-white hover:bg-slate-100'
          }`}
        >
          + Nowa rozmowa
        </button>
      </div>

      <nav className="min-h-0 flex-1 overflow-y-auto px-2" aria-label="Rozmowy">
        {chat.threadsLoading && <p className="px-2 text-sm text-slate-400">Wczytywanie…</p>}
        {!chat.threadsLoading && chat.threads.length === 0 && (
          <p className="px-2 text-sm text-slate-400">Brak rozmów.</p>
        )}
        <ul className="flex flex-col gap-0.5">
          {chat.threads.map((t) => (
            <ThreadItem
              key={t.id}
              thread={t}
              active={t.id === chat.activeId}
              running={t.id === chat.runningThreadId}
              chat={chat}
            />
          ))}
        </ul>

        {chat.archivedThreads.length > 0 && (
          <div className="mt-4">
            <button
              type="button"
              onClick={() => setShowArchived((v) => !v)}
              className="px-2 text-xs font-semibold uppercase tracking-wide text-slate-500 hover:text-slate-800"
            >
              {showArchived ? '▾' : '▸'} Archiwum ({chat.archivedThreads.length})
            </button>
            {showArchived && (
              <ul className="mt-1 flex flex-col gap-0.5 opacity-80">
                {chat.archivedThreads.map((t) => (
                  <ThreadItem key={t.id} thread={t} active={t.id === chat.activeId} running={false} chat={chat} />
                ))}
              </ul>
            )}
          </div>
        )}
      </nav>

      <HealthBadge />
    </aside>
  )
}
