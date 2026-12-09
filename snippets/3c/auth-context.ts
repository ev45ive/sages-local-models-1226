export type Permission =
  | 'ai:chat'
  | 'ai:cloud'
  | 'statistics:read'
  | 'employees:read'
  | 'cases:read'
  | 'documents:read';

export interface AuthContext {
  userId: string;
  permissions: readonly Permission[];
  allowedCaseIds: readonly string[];
}

export const employee: AuthContext = {
  userId: 'employee-001',
  permissions: [
    'ai:chat',
    'ai:cloud',
    'statistics:read'
  ],
  allowedCaseIds: []
};
