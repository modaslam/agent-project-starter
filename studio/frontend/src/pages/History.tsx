import { useQuery, useQueryClient } from '@tanstack/react-query';
import { GitBranch, RefreshCw, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { deleteRunRecord, getRunHistory, getRunRecord, type RunSummary } from '../api/client';
import { Field, FormMessage } from '../components/forms';
import { Badge, ErrorPanel, Loading } from '../components/ui';

function Status({ status }: { status: RunSummary['status'] }) {
  return (
    <Badge tone={status === 'COMPLETED' ? 'green' : status === 'FAILED' ? 'red' : 'neutral'}>
      {status}
    </Badge>
  );
}

function RunDetails({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['run-record', id],
    queryFn: ({ signal }) => getRunRecord(id, signal),
    staleTime: 0,
  });
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  async function remove() {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    try {
      const updated = await deleteRunRecord(id);
      client.setQueryData(['run-history'], updated);
      client.removeQueries({ queryKey: ['run-record', id], exact: true });
      void client.invalidateQueries({ queryKey: ['playground-run'] });
      onDeleted();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not delete run.');
    } finally {
      setBusy(false);
    }
  }
  if (query.isError)
    return <ErrorPanel message="Could not load stored run" onRetry={() => void query.refetch()} />;
  if (!query.data) return <Loading>Loading stored run…</Loading>;
  const record = query.data;
  return (
    <section className="card playground-card">
      <div className="playground-heading">
        <h2>Run details</h2>
        <Status status={record.run.status as RunSummary['status']} />
      </div>
      <p className="form-description">
        {record.run.agent} · {record.run.provider} · {record.run.model ?? 'Scripted demo'} ·{' '}
        {new Date(record.saved_at).toLocaleString()}
      </p>
      <div className="playground-limits">
        <div>
          <small>Duration</small>
          <strong>{(record.run.elapsed_ms / 1000).toFixed(2)}s</strong>
        </div>
        <div>
          <small>Input tokens</small>
          <strong>{record.run.input_tokens ?? '—'}</strong>
        </div>
        <div>
          <small>Output tokens</small>
          <strong>{record.run.output_tokens ?? '—'}</strong>
        </div>
      </div>
      {record.run.outcome && <p className="form-description">Outcome: {record.run.outcome}</p>}
      <h3>Prompt</h3>
      <pre className="playground-response">{record.prompt}</pre>
      <h3>Response</h3>
      <pre className="playground-response">{record.run.response ?? 'No response available.'}</pre>
      <div className="provider-actions">
        <Link className="button secondary" to={`/workflows?run=${encodeURIComponent(id)}`}>
          <GitBranch size={16} /> View flowchart
        </Link>
        <button
          className="button secondary"
          type="button"
          disabled={busy}
          onClick={() => setConfirm(true)}
        >
          <Trash2 size={16} /> Delete run
        </button>
      </div>
      {confirm && (
        <div className="form-message form-warning">
          Delete this stored prompt, response and event record? This cannot be undone in Studio.
          <div className="provider-actions">
            <button
              className="button secondary"
              type="button"
              disabled={busy}
              onClick={() => setConfirm(false)}
            >
              Keep run
            </button>
            <button
              className="button primary"
              type="button"
              disabled={busy}
              onClick={() => void remove()}
            >
              Confirm deletion
            </button>
          </div>
        </div>
      )}
      <FormMessage error={error} />
    </section>
  );
}

