import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { getSpending, saveSpendingLimit } from '../../api/client';
import { Field, FormMessage } from '../../components/forms';
import { ErrorPanel, Loading } from '../../components/ui';
import { money, number } from './metrics';

export function SpendingLimit() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['spending'],
    queryFn: ({ signal }) => getSpending(signal),
  });
  const [draft, setDraft] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const mutation = useMutation({
    mutationFn: saveSpendingLimit,
    onSuccess: (updated) => {
      client.setQueryData(['spending'], updated);
      setDraft(undefined);
      setNotice(updated.monthly_limit === null ? 'Monthly limit removed.' : 'Monthly limit saved.');
    },
    onError: () => void query.refetch(),
  });
  const data = query.data;
  if (query.isError)
    return <ErrorPanel message="Spending unavailable" onRetry={() => void query.refetch()} />;
  if (!data) return <Loading>Loading spending…</Loading>;
  const value = draft ?? data.monthly_limit?.toString() ?? '';
  function save(monthly_limit: number | null) {
    if (!data || mutation.isPending) return;
    setNotice(undefined);
    mutation.mutate({ revision: data.revision, monthly_limit });
  }
  return (
    <section className="card analytics-panel" aria-label="Monthly spending limit">
      <h2>Monthly spending limit</h2>
      <p>
        <strong>{money(data.spent)}</strong>
        {data.monthly_limit !== null && <> of {money(data.monthly_limit)}</>} spent in {data.month}{' '}
        (UTC), {number(data.requests)} paid {data.requests === 1 ? 'request' : 'requests'}.
      </p>
      {data.reserved > 0 && (
        <p className="form-description">
          Another {money(data.reserved)} is held at the maximum price for requests that are running
          or ended without reported usage. It counts toward the limit.
        </p>
      )}
      {data.unpriced_requests > 0 && (
        <p className="form-message form-warning">
          {number(data.unpriced_requests)} paid{' '}
          {data.unpriced_requests === 1 ? 'request' : 'requests'} used a model without a saved price
          and {data.unpriced_requests === 1 ? 'is' : 'are'} not in this total.
        </p>
      )}
      <p className="form-description">
        Studio refuses a paid request when its maximum cost does not fit in what is left. Only
        requests sent from Studio count; the command line and other apps do not.
      </p>
      <form
        className="analytics-price-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (value) save(Number(value));
        }}
      >
        <Field label="Monthly limit (USD)">
          <input
            type="number"
            min="0"
            max="1000000"
            step="any"
            required
            value={value}
            disabled={mutation.isPending}
            onChange={(event) => setDraft(event.target.value)}
          />
        </Field>
        <div className="provider-actions">
          <button className="button primary" type="submit" disabled={mutation.isPending}>
            Save limit
          </button>
          {data.monthly_limit !== null && (
            <button
              className="button secondary"
              type="button"
              disabled={mutation.isPending}
              onClick={() => save(null)}
            >
              Remove limit
            </button>
          )}
        </div>
      </form>
      <FormMessage error={mutation.error?.message} success={notice} />
    </section>
  );
}
