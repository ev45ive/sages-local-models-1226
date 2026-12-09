// Odnośniki [n] w tekście odpowiedzi -> klikalne, podświetlają źródło o numerze n.

import { createContext, type ReactNode } from 'react'

export interface CitationCtx {
  available: Set<number>
  active: number | null
  onCite: (n: number) => void
}

export const CitationContext = createContext<CitationCtx>({
  available: new Set(),
  active: null,
  onCite: () => {},
})

// [1], [2], a także [1, 3] i [1][2]
const CITE = /\[(\d+(?:\s*,\s*\d+)*)\]/g

export function renderWithCitations(text: string, ctx: CitationCtx): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let key = 0
  for (const match of text.matchAll(CITE)) {
    const idx = match.index ?? 0
    if (idx > last) out.push(text.slice(last, idx))
    const nums = match[1].split(',').map((s) => Number(s.trim()))
    out.push(
      <span key={`c${key++}`} className="whitespace-nowrap">
        [
        {nums.map((n, i) => (
          <span key={n}>
            {i > 0 && ', '}
            {ctx.available.has(n) ? (
              <button
                type="button"
                onClick={() => ctx.onCite(n)}
                className={`rounded px-0.5 font-semibold text-sky-700 underline decoration-dotted underline-offset-2 hover:bg-sky-100 ${
                  ctx.active === n ? 'bg-sky-200' : ''
                }`}
                title={`Pokaż źródło ${n}`}
              >
                {n}
              </button>
            ) : (
              <span className="text-slate-400" title="Brak takiego źródła">
                {n}
              </span>
            )}
          </span>
        ))}
        ]
      </span>,
    )
    last = idx + match[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}
