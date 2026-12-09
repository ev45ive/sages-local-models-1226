import { ComposerPrimitive, ThreadPrimitive } from '@assistant-ui/react'
import type { MessageCustom, RagChat } from '../state/useRagChat'
import { FiltersBar } from './FiltersBar'
import { threadTitle } from './labels'
import { AssistantMessage, UserMessage } from './Messages'

const EXAMPLES = [
  'Czym RAG różni się od fine-tuningu?',
  'Jak połączyć wyszukiwanie wektorowe i pełnotekstowe?',
  'Ile pamięci zajmują wagi modelu 7B?',
]

function EmptyState({ loading }: { loading: boolean }) {
  if (loading) return <div className="m-auto text-sm text-slate-400">Wczytywanie rozmowy…</div>
  return (
    <div className="m-auto max-w-md text-center">
      <h2 className="mb-2 text-xl font-semibold">O co chcesz zapytać dokumenty?</h2>
      <p className="mb-4 text-sm text-slate-500">
        Odpowiedzi powstają na podstawie zaindeksowanych PDF-ów; odnośniki [n] prowadzą do źródeł.
      </p>
      <div className="flex flex-col gap-2">
        {EXAMPLES.map((q) => (
          <ThreadPrimitive.Suggestion
            key={q}
            prompt={q}
            send
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-sm hover:bg-slate-100"
          >
            {q}
          </ThreadPrimitive.Suggestion>
        ))}
      </div>
    </div>
  )
}

function Composer({ chat }: { chat: RagChat }) {
  return (
    <div className="border-t border-slate-200 bg-white px-4 py-3">
      <div className="mx-auto flex max-w-3xl flex-col gap-2">
        <FiltersBar filters={chat.filters} onChange={chat.setFilters} disabled={chat.isRunning} />
        <ComposerPrimitive.Root className="flex items-end gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 focus-within:border-sky-500">
          <ComposerPrimitive.Input
            autoFocus
            rows={1}
            placeholder={
              chat.isSendDisabled && !chat.isRunning
                ? 'Trwa odpowiedź w innej rozmowie…'
                : 'Zadaj pytanie (Enter wysyła, Shift+Enter nowa linia)'
            }
            className="max-h-40 min-h-[1.5rem] flex-1 resize-none bg-transparent py-1 text-sm outline-none"
          />
          {chat.isRunning ? (
            <ComposerPrimitive.Cancel className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700">
              ■ Stop
            </ComposerPrimitive.Cancel>
          ) : (
            <ComposerPrimitive.Send className="rounded-lg bg-sky-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-40">
              Wyślij
            </ComposerPrimitive.Send>
          )}
        </ComposerPrimitive.Root>
      </div>
    </div>
  )
}

export function ChatThread({ chat }: { chat: RagChat }) {
  return (
    <ThreadPrimitive.Root className="flex h-full min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <h2 className="truncate text-sm font-medium">
          {chat.activeId ? threadTitle(chat.activeThread?.title) : 'Nowa rozmowa'}
        </h2>
        {chat.activeThread?.archived && (
          <span className="rounded-full bg-slate-200 px-2 text-xs text-slate-600">archiwum</span>
        )}
      </header>

      {chat.error && (
        <div className="flex items-start gap-2 border-b border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          <span className="flex-1">{chat.error}</span>
          <button type="button" onClick={chat.clearError} className="text-red-500 hover:text-red-800" aria-label="Zamknij">
            ✕
          </button>
        </div>
      )}

      <ThreadPrimitive.Viewport className="flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-4">
        <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col">
          {chat.messages.length === 0 ? (
            <EmptyState loading={chat.isLoading} />
          ) : (
            <ThreadPrimitive.Messages>
              {({ message }) =>
                message.role === 'user' ? (
                  <UserMessage />
                ) : (
                  <AssistantMessage
                    custom={message.metadata.custom as MessageCustom | undefined}
                    hasText={message.content.some((p) => p.type === 'text' && p.text.length > 0)}
                  />
                )
              }
            </ThreadPrimitive.Messages>
          )}
        </div>
      </ThreadPrimitive.Viewport>

      <Composer chat={chat} />
    </ThreadPrimitive.Root>
  )
}
