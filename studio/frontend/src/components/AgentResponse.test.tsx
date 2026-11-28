import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AgentResponse } from './AgentResponse';
import { parseStructuredResponse } from './structuredResponse';

afterEach(cleanup);
const report = (components: unknown[]) =>
  JSON.stringify({ version: 1, title: 'Report', summary: 'Summary', components });

describe('structured presentation', () => {
  it('renders approved components and stages form values only on explicit submission', () => {
    const onDraft = vi.fn();
    render(
      <AgentResponse
        format="structured"
        onDraft={onDraft}
        response={report([
          { type: 'card', title: 'Metric', value: '42', detail: 'Example' },
          { type: 'table', title: 'Table', columns: ['Name'], rows: [['Alice']] },
          { type: 'chart', title: 'Chart', items: [{ label: 'Negative', value: -5 }] },
          { type: 'text', title: 'Section', text: 'Report content' },
          {
            type: 'form',
            title: 'Follow-up',
            fields: [{ label: 'Notes', kind: 'text', options: [] }],
          },
        ])}
      />,
    );
    expect(screen.getByRole('table')).toBeTruthy();
    expect(screen.getByText('42')).toBeTruthy();
    expect(screen.getByText('-5')).toBeTruthy();
    expect(screen.getByText('Report content')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Notes'), { target: { value: 'Local draft' } });
    expect(onDraft).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Add to prompt' }));
    expect(onDraft).toHaveBeenCalledTimes(1);
    expect(onDraft.mock.calls[0]?.[0]).toContain('Local draft');
  });
  it('rejects unknown components, extra props, ragged rows and invalid numbers', () => {
    for (const component of [
      { type: 'script', title: 'Unexpected' },
      { type: 'card', title: 'Metric', value: '1', detail: '', onClick: 'arbitrary' },
      { type: 'table', title: 'Table', columns: ['A'], rows: [['a', 'b']] },
      { type: 'chart', title: 'Chart', items: [{ label: 'A', value: 1e13 }] },
      { type: 'form', title: 'Form', fields: [{ label: 'A', kind: 'select', options: [] }] },
    ])
      expect(parseStructuredResponse(report([component]))).toBeNull();
    expect(parseStructuredResponse('{"version":')).toBeNull();
  });
  it('renders invalid structured output as inert text and leaves Markdown the default', () => {
    const { container, rerender } = render(
      <AgentResponse format="structured" response={'<img src="https://example.com/image">'} />,
    );
    expect(container.querySelector('img')).toBeNull();
    expect(screen.getByText(/Structured response unavailable/)).toBeTruthy();
    rerender(<AgentResponse response="**Default Markdown**" />);
    expect(container.querySelector('strong')?.textContent).toBe('Default Markdown');
  });
  it('keeps forms in saved history read-only', () => {
    render(
      <AgentResponse
        format="structured"
        response={report([
          { type: 'form', title: 'Form', fields: [{ label: 'Notes', kind: 'text', options: [] }] },
        ])}
      />,
    );
    expect((screen.getByLabelText('Notes') as HTMLInputElement).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: 'Add to prompt' })).toBeNull();
  });
});