export function HistoryPage() {
  const query = useQuery({
    queryKey: ['run-history'],
    queryFn: ({ signal }) => getRunHistory(signal),
    staleTime: 0,
  });
  const [agent, setAgent] = useState('');
  const [provider, setProvider] = useState('');
  const [model, setModel] = useState('');
  const [status, setStatus] = useState('');
  const [selected, setSelected] = useState('');
  const [success, setSuccess] = useState<string>();
  const runs = query.data?.runs ?? [];
  const filtered = runs.filter(
    (run) =>
      (!agent || run.agent === agent) &&
      (!provider || run.provider === provider) &&
      (!model || run.model === model) &&
      (!status || run.status === status),
  );
  const knownInput = filtered.filter(
    (run) => run.input_tokens !== null && run.input_tokens !== undefined,
  );
  const knownOutput = filtered.filter(
    (run) => run.output_tokens !== null && run.output_tokens !== undefined,
  );
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Run history</h1>
          <p>Inspect local execution records and usage across completed Playground requests.</p>
        </div>
        <Badge tone="green">Local persistence</Badge>
      </div>
      <div className="form-message form-warning">
        Prompts, responses and events are stored in a gitignored local SQLite database for{' '}
        {query.data?.retention_days ?? 90} days. Records are plaintext. Only terminal runs are
        saved; interrupted server processes cannot recover an unfinished request.
      </div>
      <FormMessage success={success} />
      {query.isError ? (
        <ErrorPanel message="Could not load run history" onRetry={() => void query.refetch()} />
      ) : !query.data ? (
        <Loading>Loading run history…</Loading>
      ) : (
        <>
          <section className="card playground-card">
            <div className="playground-heading">
              <h2>Monitor runs</h2>
              <button
                className="button secondary"
                type="button"
                disabled={query.isFetching}
                onClick={() => void query.refetch()}
              >
                <RefreshCw size={15} /> Refresh
              </button>
            </div>
            <div className="history-filters">
              <Field label="Filter agent">
                <select value={agent} onChange={(e) => setAgent(e.target.value)}>
                  <option value="">All agents</option>
                  {[...new Set(runs.map((run) => run.agent))].sort().map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </Field>
              <Field label="Filter provider">
                <select value={provider} onChange={(e) => setProvider(e.target.value)}>
                  <option value="">All providers</option>
                  {[...new Set(runs.map((run) => run.provider))].sort().map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </Field>
              <Field label="Filter model">
                <select value={model} onChange={(e) => setModel(e.target.value)}>
                  <option value="">All models</option>
                  {[...new Set(runs.flatMap((run) => (run.model ? [run.model] : [])))]
                    .sort()
                    .map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                </select>
              </Field>
              <Field label="Filter status">
                <select value={status} onChange={(e) => setStatus(e.target.value)}>
                  <option value="">All statuses</option>
                  <option>COMPLETED</option>
                  <option>FAILED</option>
                  <option>CANCELLED</option>
                </select>
              </Field>
            </div>
            <div className="playground-limits">
              <div>
                <small>Matching runs</small>
                <strong>{filtered.length}</strong>
              </div>
              <div>
                <small>Completed</small>
                <strong>{filtered.filter((run) => run.status === 'COMPLETED').length}</strong>
              </div>
              <div>
                <small>Average duration</small>
                <strong>
                  {filtered.length
                    ? `${(filtered.reduce((sum, run) => sum + run.elapsed_ms, 0) / filtered.length / 1000).toFixed(2)}s`
                    : '—'}
                </strong>
              </div>
              <div>
                <small>Reported input tokens</small>
                <strong>
                  {knownInput.length
                    ? knownInput
                        .reduce((sum, run) => sum + (run.input_tokens ?? 0), 0)
                        .toLocaleString()
                    : '—'}
                </strong>
                <small>
                  {knownInput.length}/{filtered.length} reported
                </small>
              </div>
              <div>
                <small>Reported output tokens</small>
                <strong>
                  {knownOutput.length
                    ? knownOutput
                        .reduce((sum, run) => sum + (run.output_tokens ?? 0), 0)
                        .toLocaleString()
                    : '—'}
                </strong>
                <small>
                  {knownOutput.length}/{filtered.length} reported
                </small>
              </div>
            </div>
          </section>
          <div className="playground-grid">
            <section className="card playground-card">
              <div className="playground-heading">
                <h2>Saved runs</h2>
                <Badge>
                  {runs.length} / {query.data.capacity}
                </Badge>
              </div>
              {!filtered.length ? (
                <p className="form-description">No matching saved runs.</p>
              ) : (
                <div className="knowledge-documents">
                  {filtered.map((run) => (
                    <button
                      type="button"
                      className="knowledge-document evaluation-review-row"
                      key={run.run_id}
                      aria-pressed={selected === run.run_id}
                      onClick={() => {
                        setSelected(run.run_id);
                        setSuccess(undefined);
                      }}
                    >
                      <span>
                        <strong>{run.agent}</strong>
                        <small>
                          {run.provider} · {run.model ?? 'Scripted demo'} ·{' '}
                          {(run.elapsed_ms / 1000).toFixed(2)}s
                        </small>
                        <small>{new Date(run.saved_at).toLocaleString()}</small>
                      </span>
                      <Status status={run.status} />
                    </button>
                  ))}
                </div>
              )}
            </section>
            {selected ? (
              <RunDetails
                key={selected}
                id={selected}
                onDeleted={() => {
                  setSelected('');
                  setSuccess('Stored run deleted.');
                }}
              />
            ) : (
              <section className="card playground-card">
                <h2>Run details</h2>
                <p className="form-description">
                  Select a saved run to inspect the prompt, answer and flowchart.
                </p>
              </section>
            )}
          </div>
        </>
      )}
    </>
  );
}
