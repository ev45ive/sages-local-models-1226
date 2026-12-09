import { z } from 'zod';

import type {
  AuthContext
} from './auth-context.js';

const PublicTask = z.object({
  operation: z.literal('explain_public_topic'),
  topic: z.enum(['VAT', 'RAG', 'GDPR']),
  language: z.enum(['pl', 'en'])
}).strict();

const catalog = {
  VAT: 'Value Added Tax',
  RAG: 'Retrieval-Augmented Generation',
  GDPR: 'General Data Protection Regulation'
};

type CloudRequest = {
  messages: {
    role: 'user';
    content: string;
  }[];
  max_tokens: number;
};

type CloudTransport =
  (request: CloudRequest) => Promise<string>;

export async function executePublicTask(
  auth: AuthContext,
  input: unknown,
  transport: CloudTransport
) {
  if (
    !auth.permissions.includes('ai:chat') ||
    !auth.permissions.includes('ai:cloud')
  ) {
    throw new Error('Cloud operation denied');
  }

  const task = PublicTask.parse(input);

  const language =
    task.language === 'pl' ? 'Polish' : 'English';

  // Nowy prompt z zatwierdzonego katalogu.
  // Nie przekazujemy tekstu ani historii użytkownika.
  const prompt = `
Explain ${catalog[task.topic]} in ${language}.
Use at most 100 words.
  `.trim();

  return transport({
    messages: [
      { role: 'user', content: prompt }
    ],
    max_tokens: 256
  });
}
