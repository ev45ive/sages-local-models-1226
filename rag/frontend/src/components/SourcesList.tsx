import { useEffect, useRef, useState } from 'react'
import type { Filters, Source } from '../api/types'

const SNIPPET_PREVIEW = 220

function SourceItem({ source, active, onSelect }: { source: Source; active: boolean; onSelect: () => void }) {
  const [userOpen, setUserOpen] = useState(false)
  const ref = useRef<HTMLLIElement>(null)
  // Źródło wskazane odnośnikiem [n] jest zawsze rozwinięte.
  const open = userOpen || active

  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [active])

  const long = source.snippet.length > SNIPPET_PREVIEW
  const shown = open || !long ? source.snippet : source.snippet.slice(0, SNIPPET_PREVIEW) + '…'

  return (
    <li
      ref={ref}
      id={`src-${source.chunk_id}`}
      className={`rounded-lg border px-3 py-2 text-sm transition-colors ${
        active ? 'border-sky-400 bg-sky-50' : 'border-slate-200 bg-white'
      }`}
    >
      <button type="button" onClick={onSelect} className="flex w-full items-baseline gap-2 text-left">
        <span className="shrink-0 rounded bg-slate-800 px-1.5 text-xs font-bold text-white">{source.n}</span>
        <span className="truncate font-medium" title={source.source}>
          {source.title || source.filename}
        </span>
        <span className="shrink-0 text-slate-500">str. {source.page}</span>
        {source.category && (
          <span className="shrink-0 rounded-full bg-slate-100 px-2 text-xs text-slate-600">{source.category}</span>
        )}
        {source.score !== null && (
          <span className="ml-auto shrink-0 text-xs text-slate-400" title="Wynik trafności">
            {source.score.toFixed(3)}
          </span>
        )}
      </button>
      <p className="mt-1 whitespace-pre-wrap text-slate-600">{shown}</p>
      {long && (
        <button
          type="button"
          onClick={() => {
            if (open && active) onSelect() // zwinięcie aktywnego = odznaczenie
            setUserOpen(!open)
          }}
          className="mt-1 text-xs font-medium text-sky-700 hover:underline"
        >
          {open ? 'Zwiń' : 'Pokaż cały fragment'}
        </button>
      )}
    </li>
  )
}

export function AppliedFilters({ filters }: { filters?: Filters }) {
  if (!filters || (filters.sources.length === 0 && filters.categories.length === 0)) return null
  return (
    <div className="flex flex-wrap items-center gap-1 text-xs text-slate-500">
      <span>Wyszukano z filtrem:</span>
      {filters.categories.map((c) => (
        <span key={`c-${c}`} className="rounded-full bg-amber-100 px-2 text-amber-800">
          kategoria: {c}
        </span>
      ))}
      {filters.sources.map((s) => (
        <span key={`s-${s}`} className="rounded-full bg-amber-100 px-2 text-amber-800">
          dokument: {s}
        </span>
      ))}
    </div>
  )
}

export function SourcesList({
  sources,
  active,
  onSelect,
}: {
  sources: Source[]
  active: number | null
  onSelect: (n: number) => void
}) {
  if (sources.length === 0) return null
  return (
    <div className="mt-3">
      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Źródła ({sources.length})
      </h4>
      <ol className="flex flex-col gap-1.5">
        {sources.map((s) => (
          <SourceItem key={s.chunk_id} source={s} active={active === s.n} onSelect={() => onSelect(s.n)} />
        ))}
      </ol>
    </div>
  )
}
