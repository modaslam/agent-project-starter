import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Square } from 'lucide-react';
import { useState } from 'react';
import { cancelLiveProgress, getLiveProgress } from '../api/client';
import { AgentResponse } from './AgentResponse';
import { FormMessage } from './forms';

export function PartialResponse({
  response,
  format,
}: {
  response: string;
  format?: 'markdown' | 'structured' | 'openui';
}) {
  if (format === 'openui') return <AgentResponse response={response} format="openui" streaming />;
  return format === 'structured' ? (
    <div>
      <p className="form-description">Receiving structured response…</p>
      <pre className="playground-response">{response}</pre>
    </div>
  ) : (
    <AgentResponse response={response} format="markdown" />
  );
}

export function LiveResponse({
  surface,
  owner,
  member,
  format,
}: {
  surface: 'conversation' | 'collaboration';
  owner: string;
  member?: number;
  format?: 'markdown' | 'structured' | 'openui';
}) {
  const client = useQueryClient();
  const key = ['live-progress', surface, owner, member] as const;
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => getLiveProgress(signal),
    refetchInterval: 350,
    staleTime: 0,
    retry: false,
    gcTime: 0,
  });
  const active = query.data?.active;
  const progress =
    active?.surface === surface &&
    active.owner === owner &&
    (surface === 'conversation' || active.member === member)
      ? active
      : undefined;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  if (!progress)
    return (
      <p className="form-description" role="status">
        Waiting for response…
      </p>
    );
  return (
    <section className="playground-form" aria-label="Live response">
      <div className="playground-heading">
        <span role="status">
          {progress.status === 'CANCELLING' ? 'Cancellation requested…' : 'Receiving response…'} ·{' '}
          {(progress.elapsed_ms / 1000).toFixed(1)}s
        </span>
        {progress.status === 'RUNNING' && (
          <button
            type="button"
            className="button secondary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError(undefined);
              try {
                client.setQueryData(key, await cancelLiveProgress(progress.run_id));
              } catch (cause) {
                setError(cause instanceof Error ? cause.message : 'Unable to cancel request.');
              } finally {
                setBusy(false);
              }
            }}
          >
            <Square size={15} /> Cancel request
          </button>
        )}
      </div>
      {progress.status === 'CANCELLING' && (
        <p className="form-description">
          Waiting for the provider connection to settle. Charges may still apply.
        </p>
      )}
      {progress.response && <PartialResponse response={progress.response} format={format} />}
      <FormMessage error={error} />
    </section>
  );
}
