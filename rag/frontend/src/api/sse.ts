// Parser Server-Sent Events dla odpowiedzi fetch (POST), bo EventSource obsługuje tylko GET.
// Zgodny z https://html.spec.whatwg.org/multipage/server-sent-events.html#event-stream-interpretation
// w zakresie, którego używa API: event, data (także wieloliniowe), id, komentarze (": ping").

export interface SseMessage {
  event: string // domyślnie "message"
  data: string
  id?: string
}

export async function* parseSse(
  body: ReadableStream<Uint8Array>,
  signal?: AbortSignal,
): AsyncGenerator<SseMessage, void, undefined> {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8')
  const onAbort = () => {
    reader.cancel().catch(() => {})
  }
  signal?.addEventListener('abort', onAbort, { once: true })

  let buffer = ''
  let event = ''
  let data: string[] = []
  let id: string | undefined

  const dispatch = (): SseMessage | null => {
    if (data.length === 0) {
      event = ''
      return null
    }
    const msg: SseMessage = { event: event || 'message', data: data.join('\n'), id }
    event = ''
    data = []
    return msg
  }

  try {
    while (true) {
      if (signal?.aborted) return
      const { value, done } = await reader.read()
      if (done) {
        buffer += decoder.decode()
        break
      }
      buffer += decoder.decode(value, { stream: true })

      // Linie kończą się \n, \r\n albo \r.
      let match: RegExpExecArray | null
      const lineEnd = /\r\n|\r|\n/g
      let consumed = 0
      while ((match = lineEnd.exec(buffer)) !== null) {
        // "\r" na samym końcu bufora może być połową "\r\n" - poczekaj na resztę.
        if (match[0] === '\r' && match.index === buffer.length - 1) break
        const line = buffer.slice(consumed, match.index)
        consumed = match.index + match[0].length

        if (line === '') {
          const msg = dispatch()
          if (msg) yield msg
          continue
        }
        if (line.startsWith(':')) continue // komentarz, np. ": ping"

        const colon = line.indexOf(':')
        const field = colon === -1 ? line : line.slice(0, colon)
        let val = colon === -1 ? '' : line.slice(colon + 1)
        if (val.startsWith(' ')) val = val.slice(1)

        if (field === 'event') event = val
        else if (field === 'data') data.push(val)
        else if (field === 'id') id = val
        // "retry" i nieznane pola ignorujemy
      }
      buffer = buffer.slice(consumed)
    }
    // Strumień zamknięty bez pustej linii na końcu - wyślij to, co zebrane.
    if (buffer) {
      if (buffer.startsWith('data:')) data.push(buffer.slice(5).replace(/^ /, ''))
    }
    const last = dispatch()
    if (last) yield last
  } finally {
    signal?.removeEventListener('abort', onAbort)
    reader.releaseLock()
  }
}
