import { ArrowRight } from 'lucide-react';
import { type KeyboardEvent, type PointerEvent, useId, useRef } from 'react';
import type { WorkflowEdge, WorkflowPosition } from '../../api/client';
import { FormMessage } from '../../components/forms';
import {
  boundPosition,
  canvasPadding,
  nodeHeight,
  nodeWidth,
  roleLabel,
  type WorkflowLayout,
  type WorkflowRole,
  workflowGeometry,
} from './graphLayout';
import './WorkflowGraph.css';

function truncate(value: string, max: number) {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

function positionedEdge(from: WorkflowPosition, to: WorkflowPosition) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  if (Math.abs(dx) / nodeWidth >= Math.abs(dy) / nodeHeight) {
    const direction = dx >= 0 ? 1 : -1;
    const x = from.x + (direction === 1 ? nodeWidth : 0);
    const end = to.x + (direction === 1 ? 0 : nodeWidth) - direction * 4;
    const middle = (x + end) / 2;
    const y = from.y + nodeHeight / 2;
    const endY = to.y + nodeHeight / 2;
    return `M ${x} ${y} C ${middle} ${y}, ${middle} ${endY}, ${end} ${endY}`;
  }
  const direction = dy >= 0 ? 1 : -1;
  const y = from.y + (direction === 1 ? nodeHeight : 0);
  const end = to.y + (direction === 1 ? 0 : nodeHeight) - direction * 4;
  const middle = (y + end) / 2;
  const x = from.x + nodeWidth / 2;
  const endX = to.x + nodeWidth / 2;
  return `M ${x} ${y} C ${x} ${middle}, ${endX} ${middle}, ${endX} ${end}`;
}

type Drag = {
  pointerId: number;
  index: number;
  origin: WorkflowPosition;
  clientX: number;
  clientY: number;
  maxX: number;
  maxY: number;
};

export function WorkflowGraph({
  roles,
  edges,
  layout = null,
  onMove,
  selected,
  onSelect,
}: {
  roles: WorkflowRole[];
  edges: WorkflowEdge[];
  layout?: WorkflowLayout;
  onMove?: (index: number, position: WorkflowPosition) => void;
  selected?: number;
  onSelect?: (index: number) => void;
}) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const drag = useRef<Drag | null>(null);
  const geometry = workflowGeometry(roles.length, edges, layout, !!onMove);
  if (!geometry) return <FormMessage error="Invalid workflow graph" />;
  const { levels, positions, width, height } = geometry;

  function move(event: PointerEvent<SVGGElement>) {
    const active = drag.current;
    if (active?.pointerId !== event.pointerId) return;
    const position = boundPosition(
      Math.min(active.maxX, active.origin.x + event.clientX - active.clientX),
      Math.min(active.maxY, active.origin.y + event.clientY - active.clientY),
    );
    const previous = positions[active.index];
    if (previous && (previous.x !== position.x || previous.y !== position.y)) {
      onMove?.(active.index, position);
    }
  }

  function stopDrag(event: PointerEvent<SVGGElement>) {
    if (drag.current?.pointerId === event.pointerId) drag.current = null;
  }

  return (
    <figure className="workflow-graph">
      <div className="workflow-graph-scroll">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          width={width}
          height={height}
          role={selected === undefined ? 'img' : 'group'}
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
            const path =
              layout?.[source] || layout?.[target]
                ? positionedEdge(from, to)
                : skipsLevel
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
              <g
                // biome-ignore lint/suspicious/noArrayIndexKey: graph nodes are fixed role slots
                key={`role-${index}`}
                transform={`translate(${position.x},${position.y})`}
                className={
                  onMove ? 'graph-role-draggable' : onSelect ? 'graph-role-selectable' : undefined
                }
                data-role-slot={index}
                {...(onSelect && {
                  role: 'button',
                  tabIndex: 0,
                  'aria-label': `Inspect ${roleLabel(role, index)} · ${role.status ?? 'Ready'}`,
                  'aria-pressed': selected === index,
                  onClick: () => onSelect(index),
                  onKeyDown: (event: KeyboardEvent<SVGGElement>) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      onSelect(index);
                    }
                  },
                })}
                {...(onMove && {
                  onPointerDown: (event: PointerEvent<SVGGElement>) => {
                    if (event.button !== 0 || drag.current) return;
                    drag.current = {
                      pointerId: event.pointerId,
                      index,
                      origin: position,
                      clientX: event.clientX,
                      clientY: event.clientY,
                      maxX: width - nodeWidth - canvasPadding,
                      maxY: height - nodeHeight - canvasPadding,
                    };
                    event.currentTarget.setPointerCapture(event.pointerId);
                  },
                  onPointerMove: move,
                  onPointerUp: (event: PointerEvent<SVGGElement>) => {
                    move(event);
                    stopDrag(event);
                  },
                  onLostPointerCapture: stopDrag,
                  onPointerCancel: stopDrag,
                })}
              >
                <title>
                  {roleLabel(role, index)} · {role.agent}
                </title>
                <rect
                  width={nodeWidth}
                  height={nodeHeight}
                  rx="9"
                  className={`graph-node graph-node-${(role.status ?? 'Ready').toLowerCase()}${selected === index ? ' graph-node-selected' : ''}`}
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
