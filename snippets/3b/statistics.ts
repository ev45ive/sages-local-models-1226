import { z } from 'zod';

export const StatisticsArgs = z.object({
  month: z.enum([
    '2026-10',
    '2026-11'
  ])
}).strict();

const data = {
  '2026-10': {
    opened: 320,
    closed: 210,
    recoveredAmount: 420000
  },
  '2026-11': {
    opened: 350,
    closed: 280,
    recoveredAmount: 510000
  }
};

export function getStatistics(input: unknown) {
  const { month } = StatisticsArgs.parse(input);

  return {
    month,
    ...data[month],
    currency: 'PLN'
  };
}
