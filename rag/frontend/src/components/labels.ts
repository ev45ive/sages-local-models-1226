import type { Stage } from '../api/types'

export const STAGE_LABELS: Record<Stage, string> = {
  condense: 'Analizuję pytanie w kontekście rozmowy…',
  self_query: 'Rozpoznaję filtry w pytaniu…',
  retrieve: 'Szukam w dokumentach…',
  rerank: 'Oceniam trafność fragmentów…',
  generate: 'Piszę odpowiedź…',
}

export function threadTitle(title: string | null | undefined): string {
  return title?.trim() || 'Nowa rozmowa'
}
