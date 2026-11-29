import type { CollaborationAssignment, WorkflowEdge, WorkflowPosition } from '../../api/client';

export type WorkflowLayout = (WorkflowPosition | null)[] | null;
export const nodeWidth = 166;
export const nodeHeight = 78;
export const canvasPadding = 20;

// Match the coordinate bounds in the Studio API contract.
export function boundPosition(x: number, y: number): WorkflowPosition {
  return {
    x: Math.min(704, Math.max(0, Math.round(x))),
    y: Math.min(416, Math.max(0, Math.round(y))),
  };
}

export function resizeLayout(layout: WorkflowLayout, count: number): WorkflowLayout {
  if (!layout) return null;
  const next = Array.from({ length: count }, (_, index) => layout[index] ?? null);
  return next.some((position) => position !== null) ? next : null;
}

export type WorkflowRole = Pick<CollaborationAssignment, 'role' | 'agent'> & {
  status?: 'Ready' | 'Blocked' | 'Complete' | 'Attempted';
};

export function roleLabel(role: WorkflowRole | undefined, index: number) {
  return role?.role.trim() || `Role ${index + 1}`;
}

// Longest-predecessor depth gives a deterministic left-to-right DAG layout.
export function graphLevels(count: number, edges: WorkflowEdge[]): number[] | null {
  const levels = Array<number>(count).fill(0);
  const incoming = Array<number>(count).fill(0);
  const outgoing = Array.from({ length: count }, () => [] as number[]);
  const seen = new Set<string>();
  for (const { source, target } of edges) {
    const key = `${source}:${target}`;
    if (
      !Number.isInteger(source) ||
      !Number.isInteger(target) ||
      source < 0 ||
      target < 0 ||
      source >= count ||
      target >= count ||
      source === target ||
      seen.has(key)
    )
      return null;
    seen.add(key);
    incoming[target] = (incoming[target] ?? 0) + 1;
    outgoing[source]?.push(target);
  }
  const ready = incoming.flatMap((degree, index) => (degree === 0 ? [index] : []));
  let visited = 0;
  while (ready.length) {
    const source = ready.shift();
    if (source === undefined) break;
    visited += 1;
    for (const target of outgoing[source] ?? []) {
      levels[target] = Math.max(levels[target] ?? 0, (levels[source] ?? 0) + 1);
      incoming[target] = (incoming[target] ?? 0) - 1;
      if (incoming[target] === 0) ready.push(target);
    }
  }
  return visited === count ? levels : null;
}

export function workflowGeometry(
  count: number,
  edges: WorkflowEdge[],
  layout: WorkflowLayout,
  editable = false,
) {
  const levels = graphLevels(count, edges);
  if (!levels) return null;
  const columns = Math.max(...levels, 0) + 1;
  const rows = Array.from({ length: columns }, (_, level) =>
    levels.flatMap((value, index) => (value === level ? [index] : [])),
  );
  const autoHeight = Math.max(...rows.map((row) => row.length), 1) * 108 + 48;
  const positions = levels.map((level, index) => {
    const row = rows[level] ?? [];
    return (
      layout?.[index] ?? {
        x: canvasPadding + level * 218,
        y: (autoHeight - row.length * 108) / 2 + row.indexOf(index) * 108 + 10,
      }
    );
  });
  return {
    levels,
    positions,
    width: Math.max(
      columns * 218 + canvasPadding,
      editable ? 456 : 0,
      ...positions.map(({ x }) => x + nodeWidth + canvasPadding),
    ),
    height: Math.max(
      autoHeight,
      editable ? 264 : 0,
      ...positions.map(({ y }) => y + nodeHeight + canvasPadding),
    ),
  };
}

export function presetEdges(
  count: number,
  preset: 'independent' | 'sequence' | 'fan-in' | 'fan-out',
): WorkflowEdge[] {
  if (preset === 'independent') return [];
  return Array.from({ length: count - 1 }, (_, index) => ({
    source: preset === 'fan-out' ? 0 : index,
    target: preset === 'fan-in' ? count - 1 : index + 1,
  }));
}
