import type {
  ChatCompletionMessageParam
} from 'openai/resources/chat/completions';

import { llm, model } from './llm.js';
import { tools } from './tools.js';
import { getStatistics } from './statistics.js';

export async function askWithTools(prompt: string) {
  const messages: ChatCompletionMessageParam[] = [
    {
      role: 'system',
      content: `
Jesteś asystentem firmy.
Korzystaj z dostępnych funkcji.
Nie wymyślaj danych biznesowych.
/no_think
      `
    },
    { role: 'user', content: prompt }
  ];

  // Ograniczona liczba iteracji
  for (let step = 0; step < 5; step++) {
    const response =
      await llm.chat.completions.create({
        model,
        messages,
        tools,
        max_tokens: 1024
      });

    const choice = response.choices[0];
    const message = choice.message;

    if (choice.finish_reason === 'length') {
      throw new Error('Incomplete response');
    }

    messages.push(message);

    // Brak kolejnych żądań funkcji
    if (!message.tool_calls?.length) {
      if (choice.finish_reason !== 'stop') {
        throw new Error('Unexpected finish reason');
      }

      return message.content;
    }

    for (const call of message.tool_calls) {
      let result: unknown;

      try {
        if (call.type !== 'function') {
          throw new Error('Unsupported tool type');
        }

        // Jawna lista obsługiwanych funkcji
        switch (call.function.name) {
          case 'get_statistics':
            result = getStatistics(
              JSON.parse(call.function.arguments)
            );
            break;

          default:
            result = {
              error: 'Unknown tool'
            };
        }
      } catch {
        result = {
          error: 'Invalid tool arguments'
        };
      }

      messages.push({
        role: 'tool',
        tool_call_id: call.id,
        content: JSON.stringify(result)
      });
    }
  }

  throw new Error('Tool iteration limit reached');
}

console.log(await askWithTools(
  'Porównaj liczbę zamkniętych spraw w październiku i listopadzie 2026.'
));
