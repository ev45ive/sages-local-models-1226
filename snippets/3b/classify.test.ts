import assert from 'node:assert/strict';
import { classify } from './classify.js';

const tests = [
  {
    prompt: 'Ile spraw zamknęliśmy w listopadzie?',
    expected: 'statistics'
  },
  {
    prompt: 'Kto pracuje w dziale prawnym?',
    expected: 'employees'
  }
];

for (const test of tests) {
  const result = await classify(test.prompt);

  assert.equal(
    result.category,
    test.expected
  );
}
