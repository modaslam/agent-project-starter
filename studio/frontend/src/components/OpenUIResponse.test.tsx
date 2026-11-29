import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AgentResponse } from './AgentResponse';
import { PartialResponse } from './LiveResponse';

beforeEach(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const header = 'root = Card([CardHeader("Overview"), summary, table, form])\n';
const summary = 'summary = TextContent("Example **notes**")\n';
const table = 'table = Table([Col("Name", ["Alice"]), Col("Count", [42], "number")])\n';
const form =
  'form = Form("review", Buttons([Button("Prepare follow-up", @ToAssistant("Review results"))]), [FormControl("Notes", Input("notes", "Add notes"))])';
const program = header + summary + table + form;

describe('Native OpenUI presentation', () => {
  it('renders native inline components and forward references progressively', async () => {
    const { rerender } = render(<PartialResponse response={header + summary} format="openui" />);
    expect(await screen.findByText('notes', {}, { timeout: 10000 })).toBeTruthy();
    rerender(<PartialResponse response={header + summary + table} format="openui" />);
    expect(await screen.findByText('Alice')).toBeTruthy();
  }, 15000);

  it('stages local form values only after terminal settlement', async () => {
    const onDraft = vi.fn();
    const { rerender } = render(
      <AgentResponse response={program} format="openui" streaming onDraft={onDraft} />,
    );
    const field = await screen.findByPlaceholderText('Add notes');
    expect((field as HTMLInputElement).disabled).toBe(true);
    rerender(<AgentResponse response={program} format="openui" onDraft={onDraft} />);
    fireEvent.change(field, { target: { value: 'Local note' } });
    expect(onDraft).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Prepare follow-up' }));
    expect(onDraft).toHaveBeenCalledTimes(1);
    expect(onDraft.mock.calls[0]?.[0]).toContain('Local note');
    expect(onDraft.mock.calls[0]?.[0]).toContain('Review results');
  });

  it('keeps history forms read-only', async () => {
    render(<AgentResponse response={program} format="openui" />);
    expect(((await screen.findByPlaceholderText('Add notes')) as HTMLInputElement).disabled).toBe(
      true,
    );
  });

  it('does not dispatch URL actions', async () => {
    const onDraft = vi.fn();
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);
    render(
      <AgentResponse
        response={'root = Card([Buttons([Button("Open", @OpenUrl("https://example.invalid"))])])'}
        format="openui"
        onDraft={onDraft}
      />,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Open' }));
    expect(onDraft).not.toHaveBeenCalled();
    expect(open).not.toHaveBeenCalled();
    open.mockRestore();
  });

  it('falls back to inert text for query or cloud bundles', async () => {
    const { rerender } = render(
      <AgentResponse
        response={'root = Card([TextContent("Example")])\nq = Query("remote")'}
        format="openui"
      />,
    );
    expect(await screen.findByText(/OpenUI response unavailable/)).toBeTruthy();
    rerender(
      <AgentResponse
        response={']]>openui:scripts\nroot = Card([TextContent("Example")])'}
        format="openui"
      />,
    );
    expect(await screen.findByText(/OpenUI response unavailable/)).toBeTruthy();
  });

  it('uses Markdown for plain answers', async () => {
    render(<AgentResponse response="**Plain answer**" format="openui" />);
    expect((await screen.findByText('Plain answer')).tagName).toBe('STRONG');
  });

  it('allows local native tabs even on a read-only response', async () => {
    render(
      <AgentResponse
        response={
          'root = Card([Tabs([TabItem("a","First",[TextContent("Initial view")]),TabItem("b","Second",[TextContent("Other view")])])])'
        }
        format="openui"
      />,
    );
    expect(await screen.findByText('Initial view')).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole('tab', { name: 'Second' }), { button: 0, ctrlKey: false });
    expect(await screen.findByText('Other view')).toBeTruthy();
  });

  it('preserves valid components and stages a correction only on explicit click', async () => {
    const onDraft = vi.fn();
    const response = 'root = Card([TextContent("Valid content"), Unknown("broken")])';
    const { rerender } = render(
      <AgentResponse response={response} format="openui" streaming onDraft={onDraft} />,
    );
    await screen.findByText('Valid content');
    expect(screen.queryByRole('button', { name: 'Prepare correction request' })).toBeNull();
    rerender(<AgentResponse response={response} format="openui" onDraft={onDraft} />);
    expect(await screen.findByText(/Some OpenUI components could not be rendered/)).toBeTruthy();
    expect(onDraft).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Prepare correction request' }));
    expect(onDraft).toHaveBeenCalledWith(expect.stringContaining(JSON.stringify(response)));
    rerender(<AgentResponse response={response} format="openui" />);
    expect(screen.queryByRole('button', { name: 'Prepare correction request' })).toBeNull();
  });

  it('offers no correction for rejected tool programs or oversized drafts', async () => {
    const onDraft = vi.fn();
    const { rerender } = render(
      <AgentResponse
        response={'root = Card([TextContent("Example")])\nq = Query("remote")'}
        format="openui"
        onDraft={onDraft}
      />,
    );
    expect(await screen.findByText(/OpenUI response unavailable/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Prepare correction request' })).toBeNull();
    rerender(
      <AgentResponse
        response={'root = Card([missing])\nunused = "' + 'a'.repeat(17000) + '"'}
        format="openui"
        onDraft={onDraft}
      />,
    );
    expect(screen.queryByRole('button', { name: 'Prepare correction request' })).toBeNull();
  });
});
