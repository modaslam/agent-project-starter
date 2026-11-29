import { useMutation, useQueryClient } from '@tanstack/react-query';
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

const blank = { provider: 'openai' as const, model: '', input: '', output: '' };

export function Pricing({ pricing, runs }: { pricing: AnalyticsPricing; runs: AnalyticsRun[] }) {
  const client = useQueryClient();
  const list = useId();
  const [provider, setProvider] = useState<AnalyticsPrice['provider']>(blank.provider);
  const [model, setModel] = useState(blank.model);
  const [input, setInput] = useState(blank.input);
  const [output, setOutput] = useState(blank.output);
  const [notice, setNotice] = useState<string>();
  const mutation = useMutation({
    mutationFn: (prices: AnalyticsPrice[]) =>
      saveAnalyticsPricing({ revision: pricing.revision, prices }),
    onSuccess: (updated) => {
      client.setQueryData<Awaited<ReturnType<typeof getAnalytics>>>(['analytics'], (snapshot) =>
        snapshot ? { ...snapshot, pricing: updated } : snapshot,
      );
      setNotice('Model prices updated.');
    },
  });
  const suggestions = Array.from(
    new Set(runs.flatMap((run) => (run.provider === provider && run.model ? [run.model] : []))),
  ).sort();
  const selected = model.trim();
  const exists = pricing.prices.some(
    (price) => price.provider === provider && price.model === selected,
  );
  return (
    <details className="card analytics-pricing">
      <summary>Model pricing</summary>
      <div className="analytics-pricing-body">
        <p className="form-description">
          Enter USD per million tokens for each paid model. Current rates apply to all matching runs
          in this view. Estimates use standard token rates and exclude discounts, other charges, and
          local compute costs.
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
                            setProvider(price.provider);
                            setModel(price.model);
                            setInput(String(price.input_per_million));
                            setOutput(String(price.output_per_million));
                          }}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="button secondary"
                          aria-label={`Remove price for ${providerLabels[price.provider]} ${price.model}`}
                          disabled={mutation.isPending}
                          onClick={() => {
                            setNotice(undefined);
                            mutation.mutate(pricing.prices.filter((entry) => entry !== price));
                          }}
                        >
                          Remove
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
            if (mutation.isPending || !selected || !input || !output) return;
            setNotice(undefined);
            const next: AnalyticsPrice = {
              provider,
              model: selected,
              input_per_million: Number(input),
              output_per_million: Number(output),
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
                  setProvider(event.target.value === 'claude' ? 'claude' : 'openai');
                  setModel('');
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
                onChange={(event) => setModel(event.target.value)}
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
                value={input}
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
                value={output}
                onChange={(event) => setOutput(event.target.value)}
              />
            </Field>
          </fieldset>
          <button className="button primary" type="submit" disabled={mutation.isPending}>
            {exists ? 'Update price' : 'Add price'}
          </button>
        </form>
        <FormMessage error={mutation.error?.message} success={notice} />
      </div>
    </details>
  );
}
