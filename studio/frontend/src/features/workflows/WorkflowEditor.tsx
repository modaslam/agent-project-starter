import { Plus, X } from 'lucide-react';
import { useState } from 'react';
import type { WorkflowEdge } from '../../api/client';
import { Field, FormMessage } from '../../components/forms';
import { graphLevels, presetEdges, roleLabel, type WorkflowRole } from './graphLayout';
import { WorkflowGraph } from './WorkflowGraph';

export function WorkflowEditor({
  roles,
  edges,
  disabled,
  onChange,
}: {
  roles: WorkflowRole[];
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
      <WorkflowGraph roles={roles} edges={edges} />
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
                {roleLabel(role, index)}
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
                {roleLabel(role, index)}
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
                {roleLabel(roles[edge.source], edge.source)} →{' '}
                {roleLabel(roles[edge.target], edge.target)}
              </span>
              <button
                type="button"
                className="button secondary"
                disabled={disabled}
                aria-label={`Remove handoff from ${roleLabel(roles[edge.source], edge.source)} to ${roleLabel(roles[edge.target], edge.target)}`}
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
