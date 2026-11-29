import { act, renderHook } from '@testing-library/react';
import { expect, it } from 'vitest';
import type { PlaygroundPlan } from '../api/client';
import { usePaidAllowance } from './PaidAllowance';

it('binds the allowance to an agent and plan and exhausts it after five attempts', () => {
  const plan: PlaygroundPlan = {
    agent: 'example',
    provider: 'openai',
    model: 'test',
    ready: true,
    max_output_tokens: 1000,
    max_context_bytes: 65536,
    deadline_seconds: 60,
    request_timeout_seconds: 30,
    revision: 'a'.repeat(64),
    response_format: 'markdown',
  };
  const { result } = renderHook(() => usePaidAllowance());
  act(() => result.current.grant(plan));
  expect(result.current.count(plan)).toBe(5);
  expect(result.current.spend({ ...plan, revision: 'b'.repeat(64) })).toBe(false);
  expect(result.current.spend({ ...plan, agent: 'other' })).toBe(false);
  act(() => {
    for (let attempt = 0; attempt < 5; attempt++) expect(result.current.spend(plan)).toBe(true);
    expect(result.current.spend(plan)).toBe(false);
  });
  expect(result.current.count(plan)).toBe(0);
  act(() => result.current.grant(plan));
  act(() => result.current.observe(plan.agent, 'b'.repeat(64)));
  expect(result.current.count(plan)).toBe(0);
});
