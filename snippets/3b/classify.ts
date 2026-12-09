import { z } from 'zod';
import { llm, model } from './llm.js';
import { Classification } from './classification.js';

export async function classify(prompt: string) {
  const response =
    await llm.chat.completions.create({
      model,
      messages: [
        {
          role: 'system',
          content: `
Klasyfikujesz zapytania pracowników firmy.
Nie odpowiadaj na pytanie użytkownika.
Oceń jego kategorię oraz obecność danych osobowych.
W razie niepewności wybierz unknown.
/no_think
          `
        },
        {
          role: 'user',
          content: prompt
        }
      ],
      temperature: 0,
      max_tokens: 1024,

      response_format: {
        type: 'json_schema',
        json_schema: {
          name: 'classification',
          strict: true,
          schema: z.toJSONSchema(Classification)
        }
      }
    });

  const choice = response.choices[0];

  if (
    choice.finish_reason !== 'stop' ||
    !choice.message.content
  ) {
    throw new Error('Incomplete classification');
  }

  return Classification.parse(
    JSON.parse(choice.message.content)
  );
}

console.log(await classify(
  'Ile spraw zamknęliśmy w listopadzie?'
));
