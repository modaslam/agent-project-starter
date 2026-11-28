// Closed, versioned presentation contract. No component accepts executable props.
type Field = { label: string; kind: 'text' | 'select'; options: string[] };
export type Component =
  | { type: 'text'; title: string; text: string }
  | { type: 'card'; title: string; value: string; detail: string }
  | { type: 'table'; title: string; columns: string[]; rows: string[][] }
  | { type: 'chart'; title: string; items: { label: string; value: number }[] }
  | { type: 'form'; title: string; fields: Field[] };
export type StructuredResponse = {
  version: 1;
  title: string;
  summary: string;
  components: Component[];
};

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
function keys(value: Record<string, unknown>, expected: string[]) {
  return (
    Object.keys(value).length === expected.length &&
    expected.every((key) => Object.hasOwn(value, key))
  );
}
function label(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= 120;
}
function text(value: unknown): value is string {
  return typeof value === 'string' && value.length <= 2000;
}
function list(value: unknown, min: number, max: number): value is unknown[] {
  return Array.isArray(value) && value.length >= min && value.length <= max;
}
function field(value: unknown): value is Field {
  return (
    record(value) &&
    keys(value, ['label', 'kind', 'options']) &&
    label(value.label) &&
    list(value.options, 0, 12) &&
    value.options.every(label) &&
    new Set(value.options).size === value.options.length &&
    ((value.kind === 'text' && value.options.length === 0) ||
      (value.kind === 'select' && value.options.length > 0))
  );
}
function component(value: unknown): value is Component {
  if (!record(value) || !label(value.title)) return false;
  switch (value.type) {
    case 'text':
      return keys(value, ['type', 'title', 'text']) && text(value.text);
    case 'card':
      return (
        keys(value, ['type', 'title', 'value', 'detail']) && text(value.value) && text(value.detail)
      );
    case 'table': {
      const columns = value.columns;
      return (
        keys(value, ['type', 'title', 'columns', 'rows']) &&
        list(columns, 1, 8) &&
        columns.every(label) &&
        list(value.rows, 0, 50) &&
        value.rows.every((row) => list(row, columns.length, columns.length) && row.every(text))
      );
    }
    case 'chart':
      return (
        keys(value, ['type', 'title', 'items']) &&
        list(value.items, 1, 20) &&
        value.items.every(
          (item) =>
            record(item) &&
            keys(item, ['label', 'value']) &&
            label(item.label) &&
            typeof item.value === 'number' &&
            Number.isFinite(item.value) &&
            Math.abs(item.value) <= 1e12,
        )
      );
    case 'form':
      return (
        keys(value, ['type', 'title', 'fields']) &&
        list(value.fields, 1, 8) &&
        value.fields.every(field) &&
        new Set(value.fields.map((item) => item.label)).size === value.fields.length
      );
    default:
      return false;
  }
}
export function parseStructuredResponse(raw: string): StructuredResponse | null {
  if (raw.length > 65536) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (
      record(value) &&
      keys(value, ['version', 'title', 'summary', 'components']) &&
      value.version === 1 &&
      label(value.title) &&
      text(value.summary) &&
      list(value.components, 1, 12) &&
      value.components.every(component)
    ) {
      return {
        version: 1,
        title: value.title,
        summary: value.summary,
        components: value.components,
      };
    }
  } catch {
    // Invalid or incomplete output is displayed as inert text.
  }
  return null;
}
