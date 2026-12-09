import { llm, model } from './llm.js';
import { tools } from './tools.js';

const response =
  await llm.chat.completions.create({
    model,
    messages: [
      {
        role: 'system',
        content: `
Korzystaj z dostępnych funkcji,
jeżeli potrzebujesz statystyk firmy.
/no_think
        `
      },
      {
        role: 'user',
        content: 'Ile spraw zamknęliśmy w listopadzie 2026?'
      }
    ],
    tools,
    max_tokens: 1024
  });

console.log(
  response.choices[0].message
);
