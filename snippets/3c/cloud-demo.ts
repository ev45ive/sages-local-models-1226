import { executePublicTask } from './cloud-gateway.js';

const auth = {
  userId: 'demo-user',
  permissions: ['ai:chat', 'ai:cloud'] as const,
  allowedCaseIds: []
};

const result = await executePublicTask(
  auth,
  {
    operation: 'explain_public_topic',
    topic: 'RAG',
    language: 'pl'
  },
  async request => {
    // Mock transportu — nie wychodzi do internetu.
    console.dir(request, { depth: null });

    return 'Przykładowa odpowiedź.';
  }
);

console.log(result);
