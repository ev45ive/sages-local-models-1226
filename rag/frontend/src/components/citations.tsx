// Komponent Text dla odpowiedzi asystenta: tekst z klikalnymi odnośnikami [n].

import type { TextMessagePartProps } from '@assistant-ui/react'
import { useContext } from 'react'
import { CitationContext, renderWithCitations } from './citation-context'

/** Komponent Text dla MessagePrimitive.Parts: zwykły tekst + klikalne [n]. */
export function CitedText({ text }: TextMessagePartProps) {
  const ctx = useContext(CitationContext)
  return <p className="whitespace-pre-wrap leading-relaxed">{renderWithCitations(text, ctx)}</p>
}
