import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  compareAgentVersions,
  discoverLocalModels,
  getAgentVersions,
  restoreAgentVersion,
  saveAgentConfig,
  saveAgentInstructions,
} from '../api/client';
import { editor, setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('AgentEditor', () => {
  it('reviews a version and restores it only after confirmation', async () => {
    const target = {
      id: 'a'.repeat(32),
      change: 'baseline' as const,
      restored_from: null,
      saved_at: '2026-11-29T12:00:00Z',
    };
    const revision = 'd'.repeat(64);
    vi.mocked(getAgentVersions).mockResolvedValue({ versions: [target], capacity: 40 });
    vi.mocked(compareAgentVersions).mockResolvedValue({
      target,
      base: null,
      settings: [{ field: 'max_calls', before: 8, after: 4 }],
      instructions_diff: '--- Before\n+++ After\n-# Test prompt\n+# Prior prompt',
      restore_revision: revision,
    });
    vi.mocked(restoreAgentVersion).mockResolvedValue({
      ...editor,
      settings: { ...editor.settings, max_calls: 4 },
      instructions: '# Prior prompt',
    });
    renderStudio('/agents/test-agent/edit');
    fireEvent.click(await screen.findByText('Version history'));
    expect(await screen.findByRole('rowheader', { name: 'max calls' })).toBeTruthy();
    expect(screen.getByText('+# Prior prompt')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }));
    expect(restoreAgentVersion).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm restore' }));
    await screen.findByText('Restored as a new version.');
    expect(restoreAgentVersion).toHaveBeenCalledWith('test-agent', target.id, revision);
    expect(screen.getByLabelText<HTMLInputElement>('Max tool calls').value).toBe('4');
  });

  it('discovers and saves an installed model after choosing Ollama', async () => {
    vi.mocked(discoverLocalModels).mockResolvedValue({
      models: ['fixture:latest'],
      truncated: false,
    });
    renderStudio('/agents/test-agent/edit');
    const provider = await screen.findByLabelText('Provider');
    fireEvent.change(provider, { target: { value: 'ollama' } });
    expect(discoverLocalModels).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Discover local models' }));
    const installed = await screen.findByLabelText('Installed Ollama model');
    fireEvent.change(installed, { target: { value: 'fixture:latest' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save configuration' }));
    await screen.findByText('Configuration saved. Run readiness to verify effective settings.');
    expect(saveAgentConfig).toHaveBeenCalledWith(
      'test-agent',
      'a'.repeat(64),
      expect.objectContaining({ provider: 'ollama', model: 'fixture:latest' }),
    );
  });

  it('saves settings using the loaded revision and reports success', async () => {
    renderStudio('/agents/test-agent/edit');
    await screen.findByRole('heading', { name: 'test-agent' });
    fireEvent.change(screen.getByLabelText('Max tool calls'), { target: { value: '4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save configuration' }));
    expect(
      await screen.findByText('Configuration saved. Run readiness to verify effective settings.'),
    ).toBeTruthy();
    expect(saveAgentConfig).toHaveBeenCalledWith(
      'test-agent',
      'a'.repeat(64),
      expect.objectContaining({ max_calls: 4 }),
    );
  });

  it('retains instructions after a rejected stale save', async () => {
    vi.mocked(saveAgentInstructions).mockRejectedValueOnce(
      new Error('Instructions changed; reload before saving'),
    );
    renderStudio('/agents/test-agent/edit');
    await screen.findByRole('heading', { name: 'test-agent' });
    const input = screen.getByLabelText(/Agent instructions/);
    fireEvent.change(input, { target: { value: 'New draft' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save instructions' }));
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect((input as HTMLTextAreaElement).value).toBe('New draft');
    expect(saveAgentInstructions).toHaveBeenCalledWith('test-agent', 'b'.repeat(64), 'New draft');
  });
});
