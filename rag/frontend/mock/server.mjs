// Mock API RAG zgodny z docs/rag-api-contract.md - do pracy nad frontendem bez backendu.
// Czysty Node (bez zależności), dane w pamięci.
//
//   npm run mock                    # port 8000
//   MOCK_PORT=8010 npm run mock     # inny port (wtedy: VITE_API_TARGET=http://127.0.0.1:8010 npm run dev)
//
// Specjalne wiadomości: zawiera "błąd" -> zdarzenie error; zawiera "nic" -> brak źródeł.

import { randomUUID } from 'node:crypto'
import { createServer } from 'node:http'

const PORT = Number(process.env.MOCK_PORT || 8000)
const TOKEN_DELAY_MS = Number(process.env.MOCK_TOKEN_DELAY_MS || 35)
const STAGE_DELAY_MS = Number(process.env.MOCK_STAGE_DELAY_MS || 400)

const CORPUS = [
  {
    chunk_id: 101,
    document_id: '11111111-1111-4111-8111-111111111111',
    source: 'szkolenie/slajdy.pdf',
    filename: 'slajdy.pdf',
    category: 'szkolenie',
    title: 'Lokalny i hybrydowy asystent AI - Slidev',
    page: 229,
    snippet:
      'Jak połączyć dwa rankingi? Cosine similarity i ts_rank_cd mają różne skale, więc nie da się ich po prostu dodać. ' +
      'Reciprocal Rank Fusion (RRF) korzysta tylko z pozycji w rankingu: RRF(d) = Σ 1 / (k + rank_r(d)). ' +
      'k tłumi przewagę pierwszych miejsc, często k = 60.',
  },
  {
    chunk_id: 102,
    document_id: '11111111-1111-4111-8111-111111111111',
    source: 'szkolenie/slajdy.pdf',
    filename: 'slajdy.pdf',
    category: 'szkolenie',
    title: 'Lokalny i hybrydowy asystent AI - Slidev',
    page: 231,
    snippet:
      'Reranking: bi-encoder (embedding) zamienia pytanie i fragment na wektory osobno. Cross-encoder (reranker) dostaje parę ' +
      'pytanie + fragment i ocenia, czy fragment odpowiada na pytanie. Dokładniej, ale trzeba go uruchomić dla każdej pary.',
  },
  {
    chunk_id: 103,
    document_id: '11111111-1111-4111-8111-111111111111',
    source: 'szkolenie/slajdy.pdf',
    filename: 'slajdy.pdf',
    category: 'szkolenie',
    title: 'Lokalny i hybrydowy asystent AI - Slidev',
    page: 195,
    snippet: 'RAG to nie fine-tuning. RAG zmienia informacje w bieżącym kontekście, fine-tuning zmienia parametry modelu.',
  },
  {
    chunk_id: 201,
    document_id: '22222222-2222-4222-8222-222222222222',
    source: 'cennik.pdf',
    filename: 'cennik.pdf',
    category: null,
    title: null,
    page: 1,
    snippet: 'Cena biletu miesięcznego wynosi teraz 120 zł.',
  },
]

/** @type {Map<string, {id:string,title:string|null,archived:boolean,created_at:string,updated_at:string}>} */
const threads = new Map()
/** @type {Map<string, Array<{id:string,role:'user'|'assistant',content:string,sources:any[]}>>} */
const messages = new Map()

function seed() {
  const id = randomUUID()
  const now = new Date(Date.now() - 3600_000).toISOString()
  threads.set(id, { id, title: 'Przykład: RRF', archived: false, created_at: now, updated_at: now })
  messages.set(id, [
    { id: randomUUID(), role: 'user', content: 'Jak działa RRF?', sources: [] },
    {
      id: randomUUID(),
      role: 'assistant',
      content: 'RRF łączy rankingi wyłącznie na podstawie pozycji, nie wyników [1]. Stała k = 60 tłumi przewagę pierwszych miejsc [1].',
      sources: [{ n: 1, score: 0.031, ...CORPUS[0] }],
    },
  ])
}
seed()

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

function send(res, status, body) {
  if (status === 204) {
    res.writeHead(204).end()
    return
  }
  const json = JSON.stringify(body)
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' }).end(json)
}

async function readJson(req) {
  const chunks = []
  for await (const c of req) chunks.push(c)
  if (chunks.length === 0) return {}
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'))
  } catch {
    return null
  }
}

function pickSources(message, filters) {
  if (/\bnic\b/i.test(message)) return []
  const f = filters ?? { sources: [], categories: [] }
  const pool = CORPUS.filter(
    (c) =>
      (!f.sources?.length || f.sources.includes(c.source)) &&
      (!f.categories?.length || f.categories.includes(c.category)),
  )
  const words = message.toLowerCase().split(/\W+/u).filter((w) => w.length > 3)
  const scored = pool
    .map((c) => ({ c, s: words.filter((w) => c.snippet.toLowerCase().includes(w)).length }))
    .sort((a, b) => b.s - a.s)
  return scored.slice(0, 3).map(({ c }, i) => ({ n: i + 1, score: Number((0.9 - i * 0.15).toFixed(3)), ...c }))
}

function answerFor(sources) {
  if (sources.length === 0) {
    return 'Nie znalazłem tej informacji w dostępnych dokumentach. Spróbuj inaczej sformułować pytanie albo zmienić filtry.'
  }
  const parts = sources.map((s) => `${s.snippet.split('. ')[0].trim()} [${s.n}].`)
  return `Na podstawie dokumentów:\n\n${parts.join('\n')}\n\nNajważniejsze jest źródło [1]; szczegóły w pozostałych [${sources.length > 1 ? '2' : '1'}].`
}

