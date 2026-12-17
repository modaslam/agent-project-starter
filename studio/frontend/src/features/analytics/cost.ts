import type { PlaygroundPlan } from '../../api/client';

export type CostBasis = NonNullable<PlaygroundPlan['cost']>;

const encoder = new TextEncoder();

export function byteLength(text: string) {
  return encoder.encode(text).length;
}

/** The judge receives its answer as ASCII-escaped JSON, which is longer than the text. */
export function escapedLength(text: string) {
  return JSON.stringify(text)
    .slice(1, -1)
    .replace(/[^ -~]/g, '\\u0000').length;
}

/** Worst case in USD. Tokens cover at least one byte, so byte counts bound them. */
export function maxCost(
  cost: CostBasis | null | undefined,
  messageBytes: number[],
  maxOutputTokens: number,
) {
  if (!cost) return undefined;
  const input = messageBytes.reduce(
    (total, bytes) => total + bytes + cost.message_tokens,
    cost.request_tokens,
  );
  return (input * cost.input_per_million + maxOutputTokens * cost.output_per_million) / 1_000_000;
}

/** Any one request that fits the plan's context limit, which already counts the framing. */
export function planMaxCost({ cost, max_context_bytes, max_output_tokens }: PlaygroundPlan) {
  return cost && maxCost({ ...cost, message_tokens: 0 }, [max_context_bytes], max_output_tokens);
}

/** Rounds up, so the maximum shown is never below the real one. */
export function maxMoney(value: number) {
  return (Math.ceil(Number((value * 10_000).toFixed(6))) / 10_000).toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 4,
  });
}
