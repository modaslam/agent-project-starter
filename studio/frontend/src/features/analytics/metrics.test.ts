import { expect, it } from 'vitest';
import type { AnalyticsPrice, AnalyticsRun } from '../../api/client';
import { modelKey, summarize } from './metrics';

it('compares timings and excludes unpriced or partially reported paid runs from estimates', () => {
  const first: AnalyticsRun = {
    source: 'playground',
    saved_at: '2026-11-29T12:00:00+00:00',
    provider: 'openai',
    model: 'fixture',
    status: 'COMPLETED',
    elapsed_ms: 100,
    input_tokens: 1_000,
    output_tokens: 2_000,
  };
  const rate: AnalyticsPrice = {
    provider: 'openai',
    model: 'fixture',
    input_per_million: 2,
    output_per_million: 5,
  };
  const prices = new Map([[modelKey(rate), rate]]);
  const stats = summarize(
    [
      first,
      { ...first, source: 'conversation', elapsed_ms: 700, output_tokens: null },
      { ...first, provider: 'claude', elapsed_ms: 300, status: 'FAILED', input_tokens: 0 },
      { ...first, provider: 'ollama', elapsed_ms: null, input_tokens: null, output_tokens: null },
    ],
    prices,
  );
  expect(stats).toMatchObject({
    count: 4,
    completed: 3,
    timed: 3,
    median: 300,
    p95: 700,
    input: 2_000,
    output: 4_000,
    inputCount: 3,
    outputCount: 2,
    estimated: 2,
  });
  expect(stats.cost).toBeCloseTo(0.012);
  expect(summarize([first], new Map()).cost).toBeUndefined();
  expect(summarize([first, { ...first, elapsed_ms: 300 }], prices).median).toBe(200);
});
