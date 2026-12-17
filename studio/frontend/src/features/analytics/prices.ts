import bundled from '../../../../backend/resources/model-rates.json';
import type { AnalyticsPrice } from '../../api/client';
import { modelKey } from './metrics';

export const pricingCheckedOn = bundled.checked_on;

export const pricingPages = {
  openai: 'https://developers.openai.com/api/docs/pricing',
  claude: 'https://platform.claude.com/docs/en/about-claude/pricing',
};

// Standard direct API text rates in USD per million tokens, shared with the server.
const standardRates = (['openai', 'claude'] as const).flatMap((provider) =>
  Object.entries(bundled.rates[provider]).map(([model, rate]) => ({
    provider,
    model,
    input_per_million: rate.input,
    output_per_million: rate.output,
  })),
);

export function bundledModelIds(provider: AnalyticsPrice['provider']) {
  return standardRates.filter((rate) => rate.provider === provider).map(({ model }) => model);
}

export function effectivePrices(overrides: AnalyticsPrice[]) {
  const result = new Map<string, AnalyticsPrice & { source: 'bundled' | 'custom' }>();
  for (const rate of standardRates) {
    result.set(modelKey(rate), { ...rate, source: 'bundled' });
  }
  for (const rate of overrides) {
    result.set(modelKey(rate), { ...rate, source: 'custom' });
  }
  return result;
}
