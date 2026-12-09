import { secureChat } from './secure-chat.js';

const auth = {
  userId: 'employee-001',
  permissions: [
    'ai:chat',
    'statistics:read'
  ] as const,
  allowedCaseIds: []
};

console.log(await secureChat(
  auth,
  'Czym jest RAG?'
));
