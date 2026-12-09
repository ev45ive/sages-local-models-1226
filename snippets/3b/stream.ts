import { llm, model } from './llm.js';

const stream =
  await llm.chat.completions.create({
    model,
    messages: [{
      role: 'user',
      content: 'Wyjaśnij czym jest RAG. /no_think'
    }],
    stream: true,
    max_tokens: 1024,
  });

let answer = '';

for await (const chunk of stream) {
  const text =
    chunk.choices[0]?.delta.content ?? '';

  answer += text;
  process.stdout.write(text);
}

console.log('\n\nZakończono generowanie.');