function sse(res, event) {
  res.write(`event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`)
}

async function chat(req, res, thread, body) {
  const message = typeof body?.message === 'string' ? body.message.trim() : ''
  if (!message) return send(res, 422, { detail: 'Wiadomość nie może być pusta.' })
  const filters = {
    sources: Array.isArray(body.filters?.sources) ? body.filters.sources : [],
    categories: Array.isArray(body.filters?.categories) ? body.filters.categories : [],
  }

  const history = messages.get(thread.id) ?? []
  if (!thread.title) thread.title = message.slice(0, 60)
  thread.updated_at = new Date().toISOString()

  res.writeHead(200, {
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache',
    Connection: 'keep-alive',
    'X-Accel-Buffering': 'no',
  })
  let closed = false
  res.on('close', () => {
    closed = true
  })
  const ping = setInterval(() => !closed && res.write(': ping\n\n'), 15_000)

  try {
    if (history.length > 0) {
      sse(res, { type: 'status', stage: 'condense' })
      await sleep(STAGE_DELAY_MS)
    }
    sse(res, { type: 'status', stage: 'self_query' })
    await sleep(STAGE_DELAY_MS)
    if (closed) return
    sse(res, { type: 'status', stage: 'retrieve' })
    await sleep(STAGE_DELAY_MS)
    if (/błąd/i.test(message)) {
      sse(res, { type: 'error', message: 'Symulowany błąd wyszukiwania (mock).', stage: 'retrieve' })
      return
    }
    const sources = pickSources(message, filters)
    sse(res, { type: 'sources', sources, applied_filters: filters })
    sse(res, { type: 'status', stage: 'generate' })

    const answer = answerFor(sources)
    const tokens = answer.match(/\S+\s*|\s+/g) ?? []
    let text = ''
    for (const t of tokens) {
      if (closed) return // klient przerwał: nie zapisujemy odpowiedzi
      await sleep(TOKEN_DELAY_MS)
      text += t
      sse(res, { type: 'token', text: t })
    }
    const msgId = `run-${randomUUID()}`
    messages.set(thread.id, [
      ...history,
      { id: randomUUID(), role: 'user', content: message, sources: [] },
      { id: msgId, role: 'assistant', content: text, sources },
    ])
    thread.updated_at = new Date().toISOString()
    sse(res, { type: 'done', message_id: msgId })
  } finally {
    clearInterval(ping)
    if (!closed) res.end()
  }
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', `http://${req.headers.host}`)
  const path = url.pathname
  const method = req.method ?? 'GET'
  console.log(method, path + url.search)

  try {
    if (method === 'GET' && path === '/api/health') return send(res, 200, { status: 'ok', db: true, ollama: true })

    if (method === 'GET' && path === '/api/documents/facets') {
      const seen = new Map()
      for (const c of CORPUS) seen.set(c.source, { source: c.source, filename: c.filename, category: c.category, title: c.title })
      const categories = [...new Set(CORPUS.map((c) => c.category).filter(Boolean))]
      return send(res, 200, { sources: [...seen.values()], categories })
    }

    if (path === '/api/threads') {
      if (method === 'GET') {
        const archived = url.searchParams.get('archived') === 'true'
        const list = [...threads.values()]
          .filter((t) => t.archived === archived)
          .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
        return send(res, 200, list)
      }
      if (method === 'POST') {
        const body = (await readJson(req)) ?? {}
        if (body.id && threads.has(body.id)) return send(res, 200, threads.get(body.id))
        const now = new Date().toISOString()
        const t = { id: body.id ?? randomUUID(), title: body.title ?? null, archived: false, created_at: now, updated_at: now }
        threads.set(t.id, t)
        messages.set(t.id, [])
        return send(res, 201, t)
      }
    }

    const m = path.match(/^\/api\/threads\/([^/]+)(\/messages|\/chat)?$/)
    if (m) {
      const thread = threads.get(decodeURIComponent(m[1]))
      if (!thread) return send(res, 404, { detail: 'Wątek nie istnieje.' })
      const sub = m[2]
      if (!sub && method === 'GET') return send(res, 200, thread)
      if (!sub && method === 'PATCH') {
        const body = await readJson(req)
        if (body === null) return send(res, 422, { detail: 'Niepoprawny JSON.' })
        if (typeof body.title === 'string') thread.title = body.title
        if (typeof body.archived === 'boolean') thread.archived = body.archived
        thread.updated_at = new Date().toISOString()
        return send(res, 200, thread)
      }
      if (!sub && method === 'DELETE') {
        threads.delete(thread.id)
        messages.delete(thread.id)
        return send(res, 204)
      }
      if (sub === '/messages' && method === 'GET') return send(res, 200, messages.get(thread.id) ?? [])
      if (sub === '/chat' && method === 'POST') {
        const body = await readJson(req)
        if (body === null) return send(res, 422, { detail: 'Niepoprawny JSON.' })
        return await chat(req, res, thread, body)
      }
    }

    send(res, 404, { detail: 'Not Found' })
  } catch (e) {
    console.error(e)
    if (!res.headersSent) send(res, 500, { detail: String(e) })
    else res.end()
  }
})

server.listen(PORT, '127.0.0.1', () => {
  console.log(`Mock API RAG: http://127.0.0.1:${PORT}/api (MOCK_PORT zmienia port)`)
})
