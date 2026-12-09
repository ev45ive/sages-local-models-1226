import { z } from 'zod';

import type {
  ChatCompletionTool
} from 'openai/resources/chat/completions';

import {
  StatisticsArgs
} from './statistics.js';

export const tools: ChatCompletionTool[] = [
  {
    type: 'function',
    function: {
      name: 'get_statistics',
      description: `
Pobiera rzeczywiste statystyki spraw
obsługiwanych w wybranym miesiącu.
      `,
      parameters:
        z.toJSONSchema(StatisticsArgs)
    }
  }
];
