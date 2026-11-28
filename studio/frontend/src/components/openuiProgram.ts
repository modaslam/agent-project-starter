import { parseStructuredResponse, type Component } from './structuredResponse';

// Only literal arguments and named child references are accepted. The model
// describes a bounded component tree, not executable application behavior.
const reference = /^c(?:[1-9]|1[0-9]|2[0-4])$/;
const statement = /^(c(?:[1-9]|1[0-9]|2[0-4]))\s*=\s*([A-Z][a-zA-Z]*)\((.*)\)$/;
const root = /^root\s*=\s*Report\((.*)\)$/;
const args = (value: string): unknown[] => JSON.parse(`[${value}]`);
const encode = (values: unknown[]) => values.map((value) => JSON.stringify(value)).join(',');
const label = (value: unknown): value is string =>
  typeof value === 'string' && !!value.trim() && value.length <= 120;
const text = (value: unknown): value is string => typeof value === 'string' && value.length <= 2000;

type Leaf = { kind: 'leaf'; code: string };
type Container = {
  kind: 'container';
  name: 'Group' | 'Grid' | 'Tabs';
  title: string;
  refs: string[];
  labels?: string[];
};
type Node = Leaf | Container;
function stringList(
  value: unknown,
  min: number,
  max: number,
  check: (value: unknown) => value is string,
): value is string[] {
  return Array.isArray(value) && value.length >= min && value.length <= max && value.every(check);
}
function referenceArgs(value: string, max: number) {
  const match = value.match(/^(.*),\s*\[([^\]]*)\]\s*$/);
  if (!match?.[1] || !match[2]) return null;
  const refs = match[2].split(',').map((name) => name.trim());
  if (
    refs.length > max ||
    !refs.every((name) => reference.test(name)) ||
    new Set(refs).size !== refs.length
  )
    return null;
  return { values: args(match[1]), refs };
}
function legacyLeaf(name: string, values: unknown[]): Component | null {
  const [title, a, b] = values;
  let raw: unknown;
  if (name === 'Section' && values.length === 2) raw = { type: 'text', title, text: a };
  else if (name === 'Metric' && values.length === 3)
    raw = { type: 'card', title, value: a, detail: b };
  else if (name === 'Table' && values.length === 3)
    raw = { type: 'table', title, columns: a, rows: b };
  else if (
    name === 'Chart' &&
    values.length === 3 &&
    Array.isArray(a) &&
    Array.isArray(b) &&
    a.length === b.length
  )
    raw = { type: 'chart', title, items: a.map((label, index) => ({ label, value: b[index] })) };
  else if (
    name === 'FollowUp' &&
    values.length === 3 &&
    Array.isArray(a) &&
    Array.isArray(b) &&
    a.length === b.length
  )
    raw = {
      type: 'form',
      title,
      fields: a.map((label, index) => ({
        label,
        kind: Array.isArray(b[index]) && b[index].length ? 'select' : 'text',
        options: b[index],
      })),
    };
  else return null;
  return (
    parseStructuredResponse(
      JSON.stringify({ version: 1, title: 'Validation', summary: '', components: [raw] }),
    )?.components[0] ?? null
  );
}
function canonical(value: Component): string {
  switch (value.type) {
    case 'text':
      return `Section(${encode([value.title, value.text])})`;
    case 'card':
      return `Metric(${encode([value.title, value.value, value.detail])})`;
    case 'table':
      return `Table(${encode([value.title, value.columns, value.rows])})`;
    case 'chart':
      return `Chart(${encode([value.title, value.items.map((item) => item.label), value.items.map((item) => item.value)])})`;
    case 'form':
      return `FollowUp(${encode([value.title, value.fields.map((field) => field.label), value.fields.map((field) => field.options)])})`;
  }
}
function parseNode(name: string, argument: string): Node | null {
  if (name === 'Group' || name === 'Grid' || name === 'Tabs') {
    const result = referenceArgs(argument, 8);
    if (!result || !label(result.values[0])) return null;
    if (name === 'Tabs') {
      const labels = result.values[1];
      if (
        result.values.length !== 2 ||
        !stringList(labels, 1, 8, label) ||
        labels.length !== result.refs.length ||
        new Set(labels).size !== labels.length
      )
        return null;
      return { kind: 'container', name, title: result.values[0], refs: result.refs, labels };
    }
    if (result.values.length !== 1) return null;
    return { kind: 'container', name, title: result.values[0], refs: result.refs };
  }
  const values = args(argument);
  const [title, a, b] = values;
  if (!label(title)) return null;
  if (
    (name === 'List' || name === 'Checklist') &&
    values.length === 2 &&
    stringList(a, 1, 20, text) &&
    a.every((item) => item.trim()) &&
    (name !== 'Checklist' || new Set(a).size === a.length)
  )
    return { kind: 'leaf', code: `${name}(${encode(values)})` };
  if (
    name === 'Callout' &&
    values.length === 3 &&
    text(a) &&
    typeof b === 'string' &&
    ['info', 'success', 'warning'].includes(b)
  )
    return { kind: 'leaf', code: `Callout(${encode(values)})` };
  if (
    name === 'Progress' &&
    values.length === 3 &&
    typeof a === 'number' &&
    Number.isFinite(a) &&
    a >= 0 &&
    a <= 100 &&
    text(b)
  )
    return { kind: 'leaf', code: `Progress(${encode(values)})` };
  const value = legacyLeaf(name, values);
  return value ? { kind: 'leaf', code: canonical(value) } : null;
}

