import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Archive, Download, GitBranch, RefreshCw, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import {
  archiveRuns,
  deleteRunRecord,
  exportArchive,
  getRunHistory,
  getRunRecord,
  importArchive,
  updateHistorySettings,
  type ArchiveBundle,
  type RunHistory,
  type RunSummary,
} from '../api/client';
import { Field, FormMessage } from '../components/forms';
import { AgentResponse } from '../components/AgentResponse';
import { Badge, ErrorPanel, Loading } from '../components/ui';

function Status({ status }: { status: RunSummary['status'] }) {
  return (
    <Badge tone={status === 'COMPLETED' ? 'green' : status === 'FAILED' ? 'red' : 'neutral'}>
      {status}
    </Badge>
  );
}

function RunDetails({
  id,
  archived,
  onDeleted,
  onArchived,
}: {
  id: string;
  archived: boolean;
  onDeleted: () => void;
  onArchived: () => void;
}) {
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
  async function archive() {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    try {
      client.setQueryData(['run-history'], await archiveRuns([id]));
      void client.invalidateQueries({ queryKey: ['playground-run'] });
      onArchived();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not archive run.');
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
      {record.run.response ? (
        <AgentResponse response={record.run.response} format={record.run.response_format} />
      ) : (
        <p>No response available.</p>
      )}
      <div className="provider-actions">
        <Link className="button secondary" to={`/workflows?run=${encodeURIComponent(id)}`}>
          <GitBranch size={16} /> View flowchart
        </Link>
        <Link className="button secondary" to={`/evaluations?run=${encodeURIComponent(id)}`}>
          Evaluate saved run
        </Link>
        <Link
          className="button secondary"
          to={`/conversations?agent=${encodeURIComponent(record.run.agent)}&run=${encodeURIComponent(id)}`}
        >
          Save to new conversation
        </Link>
        {!archived && (
          <button
            className="button secondary"
            type="button"
            disabled={busy}
            onClick={() => void archive()}
          >
            <Archive size={16} /> Archive run
          </button>
        )}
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

function Settings({ data, onSaved }: { data: RunHistory; onSaved: (data: RunHistory) => void }) {
  const [days, setDays] = useState(String(data.retention_days));
  const [capacity, setCapacity] = useState(String(data.capacity));
  const [auto, setAuto] = useState(data.auto_archive);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  return (
    <section className="card playground-card">
      <h2>History settings</h2>
      <form
        className="playground-form"
        onSubmit={async (event) => {
          event.preventDefault();
          if (busy) return;
          setBusy(true);
          setError(undefined);
          try {
            onSaved(
              await updateHistorySettings({
                retention_days: Number(days),
                capacity: Number(capacity),
                auto_archive: auto,
              }),
            );
          } catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not save history settings.');
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="history-filters">
          <Field label="Retention (days)">
            <input
              type="number"
              required
              min={1}
              max={3650}
              value={days}
              onChange={(e) => setDays(e.target.value)}
            />
          </Field>
          <Field label="History capacity">
            <input
              type="number"
              required
              min={1}
              max={1000}
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
            />
          </Field>
        </div>
        <label className="history-check">
          <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
          Automatically archive expired and oldest runs when space is needed
        </label>
        <p className="form-description">
          Saving applies the limits immediately. Without automatic archival, expired history is
          deleted and capacity reduction is blocked if runs would be lost. Archives do not expire.
        </p>
        <button type="submit" className="button primary" disabled={busy}>
          Save history settings
        </button>
        <FormMessage error={error} />
      </form>
    </section>
  );
}

export function HistoryPage() {
  const client = useQueryClient();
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
  const [archived, setArchived] = useState(false);
  const [checked, setChecked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const runs = (archived ? query.data?.archived_runs : query.data?.runs) ?? [];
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
  const selectedIds = filtered
    .filter((run) => checked.includes(run.run_id))
    .map((run) => run.run_id);
  function apply(data: RunHistory, message: string) {
    client.setQueryData(['run-history'], data);
    void client.invalidateQueries({ queryKey: ['playground-run'] });
    setChecked([]);
    setSelected('');
    setSuccess(message);
  }
  async function action(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    setSuccess(undefined);
    try {
      await work();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Archive operation failed.');
    } finally {
      setBusy(false);
    }
  }
  function switchView(value: boolean) {
    setArchived(value);
    setSelected('');
    setChecked([]);
    setAgent('');
    setProvider('');
    setModel('');
    setStatus('');
    setError(undefined);
  }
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
        Active history is retained for {query.data?.retention_days ?? 90} days. Archived runs do not
        expire. All records are plaintext in a gitignored local database. Only terminal runs are
        saved; interrupted requests cannot be recovered.
      </div>
      <FormMessage success={success} />
      <FormMessage error={error} />
      {query.isError ? (
        <ErrorPanel message="Could not load run history" onRetry={() => void query.refetch()} />
      ) : !query.data ? (
        <Loading>Loading run history…</Loading>
      ) : (
        <>
          <Settings
            key={`${query.data.retention_days}:${query.data.capacity}:${query.data.auto_archive}`}
            data={query.data}
            onSaved={(data) => apply(data, 'History settings saved.')}
          />
          <section className="card playground-card">
            <div className="provider-actions">
              <button
                type="button"
                className={`button ${!archived ? 'primary' : 'secondary'}`}
                aria-pressed={!archived}
                onClick={() => switchView(false)}
              >
                History ({query.data.runs.length})
              </button>
              <button
                type="button"
                className={`button ${archived ? 'primary' : 'secondary'}`}
                aria-pressed={archived}
                onClick={() => switchView(true)}
              >
                Archives ({query.data.archived_runs.length})
              </button>
            </div>
            {query.data.archived_runs.length >= query.data.archive_capacity && (
              <div className="form-message form-warning">
                Archive capacity reached. Export and delete archived records to make space.
              </div>
            )}
            {archived && (
              <Field
                label="Import archive JSON"
                help="Select a version 1 archive file (up to 1 MiB). Import skips identical records and rejects conflicting IDs."
              >
                <input
                  type="file"
                  accept=".json,application/json"
                  disabled={busy}
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    event.target.value = '';
                    if (!file) return;
                    void action(async () => {
                      if (file.size > 1048576) throw new Error('Archive file exceeds 1 MiB.');
                      const bundle = JSON.parse(await file.text()) as ArchiveBundle;
                      apply(
                        await importArchive(bundle),
                        'Archive imported; identical runs skipped.',
                      );
                    });
                  }}
                />
              </Field>
            )}
          </section>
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
                <h2>{archived ? 'Archived runs' : 'Saved runs'}</h2>
                <Badge>
                  {runs.length} / {archived ? query.data.archive_capacity : query.data.capacity}
                </Badge>
              </div>
              <div className="provider-actions">
                <label className="history-check">
                  <input
                    type="checkbox"
                    checked={filtered.length > 0 && selectedIds.length === filtered.length}
                    onChange={(e) =>
                      setChecked(e.target.checked ? filtered.map((run) => run.run_id) : [])
                    }
                  />
                  Select matching runs
                </label>
                <button
                  type="button"
                  className="button secondary"
                  disabled={!selectedIds.length || busy}
                  onClick={() =>
                    void action(async () => {
                      if (!archived) {
                        apply(await archiveRuns(selectedIds), 'Selected runs archived.');
                        return;
                      }
                      const bundle = await exportArchive(selectedIds);
                      const url = URL.createObjectURL(
                        new Blob([JSON.stringify(bundle)], { type: 'application/json' }),
                      );
                      const link = document.createElement('a');
                      link.href = url;
                      link.download = 'studio-run-archive.json';
                      link.click();
                      setTimeout(() => URL.revokeObjectURL(url), 1000);
                      setSuccess('Archive export downloaded. Protect the plaintext file.');
                    })
                  }
                >
                  {archived ? <Download size={16} /> : <Archive size={16} />}
                  {archived ? 'Export selected' : 'Archive selected'} ({selectedIds.length})
                </button>
              </div>
              {!filtered.length ? (
                <p className="form-description">No matching saved runs.</p>
              ) : (
                <div className="knowledge-documents">
                  {filtered.map((run) => (
                    <div className="history-row" key={run.run_id}>
                      <input
                        type="checkbox"
                        aria-label={`Select run ${run.run_id}`}
                        checked={checked.includes(run.run_id)}
                        onChange={(e) =>
                          setChecked((previous) =>
                            e.target.checked
                              ? [...previous, run.run_id]
                              : previous.filter((id) => id !== run.run_id),
                          )
                        }
                      />
                      <button
                        type="button"
                        className="knowledge-document evaluation-review-row"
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
                    </div>
                  ))}
                </div>
              )}
            </section>
            {selected ? (
              <RunDetails
                key={selected}
                id={selected}
                archived={archived}
                onArchived={() => {
                  setSelected('');
                  setChecked([]);
                  setSuccess('Stored run archived.');
                }}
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
