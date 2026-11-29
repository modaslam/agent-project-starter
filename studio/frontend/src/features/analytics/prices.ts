import type { AnalyticsPrice } from '../../api/client';
import { modelKey } from './metrics';

export const pricingCheckedOn = '2026-11-29';

export const pricingPages = {
  openai: 'https://developers.openai.com/api/docs/pricing',
  claude: 'https://platform.claude.com/docs/en/about-claude/pricing',
};

// Standard direct API text rates in USD per million tokens.
const standardRates: Record<AnalyticsPrice['provider'], [string, number, number][]> = {
  openai: [
    ['gpt-6.2-astra', 8, 40],
    ['gpt-6.2-sol', 2, 10],
    ['gpt-6.1-terra', 1, 5],
    ['gpt-6-luna', 0.1, 0.5],
    ['gpt-5-mini', 0.25, 2],
    ['gpt-4.1-mini', 0.4, 1.6],
  ],
  claude: [
    ['claude-fable-5-2', 8, 40],
    ['claude-opus-5-5', 4, 20],
    ['claude-sonnet-5-5', 2, 10],
    ['claude-opus-4-8', 5, 25],
    ['claude-opus-4-6', 5, 25],
    ['claude-sonnet-4-6', 3, 15],
    ['claude-haiku-4-5', 1, 5],
    ['claude-haiku-4-5-20251001', 1, 5],
  ],
};

export function bundledModelIds(provider: AnalyticsPrice['provider']) {
  return standardRates[provider].map(([model]) => model);
}

export function effectivePrices(overrides: AnalyticsPrice[]) {
  const result = new Map<string, AnalyticsPrice & { source: 'bundled' | 'custom' }>();
  for (const provider of ['openai', 'claude'] as const) {
    for (const [model, input_per_million, output_per_million] of standardRates[provider]) {
      const rate = { provider, model, input_per_million, output_per_million };
      result.set(modelKey(rate), { ...rate, source: 'bundled' });
    }
  }
  for (const rate of overrides) {
    result.set(modelKey(rate), { ...rate, source: 'custom' });
  }
  return result;
}
