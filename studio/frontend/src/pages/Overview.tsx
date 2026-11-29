import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Database,
  FolderGit2,
  Layers3,
  ShieldCheck,
  Terminal,
  Workflow,
} from 'lucide-react';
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
          <span className="eyebrow">WORKSPACE / OVERVIEW</span>
          <h1>Your agent workspace</h1>
          <p>Inspect your agents, check configuration and keep your local runtime ready.</p>
        </div>
        <Link className="button primary" to="/readiness">
          <ShieldCheck size={18} /> Run readiness check <ArrowRight size={16} />
        </Link>
      </div>
      <section className="workspace-banner" aria-label="Active workspace">
        <div className="banner-icon">
          <FolderGit2 size={29} />
        </div>
        <div>
          <span className="eyebrow">ACTIVE PROJECT</span>
          <h2>{workspace.name}</h2>
          <p>Repository-based agents · Shared Python runtime · Local workspace</p>
        </div>
        <Badge tone={workspace.environment_status === 'ready' ? 'green' : 'red'}>
          <span className="status-dot" />
          {workspace.environment_status === 'ready'
            ? 'Environment readable'
            : 'Environment invalid'}
        </Badge>
      </section>
      <div className="stats-grid">
        <article className="stat-card">
          <span className="metric-icon blue-tint">
            <Bot size={21} />
          </span>
          <span className="metric-label">Agent definitions</span>
          <strong className="metric-value">{workspace.agents.length}</strong>
          <span className="metric-foot">{configured} project configurations</span>
        </article>
        <article className="stat-card">
          <span className="metric-icon purple-tint">
            <Layers3 size={21} />
          </span>
          <span className="metric-label">Selected providers</span>
          <strong className="metric-value">{providers.size}</strong>
          <span className="metric-foot">
            {[...providers].join(', ') || 'No valid configurations'}
          </span>
        </article>
        <article className="stat-card">
          <span className="metric-icon teal-tint">
            <Database size={21} />
          </span>
          <span className="metric-label">Persistent agents</span>
          <strong className="metric-value">{persistent}</strong>
          <span className="metric-foot">SQLite configured</span>
        </article>
      </div>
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
            <div>
              <h2>Getting started</h2>
              <p>Build with confidence</p>
            </div>
            <Workflow size={20} className="muted" />
          </div>
          <div className="step">
            <span className="step-icon done">
              <CheckCircle2 size={19} />
            </span>
            <div>
              <strong>Workspace discovered</strong>
              <p>Agent definitions are available to inspect.</p>
            </div>
          </div>
          <div className="step">
            <span className="step-icon">
              <ShieldCheck size={19} />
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
              <Terminal size={18} />
            </span>
            <div>
              <strong>Run through the CLI</strong>
              <p>Execution and evaluation remain in the shared runtime in this release.</p>
            </div>
          </div>
        </aside>
      </div>
      <div className="quiet-note">
        <ShieldCheck size={17} />
        <span>
          Local Studio · Agent management and readiness do not contact model providers or create
          runtime state.
        </span>
      </div>
    </>
  );
}
