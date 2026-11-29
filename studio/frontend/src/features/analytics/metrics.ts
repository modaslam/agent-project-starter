import type { AnalyticsPrice, AnalyticsRun } from '../../api/client';

export const providerLabels: Record<AnalyticsRun['provider'], string> = {
  openai: 'OpenAI',
  claude: 'Claude',
  ollama: 'Ollama',
  demo: 'Demo',
};

export const sourceLabels: Record<AnalyticsRun['source'], string> = {
  playground: 'Playground',
  archive: 'Playground archive',
  conversation: 'Conversations',
  collaboration: 'Collaboration',
  'local-test': 'Local model tests',
  evaluation: 'Automated evaluations',
};

type ModelIdentity = Pick<AnalyticsRun, 'provider' | 'model'>;

export function modelKey({ provider, model }: ModelIdentity) {
  return JSON.stringify([provider, model]);
}

export function modelLabel({ provider, model }: ModelIdentity) {
  return model || (provider === 'demo' ? 'Scripted demo' : 'Unknown model');
}

export function groupBy<T>(items: T[], key: (item: T) => string): Map<string, T[]> {
  const groups = new Map<string, T[]>();
  for (const item of items) {
    const id = key(item);
    const previous = groups.get(id);
    if (previous) previous.push(item);
    else groups.set(id, [item]);
  }
  return groups;
}

export function summarize(runs: AnalyticsRun[], prices: Map<string, AnalyticsPrice>) {
  const durations: number[] = [];
  let input = 0;
  let output = 0;
  let inputCount = 0;
  let outputCount = 0;
  let cost = 0;
  let estimated = 0;
  let completed = 0;
  for (const run of runs) {
    if (run.status === 'COMPLETED') completed++;
    if (run.elapsed_ms != null) durations.push(run.elapsed_ms);
    if (run.input_tokens != null) {
      input += run.input_tokens;
      inputCount++;
    }
    if (run.output_tokens != null) {
      output += run.output_tokens;
      outputCount++;
    }
    if (run.provider === 'demo' || run.provider === 'ollama') {
      estimated++;
    } else {
      const price = prices.get(modelKey(run));
      if (price && run.input_tokens != null && run.output_tokens != null) {
        cost +=
          (run.input_tokens * price.input_per_million +
            run.output_tokens * price.output_per_million) /
          1_000_000;
        estimated++;
      }
    }
  }
  durations.sort((a, b) => a - b);
  const middle = Math.floor(durations.length / 2);
  const median =
    durations.length % 2 === 0
      ? ((durations[middle - 1] ?? 0) + (durations[middle] ?? 0)) / 2
      : durations[middle];
  return {
    count: runs.length,
    completed,
    timed: durations.length,
    median: durations.length ? median : undefined,
    p95: durations[Math.ceil(durations.length * 0.95) - 1],
    input: inputCount ? input : undefined,
    output: outputCount ? output : undefined,
    inputCount,
    outputCount,
    cost: estimated ? cost : undefined,
    estimated,
  };
}

export function number(value?: number) {
  return value === undefined ? '—' : value.toLocaleString();
}

export function duration(value?: number) {
  if (value === undefined) return '—';
  return value < 1000 ? `${Math.round(value)} ms` : `${(value / 1000).toFixed(2)} s`;
}

export function money(value?: number) {
  if (value === undefined) return '—';
  if (value > 0 && value < 0.000001) return '< $0.000001';
  return value.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 6,
  });
}