export function validateOpenUI(raw: string, streaming = false): string | null {
  if (raw.length > 65536) return null;
  const lines = raw.split(/\r?\n/);
  if (streaming && !raw.endsWith('\n')) lines.pop();
  const statements = lines.map((line) => line.trim()).filter(Boolean);
  if (statements.length === 0 || statements.length > 25) return null;
  const head = statements[0]?.match(root);
  if (!head?.[1]) return null;
  try {
    const tree = referenceArgs(head[1], 12);
    if (tree?.values.length !== 2 || !label(tree.values[0]) || !text(tree.values[1])) return null;
    const nodes = new Map<string, Node>();
    for (const line of statements.slice(1)) {
      const match = line.match(statement);
      if (!match?.[1] || !match[2] || match[3] === undefined || nodes.has(match[1])) return null;
      const node = parseNode(match[2], match[3]);
      if (!node) return null;
      nodes.set(match[1], node);
    }
    const claimed = new Set<string>();
    for (const ref of [
      ...tree.refs,
      ...Array.from(nodes.values()).flatMap((node) => (node.kind === 'container' ? node.refs : [])),
    ]) {
      if (claimed.has(ref)) return null;
      claimed.add(ref);
    }
    if (claimed.size > 24) return null;
    const visible = tree.refs.filter((name) => nodes.has(name));
    const output: string[] = [];
    const visited = new Set<string>();
    for (const name of visible) {
      const node = nodes.get(name);
      if (!node) return null;
      visited.add(name);
      if (node.kind === 'leaf') {
        output.push(`${name} = ${node.code}`);
        continue;
      }
      const children = node.refs.filter((ref) => nodes.has(ref));
      const labels = node.labels?.filter((_, index) => nodes.has(node.refs[index] ?? ''));
      if (!streaming && children.length !== node.refs.length) return null;
      output.push(
        `${name} = ${node.name}(${encode(labels ? [node.title, labels] : [node.title])},[${children.join(',')}])`,
      );
      for (const ref of children) {
        const child = nodes.get(ref);
        if (child?.kind !== 'leaf' || visited.has(ref)) return null;
        visited.add(ref);
        output.push(`${ref} = ${child.code}`);
      }
    }
    if (
      !streaming &&
      (visible.length !== tree.refs.length ||
        visited.size !== nodes.size ||
        visited.size !== claimed.size)
    )
      return null;
    return [`root = Report(${encode(tree.values)},[${visible.join(',')}])`, ...output].join('\n');
  } catch {
    return null;
  }
}
