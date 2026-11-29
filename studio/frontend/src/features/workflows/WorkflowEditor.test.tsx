import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import type { WorkflowEdge } from '../../api/client';
import { WorkflowEditor } from './WorkflowEditor';
import { graphLevels, presetEdges } from './graphLayout';

afterEach(cleanup);
const roles = ['Author', 'Reviewer', 'Editor'].map((role) => ({ role, agent: 'text-assistant' }));
function Editor() {
  const [edges, setEdges] = useState<WorkflowEdge[]>([]);
  return <WorkflowEditor roles={roles} edges={edges} disabled={false} onChange={setEdges} />;
}
describe('visual handoff configuration', () => {
  it('lays out acyclic graphs and rejects duplicate, self, missing and cyclic links', () => {
    expect(graphLevels(3, presetEdges(3, 'fan-in'))).toEqual([0, 0, 1]);
    expect(graphLevels(3, presetEdges(3, 'fan-out'))).toEqual([0, 1, 1]);
    expect(graphLevels(3, presetEdges(3, 'sequence'))).toEqual([0, 1, 2]);
    expect(graphLevels(3, [{ source: 2, target: 0 }])).toEqual([1, 0, 0]);
    for (const edges of [
      [{ source: 0, target: 0 }],
      [{ source: 0, target: 3 }],
      [
        { source: 0, target: 1 },
        { source: 0, target: 1 },
      ],
      [
        { source: 0, target: 1 },
        { source: 1, target: 2 },
        { source: 2, target: 0 },
      ],
    ])
      expect(graphLevels(3, edges)).toBeNull();
  });
  it('supports presets, editing and invalid-cycle feedback without adding the link', () => {
    render(<Editor />);
    expect(screen.getByText(/No dependencies/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Sequential' }));
    expect(
      screen.getByRole('button', { name: 'Remove handoff from Author to Reviewer' }),
    ).toBeTruthy();
    expect(
      screen.getByRole('button', { name: 'Remove handoff from Reviewer to Editor' }),
    ).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Handoff from'), { target: { value: '2' } });
    fireEvent.change(screen.getByLabelText('Handoff to'), { target: { value: '0' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add handoff' }));
    expect(screen.getByRole('alert').textContent).toContain('avoid cycles');
    expect(
      screen.queryByRole('button', { name: 'Remove handoff from Editor to Author' }),
    ).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Remove handoff from Reviewer to Editor' }));
    fireEvent.click(screen.getByRole('button', { name: 'Add handoff' }));
    expect(
      screen.getByRole('button', { name: 'Remove handoff from Editor to Author' }),
    ).toBeTruthy();
  });
});
