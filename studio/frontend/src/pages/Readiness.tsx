import { AlertCircle, CheckCircle2, CircleHelp, RefreshCw, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { useReadiness, useWorkspace } from '../api/queries';
import { useVisibleAgents } from '../api/agentVisibility';
import { Badge, CheckIcon, ErrorPanel, Loading } from '../components/ui';

export function ReadinessPage() {
  const catalog = useWorkspace();
  const [params, setParams] = useSearchParams();
  const [includeDev, setIncludeDev] = useState(false);
  const requested = params.get('agent') ?? '';
  const names = useVisibleAgents(catalog.data?.agents, [requested]).map((agent) => agent.name);
  const name = names.includes(requested) ? requested : (names[0] ?? '');
  const query = useReadiness(name, includeDev);
  if (catalog.isError)
    return <ErrorPanel message="Workspace unavailable" onRetry={() => void catalog.refetch()} />;
  if (!catalog.data) return <Loading />;
  const report = query.data;
  const counts = { PASS: 0, WARN: 0, FAIL: 0 };
  for (const check of report?.checks ?? []) counts[check.status]++;
  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">WORKSPACE / READINESS</span>
          <h1>Runtime readiness</h1>
          <p>Doctor checks the selected agent locally, before you make a model request.</p>
        </div>
        <button
          type="button"
          className="button primary"
          disabled={!name || query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={17} className={query.isFetching ? 'spin' : ''} />{' '}
          {query.isFetching ? 'Running checks…' : 'Run checks'}
        </button>
      </div>
      <section className="card readiness-config">
        <div>
          <label htmlFor="agent-select">Agent</label>
          <select
            id="agent-select"
            value={name}
            onChange={(event) => setParams({ agent: event.target.value })}
          >
            {names.map((agent) => (
              <option key={agent} value={agent}>
                {agent}
              </option>
            ))}
          </select>
        </div>
        <label className="checkbox-label">
          <input
            type="checkbox"
            checked={includeDev}
            onChange={(event) => setIncludeDev(event.target.checked)}
          />{' '}
          Include developer tooling
        </label>
        <Badge tone="blue">Local only · no write probes</Badge>
      </section>
      {!name ? (
        <div className="state-panel">No agents found.</div>
      ) : query.isError ? (
        <ErrorPanel message="Readiness checks unavailable" onRetry={() => void query.refetch()} />
      ) : !report ? (
        <Loading>Running local checks…</Loading>
      ) : (
        <>
          <div
            className={`check-completion${query.isFetching ? ' checking' : ''}`}
            role="status"
            aria-live="polite"
          >
            {query.isFetching ? (
              <RefreshCw className="spin" size={18} />
            ) : (
              <CheckCircle2 size={18} />
            )}
            <div>
              <strong>{query.isFetching ? 'Running checks…' : 'Checks completed'}</strong>
              <span>
                Last checked:{' '}
                {new Date(report.checked_at).toLocaleString(undefined, {
                  year: 'numeric',
                  month: 'short',
                  day: 'numeric',
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit',
                  fractionalSecondDigits: 3,
                })}{' '}
                · {report.duration_ms.toLocaleString(undefined, { maximumFractionDigits: 2 })} ms
              </span>
            </div>
          </div>
          <div className="readiness-hero card" aria-live="polite">
            <span className={`readiness-symbol ${report.status === 'READY' ? 'ready' : 'blocked'}`}>
              {report.status === 'READY' ? <CheckCircle2 size={33} /> : <AlertCircle size={33} />}
            </span>
            <div>
              <span className="eyebrow">{report.agent.name}</span>
              <h2>{report.status === 'READY' ? 'Ready locally' : 'Needs attention'}</h2>
              <p>
                {report.status === 'READY'
                  ? 'No blocking issues in the local configuration.'
                  : 'Resolve the failed checks before executing the agent.'}
                {query.isFetching ? ' Refreshing…' : ''}
              </p>
            </div>
            <div className="readiness-counts">
              <div>
                <strong className="green">{counts.PASS}</strong>
                <span>Passed</span>
              </div>
              <div>
                <strong className="amber">{counts.WARN}</strong>
                <span>Warnings</span>
              </div>
              <div>
                <strong className="red">{counts.FAIL}</strong>
                <span>Failed</span>
              </div>
            </div>
          </div>
          <section className="card">
            <div className="card-heading">
              <div>
                <h2>Check results</h2>
                <p>
                  {report.checks.length} local checks ·{' '}
                  {report.agent.provider ?? 'Unknown provider'} ·{' '}
                  {report.agent.model ?? 'No model displayed'}
                </p>
              </div>
              <ShieldCheck size={21} className="muted" />
            </div>
            <div className="check-list">
              {report.checks.map((check) => (
                <div className="check-row" key={check.id}>
                  <CheckIcon status={check.status} />
                  <div>
                    <strong>
                      {check.code
                        .replaceAll('_', ' ')
                        .toLowerCase()
                        .replace(/^./, (char) => char.toUpperCase())}
                    </strong>
                    <p>{check.detail}</p>
                  </div>
                  <Badge
                    tone={
                      check.status === 'PASS' ? 'green' : check.status === 'WARN' ? 'amber' : 'red'
                    }
                  >
                    {check.status === 'PASS'
                      ? 'Passed'
                      : check.status === 'WARN'
                        ? 'Warning'
                        : 'Failed'}
                  </Badge>
                </div>
              ))}
            </div>
          </section>
          <section className="card notes-card">
            <h2>
              <CircleHelp size={20} /> What this check means
            </h2>
            <ul>
              {report.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </section>
        </>
      )}
    </>
  );
}
