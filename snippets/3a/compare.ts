const models = [
  'qwen2.5:1.5b',
  'qwen2.5:7b',
  'qwen2.5:14b',
];

const prompt = `
Zanonimizuj poniższą wiadomość.
Zachowaj informacje potrzebne do opisania sprawy.
Zastąp dane osobowe odpowiednimi znacznikami.

Jan Testowy, PESEL 00000000000,
mieszka przy ulicy Testowej 12.
Zalega ze spłatą 3200 PLN.
`;

for (const model of models) {
  const response = await fetch(
    'http://localhost:11434/api/chat',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        model,
        messages: [
          { role: 'user', content: prompt }
        ],
        stream: false,
        options: {
          temperature: 0,
          num_ctx: 4096,
          num_predict: 256,
        },
        keep_alive: 0,
      }),
    }
  );

  if (!response.ok) {
    throw new Error(await response.text());
  }

  const r = await response.json();

  console.log({
    model,
    answer: r.message.content,
    totalMs: r.total_duration / 1e6,
    loadMs: r.load_duration / 1e6,
    tokensPerSecond:
      r.eval_count / r.eval_duration * 1e9,
  });
}
