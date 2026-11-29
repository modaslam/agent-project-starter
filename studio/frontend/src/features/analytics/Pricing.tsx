import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ExternalLink } from 'lucide-react';
import { useId, useState } from 'react';
import type {
  AnalyticsPrice,
  AnalyticsPricing,
  AnalyticsRun,
  getAnalytics,
} from '../../api/client';
import { saveAnalyticsPricing } from '../../api/client';
import { Field, FormMessage } from '../../components/forms';
import { modelKey, money, providerLabels } from './metrics';
import { bundledModelIds, type effectivePrices, pricingCheckedOn, pricingPages } from './prices';

export function Pricing({
  pricing,
  runs,
  prices,
}: {
  pricing: AnalyticsPricing;
  runs: AnalyticsRun[];
  prices: ReturnType<typeof effectivePrices>;
}) {
  const client = useQueryClient();
  const list = useId();
  const [provider, setProvider] = useState<AnalyticsPrice['provider']>('openai');
  const [model, setModel] = useState('');
  const [input, setInput] = useState<string>();
  const [output, setOutput] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const mutation = useMutation({
    mutationFn: (prices: AnalyticsPrice[]) =>
      saveAnalyticsPricing({ revision: pricing.revision, prices }),
    onSuccess: (updated) => {
      client.setQueryData<Awaited<ReturnType<typeof getAnalytics>>>(['analytics'], (snapshot) =>
        snapshot ? { ...snapshot, pricing: updated } : snapshot,
      );
      setInput(undefined);
      setOutput(undefined);
      setNotice('Model prices updated.');
    },
  });
  const bundled = bundledModelIds(provider);
  const suggestions = [
    ...new Set([
      ...bundled,
      ...runs.flatMap((run) => (run.provider === provider && run.model ? [run.model] : [])),
    ]),
  ].sort();
  const selected = model.trim();
  const modelPrice = prices.get(modelKey({ provider, model: selected }));
  const inputValue = input ?? modelPrice?.input_per_million.toString() ?? '';
  const outputValue = output ?? modelPrice?.output_per_million.toString() ?? '';

  function chooseModel(nextProvider: AnalyticsPrice['provider'], nextModel: string) {
    setProvider(nextProvider);
    setModel(nextModel);
    setInput(undefined);
    setOutput(undefined);
  }
  return (
    <details className="card analytics-pricing">
      <summary>Model pricing</summary>
      <div className="analytics-pricing-body">
        <p className="form-description">
          Studio uses bundled standard rates when available. Enter custom rates in USD per million
          tokens. The selected rate applies to all matching runs. Estimates exclude discounts, other
          charges, and local compute costs.
        </p>
        <p className="form-description">
          Bundled rates checked <time dateTime={pricingCheckedOn}>{pricingCheckedOn}</time>.
        </p>
        {pricing.prices.length > 0 && (
          <div className="analytics-table-wrap">
            <table className="analytics-table">
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Input price</th>
                  <th scope="col">Output price</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {pricing.prices.map((price) => (
                  <tr key={modelKey(price)}>
                    <th scope="row">
                      {price.model}
                      <small>{providerLabels[price.provider]}</small>
                    </th>
                    <td>{money(price.input_per_million)}</td>
                    <td>{money(price.output_per_million)}</td>
                    <td>
                      <div className="provider-actions">
                        <button
                          type="button"
                          className="button secondary"
                          aria-label={`Edit price for ${providerLabels[price.provider]} ${price.model}`}
                          disabled={mutation.isPending}
                          onClick={() => {
                            mutation.reset();
                            setNotice(undefined);
                            chooseModel(price.provider, price.model);
                          }}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="button secondary"
                          aria-label={`${
                            bundledModelIds(price.provider).includes(price.model)
                              ? 'Use bundled rate'
                              : 'Remove price'
                          } for ${providerLabels[price.provider]} ${price.model}`}
                          disabled={mutation.isPending}
                          onClick={() => {
                            setNotice(undefined);
                            mutation.mutate(pricing.prices.filter((entry) => entry !== price));
                          }}
                        >
                          {bundledModelIds(price.provider).includes(price.model)
                            ? 'Use bundled rate'
                            : 'Remove'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <form
          className="analytics-price-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (mutation.isPending || !selected || !inputValue || !outputValue) return;
            setNotice(undefined);
            const next: AnalyticsPrice = {
              provider,
              model: selected,
              input_per_million: Number(inputValue),
              output_per_million: Number(outputValue),
            };
            mutation.mutate([
              ...pricing.prices.filter((price) => modelKey(price) !== modelKey(next)),
              next,
            ]);
          }}
        >
          <fieldset disabled={mutation.isPending} className="analytics-filter-grid">
            <Field label="Pricing provider">
              <select
                value={provider}
                onChange={(event) => {
                  chooseModel(event.target.value === 'claude' ? 'claude' : 'openai', '');
                }}
              >
                <option value="openai">OpenAI</option>
                <option value="claude">Claude</option>
              </select>
            </Field>
            <Field label="Model identifier">
              <input
                list={list}
                required
                maxLength={128}
                value={model}
                onChange={(event) => chooseModel(provider, event.target.value)}
              />
            </Field>
            <datalist id={list}>
              {suggestions.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <Field label="Input price">
              <input
                type="number"
                min="0"
                max="1000000"
                step="any"
                required
                value={inputValue}
                onChange={(event) => setInput(event.target.value)}
              />
            </Field>
            <Field label="Output price">
              <input
                type="number"
                min="0"
                max="1000000"
                step="any"
                required
                value={outputValue}
                onChange={(event) => setOutput(event.target.value)}
              />
            </Field>
          </fieldset>
          <div className="provider-actions">
            <button className="button primary" type="submit" disabled={mutation.isPending}>
              {modelPrice?.source === 'custom'
                ? 'Update price'
                : modelPrice?.source === 'bundled'
                  ? 'Save custom price'
                  : 'Add price'}
            </button>
            <a
              className="button secondary"
              href={pricingPages[provider]}
              target="_blank"
              rel="noreferrer"
            >
              {providerLabels[provider]} pricing <ExternalLink size={14} aria-hidden="true" />
            </a>
          </div>
        </form>
        <FormMessage error={mutation.error?.message} success={notice} />
      </div>
    </details>
  );
}
