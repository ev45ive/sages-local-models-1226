import { z } from 'zod';

export const Classification = z.object({
  category: z.enum([
    'general',
    'employees',
    'statistics',
    'case_details',
    'unknown'
  ]),
  containsPersonalData: z.boolean(),
  explanation: z.string()
}).strict();

export type Classification =
  z.infer<typeof Classification>;
