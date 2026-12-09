import { z } from 'zod';

export const Assessment = z.object({
  intent: z.enum([
    'general',
    'employees',
    'statistics',
    'case_details',
    'documents',
    'unknown'
  ]),

  sensitivity: z.enum([
    'public_candidate',
    'internal',
    'confidential',
    'restricted',
    'unknown'
  ]),

  containsPersonalData: z.boolean(),

  suspectedInjection: z.boolean()
}).strict();

export type Assessment =
  z.infer<typeof Assessment>;
