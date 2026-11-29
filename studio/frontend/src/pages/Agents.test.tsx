import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { getAgentLifecycle, changeAgentLifecycle, getWorkspace } from '../api/client';
import { setShowBuiltInAgents } from '../api/agentVisibility';
import {
  setupStudioTests,
  renderStudio,
  diagnostics,
  example,
  workspace,
} from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Agents', () => {
  it('hides built-in definitions in the library and agent pickers', async () => {
    renderStudio('/agents');
    try {
      expect(await screen.findByText('diagnostics')).toBeTruthy();
      fireEvent.click(screen.getByRole('button', { name: 'Hide built-in examples' }));
      expect(screen.getByRole('button', { name: 'Show built-in examples' })).toBeTruthy();
      expect(screen.queryByText('diagnostics')).toBeNull();
      fireEvent.click(screen.getByRole('link', { name: 'Readiness' }));
      expect(await screen.findByRole('option', { name: 'test-agent' })).toBeTruthy();
      expect(screen.queryByRole('option', { name: 'diagnostics' })).toBeNull();
    } finally {
      act(() => setShowBuiltInAgents(true));
    }
  });
  it('requires the exact agent name before submitting lifecycle deletion', async () => {
    const preview = {
      name: example.name,
      archived: false,
      active_run: false,
      can_duplicate: true,
      revision: 'a'.repeat(64),
      files: ['runtime/agents/test-agent/definition.json', 'runtime/agents/test-agent/config.json'],
      preserved: ['Run history', 'Provider credentials'],
    };
    vi.mocked(getAgentLifecycle).mockResolvedValue(preview);
    vi.mocked(changeAgentLifecycle).mockImplementation(async () => {
      vi.mocked(getWorkspace).mockResolvedValue({ ...workspace, agents: [diagnostics] });
      return { name: example.name };
    });
    renderStudio('/agents');
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }));
    expect(await screen.findByRole('dialog', { name: 'Manage test-agent' })).toBeTruthy();
    expect(await screen.findByText('runtime/agents/test-agent/definition.json')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'delete' } });
    const confirm = screen.getByRole('button', { name: 'Confirm deletion' }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Type the exact agent name to confirm deletion'), {
      target: { value: 'TEST-AGENT' },
    });
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Type the exact agent name to confirm deletion'), {
      target: { value: 'test-agent' },
    });
    expect(confirm.disabled).toBe(false);
    fireEvent.click(confirm);
    expect(await screen.findByText('test-agent deleted.')).toBeTruthy();
    expect(changeAgentLifecycle).toHaveBeenCalledWith('test-agent', {
      action: 'delete',
      revision: preview.revision,
      confirmation: 'test-agent',
    });
  });

  it('restores an archived agent without exposing built-in lifecycle actions', async () => {
    const archived = { ...workspace, agents: [diagnostics], archived_agents: ['test-agent'] };
    vi.mocked(getWorkspace).mockResolvedValue(archived);
    vi.mocked(getAgentLifecycle).mockResolvedValue({
      name: 'test-agent',
      archived: true,
      active_run: false,
      can_duplicate: true,
      revision: 'b'.repeat(64),
      files: ['.agent-state/studio-archived-agents/test-agent/config.json'],
      preserved: [],
    });
    vi.mocked(changeAgentLifecycle).mockImplementation(async () => {
      vi.mocked(getWorkspace).mockResolvedValue(workspace);
      return { name: 'test-agent' };
    });
    renderStudio('/agents');
    expect(await screen.findByRole('heading', { name: 'Archived agents (1)' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Manage$/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Manage test-agent' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Restore agent' }));
    expect(await screen.findByText('test-agent restored.')).toBeTruthy();
    expect(changeAgentLifecycle).toHaveBeenCalledWith('test-agent', {
      action: 'restore',
      revision: 'b'.repeat(64),
    });
  });

  it('duplicates a project agent only after entering a distinct valid target name', async () => {
    const preview = {
      name: 'test-agent',
      archived: false,
      active_run: false,
      can_duplicate: true,
      revision: 'c'.repeat(64),
      files: ['runtime/agents/test-agent/config.json'],
      preserved: ['Runtime data'],
    };
    vi.mocked(getAgentLifecycle).mockResolvedValue(preview);
    vi.mocked(changeAgentLifecycle).mockResolvedValue({ name: 'test-copy' });
    renderStudio('/agents');
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }));
    fireEvent.change(await screen.findByLabelText('Action'), { target: { value: 'duplicate' } });
    const submit = screen.getByRole('button', { name: 'Duplicate agent' }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('New agent name'), { target: { value: 'test-agent' } });
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('New agent name'), { target: { value: 'test-copy' } });
    expect(submit.disabled).toBe(false);
    fireEvent.click(submit);
    expect(await screen.findByText('Created test-copy from test-agent.')).toBeTruthy();
    expect(changeAgentLifecycle).toHaveBeenCalledWith('test-agent', {
      action: 'duplicate',
      revision: preview.revision,
      new_name: 'test-copy',
    });
  });

  it('filters the catalog by search and source', async () => {
    renderStudio('/agents');
    await screen.findByText('test-agent');
    fireEvent.change(screen.getByRole('textbox', { name: 'Search agents' }), {
      target: { value: 'test' },
    });
    expect(screen.queryByText('diagnostics')).toBeNull();
    fireEvent.change(screen.getByRole('combobox', { name: 'Source' }), {
      target: { value: 'builtin' },
    });
    expect(screen.getByText('No agents found.')).toBeTruthy();
  });
});
