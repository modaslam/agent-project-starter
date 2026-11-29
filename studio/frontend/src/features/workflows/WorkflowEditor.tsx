import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Plus, X } from 'lucide-react';
import { useState } from 'react';
import type { WorkflowEdge, WorkflowPosition } from '../../api/client';
import { Field, FormMessage } from '../../components/forms';
import {
  boundPosition,
  graphLevels,
  presetEdges,
  roleLabel,
  type WorkflowLayout,
  type WorkflowRole,
  workflowGeometry,
} from './graphLayout';
import { WorkflowGraph } from './WorkflowGraph';

const layoutDirections = [
  { label: 'left', icon: ArrowLeft, dx: -16, dy: 0 },
  { label: 'up', icon: ArrowUp, dx: 0, dy: -16 },
  { label: 'down', icon: ArrowDown, dx: 0, dy: 16 },
  { label: 'right', icon: ArrowRight, dx: 16, dy: 0 },
] as const;

export function WorkflowEditor({
  roles,
  edges,
  layout,
  disabled,
  onChange,
  onLayoutChange,
}: {
  roles: WorkflowRole[];
  edges: WorkflowEdge[];
  layout: WorkflowLayout;
  disabled: boolean;
  onChange: (edges: WorkflowEdge[]) => void;
  onLayoutChange: (layout: WorkflowLayout) => void;
}) {
  const [source, setSource] = useState('0');
  const [target, setTarget] = useState('1');
  const [error, setError] = useState<string>();
  const [layoutRole, setLayoutRole] = useState(0);
  const validSource = Number(source) < roles.length ? source : '0';
  const validTarget = Number(target) < roles.length ? target : '1';
  const positionSlot = layoutRole < roles.length ? layoutRole : 0;
  const position = workflowGeometry(roles.length, edges, layout)?.positions[positionSlot];

  function moveRole(slot: number, next: WorkflowPosition) {
    setLayoutRole(slot);
    onLayoutChange(roles.map((_, index) => (slot === index ? next : (layout?.[index] ?? null))));
  }

  return (
    <section className="workflow-role workflow-editor">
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
      <WorkflowGraph
        roles={roles}
        edges={edges}
        layout={layout}
        onMove={disabled ? undefined : moveRole}
      />
      <p className="form-description">
        Drag a role or use the position controls to arrange the diagram.
      </p>
      <div className="graph-position-controls">
        <Field label="Role to move">
          <select
            value={positionSlot}
            disabled={disabled}
            onChange={(event) => setLayoutRole(Number(event.target.value))}
          >
            {roles.map((role, index) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: the layout tracks fixed role slots
              <option value={index} key={index}>
                {roleLabel(role, index)}
              </option>
            ))}
          </select>
        </Field>
        {layoutDirections.map(({ label, icon: Icon, dx, dy }) => {
          const next = position && boundPosition(position.x + dx, position.y + dy);
          const canMove = position && next && (next.x !== position.x || next.y !== position.y);
          return (
            <button
              key={label}
              type="button"
              className="button secondary"
              aria-label={`Move role ${label}`}
              disabled={disabled || !canMove}
              onClick={() => {
                if (next) moveRole(positionSlot, next);
              }}
            >
              <Icon size={16} aria-hidden="true" />
            </button>
          );
        })}
        <button
          type="button"
          className="button secondary"
          disabled={disabled || !layout}
          onClick={() => onLayoutChange(null)}
        >
          Reset layout
        </button>
      </div>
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
