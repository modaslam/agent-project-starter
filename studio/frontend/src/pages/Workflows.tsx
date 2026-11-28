import {
  BookOpen,
  Bot,
  AlertCircle,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  GitBranch,
  Play,
  RefreshCw,
  Square,
} from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { getRunRecord, type Agent, type PlaygroundRun } from '../api/client';
import { isActive, usePlaygroundRun, useWorkspace } from '../api/queries';
import { Field } from '../components/forms';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { type DiagramNode, WorkflowDiagram } from '../components/WorkflowDiagram';

function configurationNodes(agent: Agent): DiagramNode[] {
  const known = agent.config_status !== 'invalid';
  return [
    {
      id: 'agent',
      title: agent.name,
      subtitle: agent.source === 'builtin' ? 'Built-in agent' : 'Project agent',
      icon: Bot,
      tone: known ? 'blue' : 'red',
      description:
        'Registered agent definition and configuration metadata from the local workspace.',
      fields: [
        { label: 'Source', value: agent.source },
        { label: 'Version', value: agent.version ?? 'Unknown' },
        { label: 'Configuration', value: agent.config_status },
      ],
      link:
        agent.source === 'project' && agent.config_status === 'configured'
          ? { to: `/agents/${encodeURIComponent(agent.name)}/edit`, label: 'Edit agent' }
          : { to: `/readiness?agent=${encodeURIComponent(agent.name)}`, label: 'Check readiness' },
    },
    {
      id: 'provider',
      title: 'Provider & model',
      subtitle: agent.provider
        ? `${agent.provider} · ${agent.model ?? (agent.provider === 'demo' ? 'Offline' : 'Not configured')}`
        : 'Unknown',
      icon: Cpu,
      description:
        'Effective provider and model from the agent configuration. This is not a live connectivity check.',
      fields: [
        { label: 'Provider', value: agent.provider ?? 'Unknown' },
        {
          label: 'Model',
          value: agent.model ?? (agent.provider === 'demo' ? 'Scripted demo' : 'Not available'),
        },
      ],
      link: { to: '/providers', label: 'Manage providers' },
    },
    {
      id: 'knowledge',
      title: 'Reference knowledge',
      subtitle: 'Local notes · Optional',
      icon: BookOpen,
      description:
        'Agent-scoped notes can be searched locally and explicitly copied into a Playground prompt. No automatic attachment is implied by this diagram.',
      fields: [
        { label: 'Storage', value: 'Local plaintext notes' },
        { label: 'Retrieval', value: 'Manual selection' },
      ],
      link: known
        ? { to: `/knowledge?agent=${encodeURIComponent(agent.name)}`, label: 'Open knowledge' }
        : undefined,
    },
    {
      id: 'settings',
      title: 'Runtime settings',
      subtitle: 'Configuration only',
      icon: Database,
      description:
        'Configured CLI storage and registered tool count. Playground does not dispatch tools or use runtime storage.',
      fields: [
        { label: 'Storage backend', value: agent.storage ?? 'Unknown' },
        { label: 'Registered tool count', value: agent.tool_count?.toString() ?? 'Unknown' },
        { label: 'Playground', value: 'Text-only; no tool dispatch' },
      ],
    },
  ];
}

export function runNodes(run: PlaygroundRun): DiagramNode[] {
  return run.events.map((event, index) => {
    const finished = event.stage === 'finished';
    const title =
      event.stage === 'accepted'
        ? 'Run accepted'
        : event.stage === 'model_started'
          ? run.provider === 'demo'
            ? 'Scripted demo started'
            : 'Model request started'
          : event.stage === 'model_finished'
            ? run.provider === 'demo'
              ? 'Scripted demo ended'
              : 'Model request ended'
            : event.stage === 'cancel_requested'
              ? 'Cancellation requested'
              : 'Run finished';
    const previous = run.events[index - 1];
    return {
      id: `${index}-${event.stage}`,
      title,
      subtitle: `+${event.elapsed_ms.toFixed(2)} ms`,
      icon:
        event.stage === 'cancel_requested'
          ? Square
          : finished
            ? run.status === 'FAILED'
              ? AlertCircle
              : run.status === 'CANCELLED'
                ? Square
                : CheckCircle2
            : event.stage === 'model_started'
              ? Play
              : Clock,
      tone:
        event.stage === 'cancel_requested'
          ? 'amber'
          : finished
            ? run.status === 'COMPLETED'
              ? 'green'
              : run.status === 'FAILED'
                ? 'red'
                : 'neutral'
            : index === run.events.length - 1 && isActive(run)
              ? 'blue'
              : 'neutral',
      description:
        'Recorded Playground event. The diagram only shows events returned by the backend.',
      fields: [
        { label: 'Stage', value: event.stage },
        { label: 'Elapsed since start', value: `${event.elapsed_ms.toFixed(2)} ms` },
        ...(previous
          ? [
              {
                label: 'Since previous event',
                value: `${(event.elapsed_ms - previous.elapsed_ms).toFixed(2)} ms`,
              },
            ]
          : []),
        ...(finished ? [{ label: 'Outcome', value: run.outcome ?? run.status }] : []),
      ],
    };
  });
}

