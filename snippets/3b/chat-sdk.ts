import { llm, model } from './llm.js';

const response =
  await llm.chat.completions.create({
    model,
    messages: [
      {
        role: 'system',
        content: 'Odpowiadaj krótko po polsku.'
      },
      {
        role: 'user',
        content: 'Czym jest faktura VAT?'
      }
    ],
    temperature: 0,
    max_tokens: 512,
  });

console.log(
  response.choices[0].message.content
);
