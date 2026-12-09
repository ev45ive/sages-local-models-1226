// Filtry nad polem wiadomości: multi-select kategorii i dokumentów z GET /api/documents/facets.

import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Facets, Filters } from '../api/types'

interface Option {
  value: string
  label: string
  hint?: string
}

function MultiSelect({
  label,
  options,
  selected,
  onChange,
  disabled,
}: {
  label: string
  options: Option[]
  selected: string[]
  onChange: (values: string[]) => void
  disabled?: boolean
}) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const toggle = (v: string) =>
    onChange(selected.includes(v) ? selected.filter((x) => x !== v) : [...selected, v])

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        disabled={disabled || options.length === 0}
        onClick={() => setOpen((o) => !o)}
        className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors disabled:opacity-50 ${
          selected.length > 0
            ? 'border-amber-400 bg-amber-50 text-amber-800'
            : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-100'
        }`}
        aria-expanded={open}
      >
        {label}
        {selected.length > 0 ? `: ${selected.length}` : ''} ▾
      </button>
      {open && (
        <div className="absolute bottom-full left-0 z-20 mb-1 max-h-64 w-72 overflow-auto rounded-lg border border-slate-200 bg-white p-1 shadow-lg">
          {options.map((o) => (
            <label
              key={o.value}
              className="flex cursor-pointer items-start gap-2 rounded px-2 py-1.5 text-sm hover:bg-slate-100"
            >
              <input
                type="checkbox"
                className="mt-0.5"
                checked={selected.includes(o.value)}
                onChange={() => toggle(o.value)}
              />
              <span className="min-w-0">
                <span className="block truncate">{o.label}</span>
                {o.hint && <span className="block truncate text-xs text-slate-400">{o.hint}</span>}
              </span>
            </label>
          ))}
          {selected.length > 0 && (
            <button
              type="button"
              onClick={() => onChange([])}
              className="mt-1 w-full rounded px-2 py-1 text-left text-xs text-sky-700 hover:bg-slate-100"
            >
              Wyczyść
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function FiltersBar({
  filters,
  onChange,
  disabled,
}: {
  filters: Filters
  onChange: (f: Filters) => void
  disabled?: boolean
}) {
  const [facets, setFacets] = useState<Facets | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .facets()
      .then(setFacets)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  if (error) return <div className="text-xs text-slate-400">Filtry niedostępne: {error}</div>
  if (!facets) return <div className="text-xs text-slate-400">Wczytywanie filtrów…</div>

  const active = filters.sources.length + filters.categories.length > 0

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs text-slate-500">Szukaj w:</span>
      <MultiSelect
        label="Kategorie"
        disabled={disabled}
        options={facets.categories.map((c) => ({ value: c, label: c }))}
        selected={filters.categories}
        onChange={(categories) => onChange({ ...filters, categories })}
      />
      <MultiSelect
        label="Dokumenty"
        disabled={disabled}
        options={facets.sources.map((s) => ({
          value: s.source,
          label: s.title || s.filename,
          hint: s.category ? `${s.source} · ${s.category}` : s.source,
        }))}
        selected={filters.sources}
        onChange={(sources) => onChange({ ...filters, sources })}
      />
      {!active && <span className="text-xs text-slate-400">wszystkie dokumenty</span>}
      {active && (
        <button
          type="button"
          onClick={() => onChange({ sources: [], categories: [] })}
          className="text-xs text-sky-700 hover:underline"
        >
          usuń filtry
        </button>
      )}
    </div>
  )
}
