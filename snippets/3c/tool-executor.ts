import type {
  AuthContext
} from './auth-context.js';

import { getStatistics } from './statistics.js';
import { getCaseDetails } from './case-tool.js';

export function executeTool(
  auth: AuthContext,
  name: string,
  args: unknown
) {
  if (!auth.permissions.includes('ai:chat')) {
    throw new Error('Access denied');
  }

  switch (name) {
    case 'get_statistics':
      if (
        !auth.permissions.includes('statistics:read')
      ) {
        throw new Error('Access denied');
      }

      return getStatistics(args);

    case 'get_case_details':
      return getCaseDetails(auth, args);

    default:
      throw new Error('Unknown tool');
  }
}
