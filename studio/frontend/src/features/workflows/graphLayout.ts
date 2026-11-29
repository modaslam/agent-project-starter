import type { CollaborationAssignment, WorkflowEdge } from '../../api/client';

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
