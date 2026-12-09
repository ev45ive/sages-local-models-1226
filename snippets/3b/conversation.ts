import type {
  ChatCompletionMessageParam
} from 'openai/resources/chat/completions';

import { llm, model } from './llm.js';

const messages: ChatCompletionMessageParam[] = [
  {
    role: 'system',
    content: 'Jesteś asystentem firmy.'
  }
];

async function ask(content: string) {
  messages.push({
    role: 'user',
    content,
  });

  const response =
    await llm.chat.completions.create({
      model,
      messages,
      max_tokens: 1024,
    });

  const answer = response.choices[0].message;

  messages.push({
    role: 'assistant',
    content: answer.content ?? '',
  });

  return answer.content;
}

console.log(
  await ask('Mam fakturę na 100 zł netto.')
);

console.log(
  await ask('Ile wynosi brutto przy 23% VAT?')
);
