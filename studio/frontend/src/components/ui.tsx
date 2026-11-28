import {
  AlertCircle,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  CircleDot,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import type { Agent } from '../api/client';

export function Badge({
  tone = 'neutral',
  children,
}: {
  tone?: 'neutral' | 'green' | 'amber' | 'red' | 'blue';
  children: ReactNode;
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function ConfigBadge({ status }: { status: Agent['config_status'] }) {
  const label = { configured: 'Configured', default: 'Defaults', invalid: 'Needs attention' }[
    status
  ];
  return (
    <Badge tone={status === 'configured' ? 'green' : status === 'invalid' ? 'red' : 'neutral'}>
      {label}
    </Badge>
  );
}

export function CheckIcon({ status }: { status: 'PASS' | 'WARN' | 'FAIL' }) {
  if (status === 'PASS')
    return <CheckCircle2 className="check-icon green" size={19} aria-hidden="true" />;
  if (status === 'WARN')
    return <AlertTriangle className="check-icon amber" size={19} aria-hidden="true" />;
  return <AlertCircle className="check-icon red" size={19} aria-hidden="true" />;
}

export function Loading({ children = 'Loading workspace…' }: { children?: ReactNode }) {
  return (
    <div className="state-panel" role="status">
      <LoaderCircle size={22} className="spin" aria-hidden="true" />
      {children}
    </div>
  );
}

export function ErrorPanel({ onRetry, message }: { onRetry: () => void; message: string }) {
  return (
    <div className="state-panel error-panel" role="alert">
      <AlertCircle size={24} aria-hidden="true" />
      <div>
        <strong>{message}</strong>
        <p>Keep the local Studio backend running and retry.</p>
      </div>
      <button type="button" className="button secondary" onClick={onRetry}>
        <RefreshCw size={15} /> Retry
      </button>
    </div>
  );
}

export function AgentTable({
  agents,
  onManage,
}: {
  agents: Agent[];
  onManage?: (name: string) => void;
}) {
  if (!agents.length) return <div className="state-panel">No agents found.</div>;
  return (
    <section className="table-scroll" aria-label="Agent table">
      <table className="agent-table">
        <thead>
          <tr>
            <th scope="col">Agent</th>
            <th scope="col">Provider / model</th>
            <th scope="col">Tools</th>
            <th scope="col">Configuration</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {agents.map((agent) => (
            <tr key={agent.name}>
              <td>
                <div className="agent-identity">
                  <span className="agent-icon">
                    <CircleDot size={20} />
                  </span>
                  <div>
                    <strong>{agent.name}</strong>
                    <small>
                      {agent.source === 'builtin' ? 'Built-in definition' : 'Project definition'}
                      {agent.version ? ` · v${agent.version}` : ''}
                    </small>
                  </div>
                </div>
              </td>
              <td>
                <span className="provider-label">{agent.provider ?? '—'}</span>
                <small>
                  {agent.model ??
                    (agent.provider === 'demo' ? 'Scripted offline' : 'Model not displayed')}
                </small>
              </td>
              <td>{agent.tool_count ?? '—'}</td>
              <td>
                <ConfigBadge status={agent.config_status} />
              </td>
              <td>
                <div className="agent-actions">
                  {agent.source === 'project' && agent.config_status === 'configured' && (
                    <Link
                      className="text-link"
                      to={`/agents/${encodeURIComponent(agent.name)}/edit`}
                    >
                      Edit
                    </Link>
                  )}
                  <Link
                    className="text-link"
                    to={`/readiness?agent=${encodeURIComponent(agent.name)}`}
                  >
                    Check <ArrowUpRight size={14} aria-hidden="true" />
                  </Link>
                  {agent.source === 'project' && onManage && (
                    <button
                      type="button"
                      className="text-link"
                      onClick={() => onManage(agent.name)}
                    >
                      Manage
                    </button>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
