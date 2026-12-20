import { ArrowRight, CheckCircle2, ShieldCheck, Terminal } from 'lucide-react';
import { Link } from 'react-router';
import { useWorkspace } from '../api/queries';
import { useVisibleAgents } from '../api/agentVisibility';
import { AgentTable, Badge, ErrorPanel, Loading } from '../components/ui';

export function Overview() {
  const query = useWorkspace();
  const agents = useVisibleAgents(query.data?.agents);
  if (query.isError)
    return <ErrorPanel message="Workspace unavailable" onRetry={() => void query.refetch()} />;
  if (!query.data) return <Loading />;
  const workspace = { ...query.data, agents };
  const configured = workspace.agents.filter(
    (agent) => agent.config_status === 'configured',
  ).length;
  const providers = new Set(
    workspace.agents.flatMap((agent) => (agent.provider ? [agent.provider] : [])),
  );
  const persistent = workspace.agents.filter((agent) => agent.storage === 'sqlite').length;
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Overview</h1>
          <p>The agents in this repository, how they are configured, and what to check next</p>
        </div>
        <Link className="button primary" to="/readiness">
          Run readiness check <ArrowRight size={16} strokeWidth={1.5} aria-hidden="true" />
        </Link>
      </div>
      <section className="project-panel" aria-label="Active workspace">
        <div className="project-identity">
          <span className="eyebrow">Active project</span>
          <h2>{workspace.name}</h2>
          <Badge tone={workspace.environment_status === 'ready' ? 'green' : 'red'}>
            <span className="status-dot" />
            {workspace.environment_status === 'ready'
              ? 'Environment readable'
              : 'Environment invalid'}
          </Badge>
        </div>
        <div className="stats-grid">
          <article className="stat-card">
            <span className="metric-label">Agent definitions</span>
            <strong className="metric-value">{workspace.agents.length}</strong>
            <span className="metric-foot">{configured} project configurations</span>
          </article>
          <article className="stat-card">
            <span className="metric-label">Selected providers</span>
            <strong className="metric-value">{providers.size}</strong>
            <span className="metric-foot">
              {[...providers].join(', ') || 'No valid configurations'}
            </span>
          </article>
          <article className="stat-card">
            <span className="metric-label">Persistent agents</span>
            <strong className="metric-value">{persistent}</strong>
            <span className="metric-foot">SQLite configured</span>
          </article>
        </div>
      </section>
      <div className="overview-grid">
        <section className="card agent-card">
          <div className="card-heading">
            <div>
              <h2>Agents</h2>
              <p>Discovered from registered definitions and project scaffolds.</p>
            </div>
            <Link className="text-link" to="/agents">
              View all <ArrowRight size={15} />
            </Link>
          </div>
          <AgentTable agents={workspace.agents} />
        </section>
        <aside className="card next-card">
          <div className="card-heading">
            <h2>Getting started</h2>
          </div>
          <div className="step">
            <span className="step-icon done">
              <CheckCircle2 size={16} strokeWidth={1.5} />
            </span>
            <div>
              <strong>Workspace discovered</strong>
              <p>Agent definitions are available to inspect.</p>
            </div>
          </div>
          <div className="step">
            <span className="step-icon">
              <ShieldCheck size={16} strokeWidth={1.5} />
            </span>
            <div>
              <strong>Check agent readiness</strong>
              <p>Validate local context, credentials and settings.</p>
              <Link to="/readiness" className="text-link">
                Open Doctor <ArrowRight size={14} />
              </Link>
            </div>
          </div>
          <div className="step">
            <span className="step-icon">
              <Terminal size={16} strokeWidth={1.5} />
            </span>
            <div>
              <strong>Run through the CLI</strong>
              <p>Execution and evaluation remain in the shared runtime in this release.</p>
            </div>
          </div>
        </aside>
      </div>
      <div className="quiet-note">
        <ShieldCheck size={16} strokeWidth={1.5} />
        <span>
          Agent management and readiness do not contact model providers or create runtime state.
        </span>
      </div>
    </>
  );
}
