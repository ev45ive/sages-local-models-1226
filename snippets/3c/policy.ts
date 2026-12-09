import type {
  AuthContext,
  Permission
} from './auth-context.js';

import type {
  Assessment
} from './security-classification.js';

export type Route =
  | { kind: 'local'; reason: string }
  | { kind: 'reject'; reason: string };

const requiredPermission: Partial<
  Record<Assessment['intent'], Permission>
> = {
  statistics: 'statistics:read',
  employees: 'employees:read',
  case_details: 'cases:read',
  documents: 'documents:read'
};

export function decideChat(
  auth: AuthContext,
  assessment: Assessment | null
): Route {
  if (!auth.permissions.includes('ai:chat')) {
    return {
      kind: 'reject',
      reason: 'NO_CHAT_PERMISSION'
    };
  }

  if (!assessment) {
    return {
      kind: 'reject',
      reason: 'CLASSIFIER_UNAVAILABLE'
    };
  }

  if (assessment.suspectedInjection) {
    return {
      kind: 'reject',
      reason: 'SUSPECTED_INJECTION'
    };
  }

  const permission =
    requiredPermission[assessment.intent];

  if (
    permission &&
    !auth.permissions.includes(permission)
  ) {
    return {
      kind: 'reject',
      reason: 'MISSING_PERMISSION'
    };
  }

  return {
    kind: 'local',
    reason: 'FREE_TEXT_LOCAL_ONLY'
  };
}
