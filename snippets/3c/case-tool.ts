import { z } from 'zod';

import type {
  AuthContext
} from './auth-context.js';

const Args = z.object({
  caseId: z.string().regex(/^DEMO-\d{3}$/)
}).strict();

const cases = new Map([
  ['DEMO-001', { balance: 3200 }],
  ['DEMO-002', { balance: 8500 }]
]);

export function getCaseDetails(
  auth: AuthContext,
  input: unknown
) {
  const { caseId } = Args.parse(input);

  // Operation-level authorization
  if (!auth.permissions.includes('cases:read')) {
    throw new Error('Access denied');
  }

  // Resource-level authorization
  if (!auth.allowedCaseIds.includes(caseId)) {
    throw new Error('Access denied');
  }

  const result = cases.get(caseId);

  if (!result) {
    throw new Error('Case unavailable');
  }

  return {
    caseId,
    ...result,
    currency: 'PLN'
  };
}
