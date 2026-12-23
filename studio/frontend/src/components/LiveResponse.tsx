import { useQueryClient } from '@tanstack/react-query';
import { Square } from 'lucide-react';
import { useState } from 'react';
import { cancelLiveProgress } from '../api/client';
import { AgentResponse } from './AgentResponse';
import { FormMessage } from './forms';
import { LIVE_KEY, useActiveProgress, type LiveSurface } from './liveRun';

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
  surface: LiveSurface;
  owner: string;
  member?: number;
  format?: 'markdown' | 'structured' | 'openui';
}) {
  const client = useQueryClient();
  const progress = useActiveProgress(surface, owner, member);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  if (!progress)
    return (
      <p className="form-description" role="status">
        Waiting for response…
      </p>
    );
  return (
    // Partial text and the timer change several times a second; only the status is announced.
    <section className="playground-form" aria-label="Live response" aria-live="off">
      <div className="playground-heading">
        <span>
          <span role="status">
            {progress.status === 'CANCELLING' ? 'Cancellation requested…' : 'Receiving response…'}
          </span>{' '}
          · <span>{(progress.elapsed_ms / 1000).toFixed(1)}s</span>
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
                client.setQueryData(LIVE_KEY, await cancelLiveProgress(progress.run_id));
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