function ConfigurationView({
  selected,
  setSelected,
}: {
  selected: string;
  setSelected: (name: string) => void;
}) {
  const query = useWorkspace();
  if (query.isError)
    return <ErrorPanel message="Could not load agents" onRetry={() => void query.refetch()} />;
  if (!query.data) return <Loading />;
  const agent = query.data.agents.find((item) => item.name === selected) ?? query.data.agents[0];
  if (!agent) return <div className="state-panel">No agents available.</div>;
  return (
    <>
      <section className="card workflow-toolbar">
        <Field label="Agent">
          <select value={agent.name} onChange={(event) => setSelected(event.target.value)}>
            {query.data.agents.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
        </Field>
        <button
          className="button secondary"
          type="button"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={15} /> Refresh configuration
        </button>
      </section>
      <WorkflowDiagram
        key={agent.name}
        nodes={configurationNodes(agent)}
        label="Agent configuration diagram"
        layout="branches"
      />
      <p className="form-description">
        Connections illustrate configuration relationships, not an executable workflow or actual
        tool calls.
      </p>
    </>
  );
}

function ExecutionView({ runId }: { runId: string }) {
  const latest = usePlaygroundRun(!runId);
  const historical = useQuery({
    queryKey: ['run-record', runId],
    queryFn: ({ signal }) => getRunRecord(runId, signal),
    enabled: !!runId,
  });
  const query = runId ? historical : latest;
  if (query.isError)
    return (
      <ErrorPanel message="Could not load the latest run" onRetry={() => void query.refetch()} />
    );
  if (!query.data) return <Loading>Loading latest run…</Loading>;
  const run = query.data.run;
  return (
    <>
      <section className="card workflow-toolbar">
        <div>
          <h2>{runId ? 'Historical Playground run' : 'Latest Playground run'}</h2>
          <p>
            {run
              ? `${run.agent} · ${run.provider}${run.model ? ` · ${run.model}` : ''}`
              : 'No recent run available'}
          </p>
        </div>
        <div className="provider-actions">
          {run && (
            <Badge
              tone={
                run.status === 'COMPLETED'
                  ? 'green'
                  : run.status === 'FAILED'
                    ? 'red'
                    : isActive(run)
                      ? 'blue'
                      : 'neutral'
              }
            >
              {run.status}
            </Badge>
          )}
          <button
            type="button"
            className="button secondary"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            <RefreshCw size={15} /> Refresh run
          </button>
          <Link className="button secondary" to="/playground">
            Open Playground
          </Link>
          <Link className="button secondary" to="/history">
            Run history
          </Link>
          {runId && (
            <Link className="button secondary" to="/workflows">
              View latest
            </Link>
          )}
        </div>
      </section>
      {run ? (
        <>
          <div className="workflow-stats">
            <div className="card">
              <small>Elapsed time</small>
              <strong>{(run.elapsed_ms / 1000).toFixed(2)}s</strong>
            </div>
            <div className="card">
              <small>Input tokens</small>
              <strong>{run.input_tokens ?? '—'}</strong>
            </div>
            <div className="card">
              <small>Output tokens</small>
              <strong>{run.output_tokens ?? '—'}</strong>
            </div>
          </div>
          {run.events.length ? (
            <WorkflowDiagram
              key={run.run_id}
              nodes={runNodes(run)}
              label="Recorded execution diagram"
              layout="sequence"
            />
          ) : (
            <div className="state-panel">No events recorded yet.</div>
          )}
        </>
      ) : (
        <div className="card workflow-empty">
          <GitBranch size={30} />
          <h3>No execution to visualize</h3>
          <p>Run a prompt in Playground first, then return here to inspect the actual events.</p>
        </div>
      )}
      <p className="form-description">
        Events are polled only while the latest run is active. Terminal runs are available in local
        history according to your retention settings, or in the archive until explicitly deleted.
      </p>
    </>
  );
}

export function WorkflowsPage() {
  const [params] = useSearchParams();
  const runId = params.get('run') ?? '';
  const [view, setView] = useState<'configuration' | 'execution'>(
    runId ? 'execution' : 'configuration',
  );
  const [selected, setSelected] = useState('');
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Workflows</h1>
          <p>
            Explore agent configuration and recorded execution events visually, or design a
            collaboration.
          </p>
        </div>
        <Link className="button primary" to="/collaboration">
          <GitBranch size={16} /> Design collaboration
        </Link>
      </div>
      <fieldset className="workflow-switch" aria-label="Diagram view">
        <button
          type="button"
          aria-pressed={view === 'configuration'}
          onClick={() => setView('configuration')}
        >
          <GitBranch size={17} /> Agent configuration
        </button>
        <button
          type="button"
          aria-pressed={view === 'execution'}
          onClick={() => setView('execution')}
        >
          <Clock size={17} /> Latest execution
        </button>
      </fieldset>
      {view === 'configuration' ? (
        <ConfigurationView selected={selected} setSelected={setSelected} />
      ) : (
        <ExecutionView runId={runId} />
      )}
    </>
  );
}
