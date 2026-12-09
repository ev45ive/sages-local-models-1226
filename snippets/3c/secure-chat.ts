import { randomUUID } from 'node:crypto';

import { local } from './local-client.js';
import { detectPII } from './pii.js';
import { assess } from './assess.js';
import { decideChat } from './policy.js';

import type {
  AuthContext
} from './auth-context.js';

export async function secureChat(
  auth: AuthContext,
  prompt: string
) {
  const requestId = randomUUID();

  if (
    !auth.permissions.includes('ai:chat') ||
    typeof prompt !== 'string' ||
    prompt.length > 8000
  ) {
    throw new Error('Invalid request');
  }

  const findings = detectPII(prompt);

  const assessment = await assess(prompt)
    .catch(() => null);

  const decision = decideChat(auth, assessment);

  // Demo audytu — docelowo INSERT do PostgreSQL.
  console.log({
    requestId,
    userId: auth.userId,
    operation: 'chat',
    decision: decision.kind,
    reason: decision.reason,
    piiTypes: [
      ...new Set(findings.map(f => f.type))
    ],
    policyVersion: 'v1'
  });

  if (decision.kind === 'reject') {
    return {
      status: 'denied',
      reason: decision.reason
    };
  }

  // Na tym etapie zwykły lokalny chat
  // nie ma dostępu do narzędzi ani firmowego SQL.
  const response =
    await local.chat.completions.create({
      model: 'qwen3:4b',
      messages: [
        {
          role: 'system',
          content: `
Jesteś lokalnym asystentem.
Nie masz dostępu do baz danych firmy.
Nie wymyślaj informacji biznesowych.
          `
        },
        {
          role: 'user',
          content: prompt
        }
      ],
      max_tokens: 1024
    });

  const choice = response.choices[0];

  if (choice.finish_reason !== 'stop') {
    throw new Error('Incomplete response');
  }

  return {
    status: 'completed',
    answer: choice.message.content
  };
}
