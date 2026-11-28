import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AgentResponse } from './AgentResponse';
import { PartialResponse } from './LiveResponse';
import { validateOpenUI } from './openuiProgram';

afterEach(cleanup);
const header = 'root = Report("Overview","Synthetic", [c1,c2,c3,c4,c5])\n';
const metric = 'c1 = Metric("Count","42","Example")\n';
const table = 'c2 = Table("Table",["Name"],[["Alice"]])\n';
const chart = 'c3 = Chart("Chart",["A","B"],[4,-2])\n';
const section = 'c4 = Section("Notes","Example notes")\n';
const form = 'c5 = FollowUp("Follow-up",["Preference","Notes"],[["Summary","Details"],[]])';
const program = header + metric + table + chart + section + form;

describe('OpenUI presentation', () => {
  it('progressively renders validated completed statements and then enables local draft forms', async () => {
    const onDraft = vi.fn();
    const { rerender } = render(
      <AgentResponse
        response={`${header}${metric}c2 = Table(`}
        format="openui"
        streaming
        onDraft={onDraft}
      />,
    );
    expect(await screen.findByText('42')).toBeTruthy();
    expect(screen.queryByRole('table')).toBeNull();
    rerender(
      <AgentResponse response={`${program}\n`} format="openui" streaming onDraft={onDraft} />,
    );
    expect(await screen.findByRole('table')).toBeTruthy();
    expect(screen.getByText('Example notes')).toBeTruthy();
    expect((screen.getByLabelText('Preference') as HTMLSelectElement).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: 'Add to prompt' })).toBeNull();
    rerender(<AgentResponse response={program} format="openui" onDraft={onDraft} />);
    fireEvent.change(await screen.findByLabelText('Preference'), { target: { value: 'Summary' } });
    fireEvent.change(screen.getByLabelText('Notes'), { target: { value: 'Local note' } });
    expect(onDraft).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Add to prompt' }));
    expect(onDraft).toHaveBeenCalledTimes(1);
    expect(onDraft.mock.calls[0]?.[0]).toContain('Local note');
  });
  it('rejects dynamic expressions, unknown components, incomplete terminal output and invalid bounds', () => {
    expect(validateOpenUI(program)).not.toBeNull();
    expect(validateOpenUI(header + metric, true)).not.toBeNull();
    expect(validateOpenUI(header + metric)).toBeNull();
    const bad = [
      'root = Report("A","B",[c1])\nc1 = Query("remote")',
      'root = Report("A","B",[c1])\nc1 = Metric("A",@Run(x),"B")',
      'root = Report("A","B",[c1])\nc1 = Metric("A",$value,"B")',
      'root = Report("A","B",[c1,c1])\nc1 = Metric("A","1","B")',
      'root = Report("A","B",[c1])\nc1 = Chart("A",["X"],[1e99])',
      'root = Report("A","B",[c1])\nc1 = Table("A",["X"],[["1","2"]])',
      'root = Report("A","B",[c1])\nc1 = Metric("A","1","B")\nc2 = Section("A","B")',
    ];
    for (const raw of bad) expect(validateOpenUI(raw)).toBeNull();
  });
  it('shows invalid terminal output as inert text and never invokes an action', async () => {
    const onDraft = vi.fn();
    render(
      <AgentResponse
        response={'root = Query("https://example.invalid")'}
        format="openui"
        onDraft={onDraft}
      />,
    );
    expect(await screen.findByText(/OpenUI response unavailable/)).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
    expect(onDraft).not.toHaveBeenCalled();
  });
  it('uses progressive OpenUI from the live response component', async () => {
    render(<PartialResponse response={header + metric} format="openui" />);
    expect(await screen.findByText('42')).toBeTruthy();
  });
  it('uses safe Markdown when the model chooses a text-only answer', async () => {
    render(<AgentResponse response="**Plain answer**" format="openui" />);
    expect((await screen.findByText('Plain answer')).tagName).toBe('STRONG');
  });
  it('renders native layouts, switchable tabs, progress and a draft-only checklist', async () => {
    const onDraft = vi.fn();
    const nested = [
      'root = Report("Dashboard","Example",[c1,c2,c3])',
      'c1 = Grid("Metrics",[c4,c5])',
      'c4 = Progress("Complete",65,"Example progress")',
      'c5 = Callout("Notice","Illustrative","info")',
      'c2 = Tabs("Data",["First view","Second view"],[c6,c7])',
      'c6 = Section("First","Initial content")',
      'c7 = List("Second",["Second content"])',
      'c3 = Checklist("Review",["Check assumptions","Check figures"])',
    ].join('\n');
    render(<AgentResponse response={nested} format="openui" onDraft={onDraft} />);
    expect(await screen.findByText('65%')).toBeTruthy();
    expect(screen.getByText('Initial content')).toBeTruthy();
    expect(screen.queryByText('Second content')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Second view' }));
    expect(await screen.findByText('Second content')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('Check assumptions'));
    expect(onDraft).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Add checklist to prompt' }));
    expect(onDraft.mock.calls[0]?.[0]).toContain('"checked": true');
    expect(
      validateOpenUI('root = Report("A","B",[c1])\nc1 = Grid("A",[c2])\nc2 = Group("B",[c1])'),
    ).toBeNull();
    expect(
      validateOpenUI(
        'root = Report("A","B",[c1,c2])\nc1 = Grid("A",[c2])\nc2 = Metric("B","1","C")',
      ),
    ).toBeNull();
  });
  it('treats code-like text in literal arguments as text', async () => {
    render(
      <AgentResponse
        response={
          'root = Report("A","B",[c1])\nc1 = Section("Text","@Run(example) <script>literal</script>")'
        }
        format="openui"
      />,
    );
    expect(await screen.findByText('@Run(example) <script>literal</script>')).toBeTruthy();
    expect(document.querySelector('script')).toBeNull();
  });
});
