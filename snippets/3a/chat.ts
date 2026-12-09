const baseURL =
  process.env.LLM_URL ??
  'http://localhost:11434/v1';

const model =
  process.env.LLM_MODEL ??
  'qwen2.5:1.5b';

async function chat(prompt: string) {
  const response = await fetch(
    `${baseURL}/chat/completions`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: 'Bearer local',
      },
      body: JSON.stringify({
        model,
        messages: [
          { role: 'user', content: prompt }
        ],
        temperature: 0,
        max_tokens: 256,
        stream: false,
      }),
    }
  );

  if (!response.ok) {
    throw new Error(await response.text());
  }

  const result = await response.json();

  return result.choices[0].message.content;
}

console.log(
  await chat('Wyjaśnij czym jest RAG.')
);
