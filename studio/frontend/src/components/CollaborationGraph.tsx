import { ArrowRight, Plus, X } from 'lucide-react';
import { useId, useState } from 'react';
import type { CollaborationAssignment, WorkflowEdge } from '../api/client';
import { Field, FormMessage } from './forms';
import { graphLevels, presetEdges } from './workflowGraph';
import './CollaborationGraph.css';

export type GraphRole = Pick<CollaborationAssignment, 'role' | 'agent'> & {
  status?: 'Ready' | 'Blocked' | 'Complete' | 'Attempted';
};

function label(role: GraphRole | undefined, index: number) {
  return role?.role.trim() || `Role ${index + 1}`;
}
function truncate(value: string, max: number) {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

export function CollaborationGraph({
  roles,
  edges,
}: {
  roles: GraphRole[];
  edges: WorkflowEdge[];
}) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const levels = graphLevels(roles.length, edges);
  if (!levels) return <FormMessage error="Invalid workflow graph" />;
  const columns = Math.max(...levels, 0) + 1;
  const rows = Array.from({ length: columns }, (_, level) =>
    levels.flatMap((value, index) => (value === level ? [index] : [])),
  );
  const height = Math.max(...rows.map((row) => row.length), 1) * 108 + 48;
  const width = columns * 218 + 20;
  const positions = levels.map((level, index) => {
    const row = rows[level] ?? [];
    return {
      x: 20 + level * 218,
      y: (height - row.length * 108) / 2 + row.indexOf(index) * 108 + 10,
    };
  });
  return (
    <figure className="collaboration-graph">
      <div className="collaboration-graph-scroll">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          width={width}
          height={height}
          role="img"
          aria-label="Workflow dependency diagram"
        >
          <defs>
            <marker id={id} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
              <path d="M0 0 L8 4 L0 8 Z" className="graph-arrow" />
            </marker>
            <clipPath id={`${id}-label`}>
              <rect x="12" y="7" width="144" height="64" />
            </clipPath>
          </defs>
          {edges.map(({ source, target }) => {
            const from = positions[source];
            const to = positions[target];
            if (!from || !to) return null;
            const skipsLevel = (levels[target] ?? 0) - (levels[source] ?? 0) > 1;
            const path = skipsLevel
              ? `M ${from.x + 166} ${from.y + 39} H ${from.x + 181} V 12 H ${to.x - 18} V ${to.y + 39} H ${to.x - 4}`
              : `M ${from.x + 166} ${from.y + 39} C ${from.x + 196} ${from.y + 39}, ${to.x - 28} ${to.y + 39}, ${to.x - 4} ${to.y + 39}`;
            return (
              <path
                key={`${source}:${target}`}
                d={path}
                className="graph-edge"
                markerEnd={`url(#${id})`}
              />
            );
          })}
          {roles.map((role, index) => {
            const position = positions[index];
            if (!position) return null;
            return (
              // biome-ignore lint/suspicious/noArrayIndexKey: graph nodes are fixed role slots
              <g key={`role-${index}`} transform={`translate(${position.x},${position.y})`}>
                <title>
                  {label(role, index)} · {role.agent}
                </title>
                <rect
                  width="166"
                  height="78"
                  rx="9"
                  className={`graph-node graph-node-${(role.status ?? 'Ready').toLowerCase()}`}
                />
                <text x="12" y="23" className="graph-role" clipPath={`url(#${id}-label)`}>
                  {truncate(label(role, index), 19)}
                </text>
                <text x="12" y="42" className="graph-agent" clipPath={`url(#${id}-label)`}>
                  {truncate(role.agent || 'Select agent', 22)}
                </text>
                <text x="12" y="62" className="graph-status">
                  {role.status ?? `Role ${index + 1}`}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <figcaption>
        {edges.length ? (
          <ul className="graph-edge-list">
            {edges.map(({ source, target }) => (
              <li key={`${source}:${target}`}>
                {label(roles[source], source)} <ArrowRight size={13} aria-hidden="true" />{' '}
                {label(roles[target], target)}
              </li>
            ))}
          </ul>
        ) : (
          'No dependencies — roles are independent.'
        )}
      </figcaption>
    </figure>
  );
}

export function GraphEditor({
  roles,
  edges,
  disabled,
  onChange,
}: {
  roles: GraphRole[];
  edges: WorkflowEdge[];
  disabled: boolean;
  onChange: (edges: WorkflowEdge[]) => void;
}) {
  const [source, setSource] = useState('0');
  const [target, setTarget] = useState('1');
  const [error, setError] = useState<string>();
  const validSource = Number(source) < roles.length ? source : '0';
  const validTarget = Number(target) < roles.length ? target : '1';
  return (
    <section className="collaboration-handoff">
      <div>
        <h3>Visual workflow</h3>
        <p className="form-description">
          Connect roles to define reviewed handoffs. A downstream role waits for all required
          predecessors to complete. Nothing runs automatically.
        </p>
      </div>
      <div className="graph-presets">
        {(
          [
            ['independent', 'Independent'],
            ['sequence', 'Sequential'],
            ['fan-out', 'Producer → reviewers'],
            ['fan-in', 'Contributors → reviewer'],
          ] as const
        ).map(([preset, title]) => (
          <button
            key={preset}
            type="button"
            className="button secondary"
            disabled={disabled}
            onClick={() => {
              onChange(presetEdges(roles.length, preset));
              setError(undefined);
            }}
          >
            {title}
          </button>
        ))}
      </div>
      <CollaborationGraph roles={roles} edges={edges} />
      <div className="graph-controls">
        <Field label="Handoff from">
          <select
            value={validSource}
            disabled={disabled}
            onChange={(event) => {
              setSource(event.target.value);
              setError(undefined);
            }}
          >
            {roles.map((role, index) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: fixed role slots are the edge identifiers
              <option value={index} key={`source-${index}`}>
                {label(role, index)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Handoff to">
          <select
            value={validTarget}
            disabled={disabled}
            onChange={(event) => {
              setTarget(event.target.value);
              setError(undefined);
            }}
          >
            {roles.map((role, index) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: fixed role slots are the edge identifiers
              <option value={index} key={`target-${index}`}>
                {label(role, index)}
              </option>
            ))}
          </select>
        </Field>
        <button
          className="button secondary"
          type="button"
          disabled={disabled}
          onClick={() => {
            const next = [...edges, { source: Number(validSource), target: Number(validTarget) }];
            if (next.length > 6 || !graphLevels(roles.length, next)) {
              setError('A handoff must be unique, connect distinct roles and avoid cycles.');
              return;
            }
            onChange(next);
            setError(undefined);
          }}
        >
          <Plus size={16} /> Add handoff
        </button>
      </div>
      <FormMessage error={error} />
      {edges.length > 0 && (
        <ul className="graph-connections">
          {edges.map((edge) => (
            <li key={`${edge.source}:${edge.target}`}>
              <span>
                {label(roles[edge.source], edge.source)} → {label(roles[edge.target], edge.target)}
              </span>
              <button
                type="button"
                className="button secondary"
                disabled={disabled}
                aria-label={`Remove handoff from ${label(roles[edge.source], edge.source)} to ${label(roles[edge.target], edge.target)}`}
                onClick={() => {
                  onChange(edges.filter((item) => item !== edge));
                  setError(undefined);
                }}
              >
                <X size={15} /> Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
