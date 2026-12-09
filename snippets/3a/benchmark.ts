const model = 'qwen2.5:1.5b';

async function request(id: number) {
  const start = performance.now();

  const response = await fetch(
    'http://localhost:11434/api/chat',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        model,
        messages: [{
          role: 'user',
          content: `
            Wyjaśnij w około 100 słowach,
            czym jest sztuczna inteligencja.
            Id zapytania: ${id}
          `,
        }],
        stream: false,
        options: {
          num_ctx: 4096,
          num_predict: 150,
          temperature: 0,
        }
      }),
    }
  );

  if (!response.ok) {
    throw new Error(await response.text());
  }

  const r = await response.json();

  return {
    id,
    latencyMs: Math.round(
      performance.now() - start
    ),
    tokens: r.eval_count,
    tps: Math.round(
      r.eval_count / r.eval_duration * 1e9
    ),
  };
}

// Warm-up – wykluczamy ładowanie wag
await request(0);

for (const concurrency of [1, 2, 4, 8]) {
  const start = performance.now();

  const results = await Promise.all(
    Array.from(
      { length: concurrency },
      (_, i) => request(i + 1)
    )
  );

  const elapsed =
    (performance.now() - start) / 1000;

  const tokens = results.reduce(
    (sum, r) => sum + r.tokens, 0
  );

  console.table(results);

  console.log({
    concurrency,
    elapsedSeconds: elapsed,
    totalTPS: tokens / elapsed,
  });
}
