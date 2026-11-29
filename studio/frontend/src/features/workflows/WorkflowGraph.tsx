import { ArrowRight } from 'lucide-react';
import { useId } from 'react';
import type { WorkflowEdge } from '../../api/client';
import { FormMessage } from '../../components/forms';
import { graphLevels, roleLabel, type WorkflowRole } from './graphLayout';
import './WorkflowGraph.css';

function truncate(value: string, max: number) {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

export function WorkflowGraph({ roles, edges }: { roles: WorkflowRole[]; edges: WorkflowEdge[] }) {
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
    <figure className="workflow-graph">
      <div className="workflow-graph-scroll">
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
                  {roleLabel(role, index)} · {role.agent}
                </title>
                <rect
                  width="166"
                  height="78"
                  rx="9"
                  className={`graph-node graph-node-${(role.status ?? 'Ready').toLowerCase()}`}
                />
                <text x="12" y="23" className="graph-role" clipPath={`url(#${id}-label)`}>
                  {truncate(roleLabel(role, index), 19)}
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
                {roleLabel(roles[source], source)} <ArrowRight size={13} aria-hidden="true" />{' '}
                {roleLabel(roles[target], target)}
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
