```typescript
import { derive } from './data-policy.js';

import type {
  Data
} from './data-policy.js';

interface ChatMessage {
  role: 'user' | 'assistant' | 'system' | 'tool';
  content: string;
}

type LabeledMessage = Data<ChatMessage>;

const history: LabeledMessage[] = [
  {
    sensitivity: 'RESTRICTED',
    source: 'sql',
    value: {
      role: 'assistant',
      content: 'Saldo sprawy: 3200 PLN.'
    }
  },
  {
    sensitivity: 'UNKNOWN',
    source: 'user-input',
    value: {
      role: 'user',
      content: 'Czym jest VAT?'
    }
  }
];

const context = derive(
  history.map(m => m.value),
  history
);

console.log(context.sensitivity);
// UNKNOWN
