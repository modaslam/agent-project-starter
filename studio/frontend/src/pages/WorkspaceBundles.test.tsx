import { fireEvent, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import {
  discardWorkspaceBundle,
  getCollaborations,
  getOrganizations,
  getPendingWorkspaceBundle,
  getSkills,
  importWorkspaceBundle,
  previewWorkspaceBundle,
} from '../api/client';
import { renderStudio, setupStudioTests } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

it('requires a new preview after resolving a dependency before confirming import', async () => {
  vi.mocked(getPendingWorkspaceBundle).mockResolvedValue(null);
  vi.mocked(getSkills).mockResolvedValue([
    { name: 'portable-skill', source: 'studio' },
    { name: 'project-procedure', source: 'project' },
  ]);
  vi.mocked(getOrganizations).mockResolvedValue({
    revision: null,
    roles: [],
    teams: [],
    role_capacity: 64,
    team_capacity: 32,
  });
  vi.mocked(getCollaborations).mockResolvedValue({ sessions: [], capacity: 32 });
  const blocked = {
    key: 'agent:old-agent',
    kind: 'agent' as const,
    source: 'old-agent',
    target: 'old-agent',
    status: 'conflict' as const,
    detail: 'Choose an existing destination agent',
    editable: true,
    reuse: true,
  };
  vi.mocked(previewWorkspaceBundle)
    .mockResolvedValueOnce({ revision: 'a'.repeat(64), rows: [blocked], ready: false })
    .mockResolvedValueOnce({
      revision: 'b'.repeat(64),
      rows: [{ ...blocked, target: 'test-agent', status: 'reuse' }],
      ready: true,
    });
  vi.mocked(importWorkspaceBundle).mockResolvedValue({ revision: 'b'.repeat(64), entries: 1 });
  renderStudio('/bundles');
  expect(await screen.findByRole('checkbox', { name: 'portable-skill' })).toBeTruthy();
  expect(screen.queryByRole('checkbox', { name: 'project-procedure' })).toBeNull();
  const bundle = { version: 1 };
  const file = new File([JSON.stringify(bundle)], 'bundle.json');
  Object.defineProperty(file, 'arrayBuffer', {
    value: async () => new TextEncoder().encode(JSON.stringify(bundle)).buffer,
  });
  fireEvent.change(await screen.findByLabelText('Workspace JSON file'), {
    target: { files: [file] },
  });
  expect(await screen.findByText('Needs attention')).toBeTruthy();
  const apply = screen.getByRole<HTMLButtonElement>('button', { name: 'Import reviewed bundle' });
  expect(apply.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Destination for old-agent'), {
    target: { value: 'test-agent' },
  });
  expect(importWorkspaceBundle).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Preview changes' }));
  await screen.findByText('Reuse');
  expect(apply.disabled).toBe(false);
  fireEvent.click(apply);
  await screen.findByText('Imported 1 workspace entry.');
  expect(importWorkspaceBundle).toHaveBeenCalledWith({
    bundle,
    resolutions: [{ key: blocked.key, target: 'test-agent', reuse: true }],
    revision: 'b'.repeat(64),
  });
});

it('discards a pending import that cannot be resumed', async () => {
  vi.mocked(getPendingWorkspaceBundle)
    .mockResolvedValueOnce({ revision: 'c'.repeat(64), entries: 1 })
    .mockResolvedValue(null);
  vi.mocked(getSkills).mockResolvedValue([]);
  vi.mocked(getOrganizations).mockResolvedValue({
    revision: null,
    roles: [],
    teams: [],
    role_capacity: 64,
    team_capacity: 32,
  });
  vi.mocked(getCollaborations).mockResolvedValue({ sessions: [], capacity: 32 });
  vi.mocked(discardWorkspaceBundle).mockResolvedValue({ revision: 'c'.repeat(64), entries: 1 });
  renderStudio('/bundles');
  fireEvent.click(await screen.findByRole('button', { name: 'Discard import' }));
  expect(await screen.findByText(/Pending import discarded/)).toBeTruthy();
  expect(discardWorkspaceBundle).toHaveBeenCalledWith('c'.repeat(64));
  expect(screen.queryByRole('button', { name: 'Resume import' })).toBeNull();
});
