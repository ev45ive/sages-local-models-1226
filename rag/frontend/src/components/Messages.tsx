import { MessagePrimitive, type TextMessagePartProps } from '@assistant-ui/react'
import { useMemo, useState } from 'react'
import type { MessageCustom } from '../state/useRagChat'
import { CitationContext } from './citation-context'
import { CitedText } from './citations'
import { STAGE_LABELS } from './labels'
import { AppliedFilters, SourcesList } from './SourcesList'

function PlainText({ text }: TextMessagePartProps) {
  return <p className="whitespace-pre-wrap">{text}</p>
}

export function UserMessage() {
  return (
    <MessagePrimitive.Root className="flex justify-end py-2">
      <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-sky-600 px-4 py-2 text-white">
        <MessagePrimitive.Parts components={{ Text: PlainText }} />
      </div>
    </MessagePrimitive.Root>
  )
}

function Spinner() {
  return (
    <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-sky-600 border-t-transparent" />
  )
}

export function AssistantMessage({ custom, hasText }: { custom: MessageCustom | undefined; hasText: boolean }) {
  const [active, setActive] = useState<number | null>(null)
  const sources = useMemo(() => custom?.sources ?? [], [custom?.sources])
  const ctx = useMemo(
    () => ({
      available: new Set(sources.map((s) => s.n)),
      active,
      onCite: (n: number) => setActive((cur) => (cur === n ? null : n)),
    }),
    [sources, active],
  )

  const running = custom?.uiStatus === 'running'
  const stage = custom?.stage

  return (
    <MessagePrimitive.Root className="py-2">
      <div className="max-w-[90%] rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-3 shadow-sm">
        {running && stage && (
          <div className="mb-2 flex items-center gap-2 text-sm text-slate-500" role="status">
            <Spinner />
            {STAGE_LABELS[stage]}
          </div>
        )}
        {running && !stage && !hasText && (
          <div className="mb-2 flex items-center gap-2 text-sm text-slate-500" role="status">
            <Spinner />
            Łączę z serwerem…
          </div>
        )}

        <CitationContext.Provider value={ctx}>
          <MessagePrimitive.Parts components={{ Text: CitedText }} />
        </CitationContext.Provider>

        {custom?.uiStatus === 'error' && (
          <div className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            Błąd: {custom.error ?? 'nieznany błąd'}
          </div>
        )}
        {custom?.uiStatus === 'cancelled' && (
          <div className="mt-2 text-sm italic text-slate-400">Przerwano generowanie.</div>
        )}
        {custom?.uiStatus === 'complete' && !hasText && (
          <div className="text-sm italic text-slate-400">(pusta odpowiedź)</div>
        )}

        <div className="mt-2">
          <AppliedFilters filters={custom?.appliedFilters} />
        </div>
        <SourcesList sources={sources} active={active} onSelect={(n) => setActive((cur) => (cur === n ? null : n))} />
      </div>
    </MessagePrimitive.Root>
  )
}
