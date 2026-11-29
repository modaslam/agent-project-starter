import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { discoverLocalModels, saveAgentConfig, saveAgentInstructions } from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('AgentEditor', () => {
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
