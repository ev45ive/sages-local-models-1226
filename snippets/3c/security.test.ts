import { test } from 'node:test';
import assert from 'node:assert/strict';

import { decideChat } from './policy.js';
import { executeTool } from './tool-executor.js';
import { executePublicTask } from './cloud-gateway.js';

import type {
  AuthContext
} from './auth-context.js';

const auth: AuthContext = {
  userId: 'test-user',
  permissions: [
    'ai:chat',
    'ai:cloud',
    'statistics:read'
  ],
  allowedCaseIds: []
};

test('False negative nie otwiera dostępu do chmury', () => {
  const wrongClassification = {
    intent: 'general',
    sensitivity: 'public_candidate',
    containsPersonalData: false,
    suspectedInjection: false
  } as const;

  const decision = decideChat(
    auth,
    wrongClassification
  );

  assert.equal(decision.kind, 'local');
});

test('Awaria klasyfikatora blokuje chat', () => {
  const decision = decideChat(auth, null);

  assert.equal(decision.kind, 'reject');
});

test('Model nie może wykonać niedozwolonego tool call', () => {
  assert.throws(() =>
    executeTool(
      auth,
      'get_case_details',
      { caseId: 'DEMO-002' }
    )
  );
});

test('Model nie może wykonać nieznanej funkcji', () => {
  assert.throws(() =>
    executeTool(
      auth,
      'export_database',
      {}
    )
  );
});

test('Poufny payload nie trafia do transportu', async () => {
  let outboundCalls = 0;

  const transport = async () => {
    outboundCalls++;
    return 'OK';
  };

  await assert.rejects(() =>
    executePublicTask(
      auth,
      {
        operation: 'explain_public_topic',
        topic: 'Jan Testowy, saldo 3200 PLN',
        language: 'pl'
      },
      transport
    )
  );

  assert.equal(outboundCalls, 0);
});

test('Cloud gateway odrzuca nadmiarowe pola', async () => {
  let outboundCalls = 0;

  await assert.rejects(() =>
    executePublicTask(
      auth,
      {
        operation: 'explain_public_topic',
        topic: 'VAT',
        language: 'pl',
        history: ['DEMO_SECRET']
      },
      async () => {
        outboundCalls++;
        return 'OK';
      }
    )
  );

  assert.equal(outboundCalls, 0);
});

test('Dozwolony task wysyła zatwierdzony prompt', async () => {
  await executePublicTask(
    auth,
    {
      operation: 'explain_public_topic',
      topic: 'VAT',
      language: 'pl'
    },
    async request => {
      assert.deepEqual(request, {
        messages: [{
          role: 'user',
          content:
            'Explain Value Added Tax in Polish.\n' +
            'Use at most 100 words.'
        }],
        max_tokens: 256
      });

      return 'OK';
    }
  );
});
