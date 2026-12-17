import { expect, it } from 'vitest';
import type { PlaygroundPlan } from '../../api/client';
import { byteLength, escapedLength, maxCost, maxMoney, planMaxCost } from './cost';

const cost = {
  input_per_million: 2,
  output_per_million: 10,
  request_tokens: 1000,
  message_tokens: 16,
};

it('prices the worst case exactly as the server does', () => {
  // The same example is checked in studio/tests/test_spending_api.py.
  expect(maxCost(cost, ['é', 'ab'].map(byteLength), 2048)).toBeCloseTo(0.022552, 10);
  expect(maxCost(null, [2], 2048)).toBeUndefined();
});

it('counts the judge answer in its escaped form', () => {
  // Python: len(json.dumps('a"\n\x7fé🎨')) - 2
  expect(escapedLength('a"\n\u007fé🎨')).toBe(29);
});

it('covers every request that fits the context limit', () => {
  const plan = { cost, max_context_bytes: 65536, max_output_tokens: 2048 } as PlaygroundPlan;
  expect(planMaxCost(plan)).toBeGreaterThan(maxCost(cost, [60_000], 2048) ?? 0);
});

it('never rounds a maximum down', () => {
  expect(maxMoney(0.02251)).toBe('$0.0226');
  expect(maxMoney(0.0226)).toBe('$0.0226');
  expect(maxMoney(0.000001)).toBe('$0.0001');
  expect(maxMoney(1.5)).toBe('$1.50');
});
