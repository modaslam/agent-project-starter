import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  getProviders,
  getModelCatalog,
  discoverModels,
  saveAgentConfig,
  saveCredential,
  startPlaygroundRun,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Providers', () => {
  it('discovers models only on explicit request and saves a selected model in the editor', async () => {
    vi.mocked(discoverModels).mockResolvedValue({
      provider: 'openai',
      status: 'ready',
      models: ['fixture-model', 'other-model'],
      fetched_at: '2026-11-28T12:00:00Z',
      truncated: false,
      error_code: null,
    });
    renderStudio('/agents/test-agent/edit');
    await screen.findByText('No models discovered yet.');
    expect(discoverModels).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Discover models' }));
    const select = await screen.findByLabelText('Discovered models');
    fireEvent.change(select, { target: { value: 'fixture-model' } });
    expect((screen.getByLabelText('Model identifier') as HTMLInputElement).value).toBe(
      'fixture-model',
    );
    expect(discoverModels).toHaveBeenCalledWith('openai');
    fireEvent.click(screen.getByRole('button', { name: 'Save configuration' }));
    await waitFor(() =>
      expect(saveAgentConfig).toHaveBeenCalledWith(
        'test-agent',
        'a'.repeat(64),
        expect.objectContaining({ model: 'fixture-model' }),
      ),
    );
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('keeps manual model entry available when the selected provider lacks a key', async () => {
    vi.mocked(getModelCatalog).mockImplementation(async (provider) => ({
      provider,
      status: 'missing_key',
      models: [],
      fetched_at: null,
      truncated: false,
      error_code: null,
    }));
    renderStudio('/agents/new');
    fireEvent.change(await screen.findByLabelText('Agent name'), {
      target: { value: 'manual-agent' },
    });
    fireEvent.change(screen.getByLabelText('Purpose'), { target: { value: 'Synthetic task' } });
    fireEvent.change(screen.getByLabelText('Provider'), { target: { value: 'claude' } });
    await screen.findByText('Configure the provider key first, or enter the model ID manually.');
    expect(
      (screen.getByRole('button', { name: 'Discover models' }) as HTMLButtonElement).disabled,
    ).toBe(true);
    fireEvent.change(screen.getByLabelText('Model identifier'), {
      target: { value: 'manual-model' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Review agent/ }));
    expect(await screen.findByText('manual-model')).toBeTruthy();
    expect(discoverModels).not.toHaveBeenCalled();
  });

  it('browses model IDs in Providers and reports stale catalog refresh failures', async () => {
    vi.mocked(getProviders).mockResolvedValue({
      revision: 'a'.repeat(64),
      providers: [
        { provider: 'claude', source: 'exported', configured: true, saved_locally: false },
      ],
    });
    const catalog = {
      provider: 'claude' as const,
      status: 'ready' as const,
      models: ['claude-fixture'],
      fetched_at: '2026-11-28T12:00:00Z',
      truncated: false,
      error_code: null,
    };
    vi.mocked(discoverModels)
      .mockResolvedValueOnce(catalog)
      .mockResolvedValueOnce({
        ...catalog,
        status: 'stale',
        error_code: 'RATE_LIMITED',
      });
    renderStudio('/providers');
    await screen.findByText('No models discovered yet.');
    expect(discoverModels).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Discover models' }));
    expect(await screen.findByText('Browse 1 model ID')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh models' }));
    expect(await screen.findByText('Stale cache')).toBeTruthy();
    expect(
      screen.getByText('The provider is rate limiting requests. Try again later.'),
    ).toBeTruthy();
    expect(discoverModels).toHaveBeenCalledWith('claude');
  });

  it('saves a write-only provider key and clears the password field', async () => {
    const status = {
      revision: 'a'.repeat(64),
      providers: [
        {
          provider: 'openai' as const,
          source: 'missing' as const,
          configured: false,
          saved_locally: false,
        },
        {
          provider: 'claude' as const,
          source: 'exported' as const,
          configured: true,
          saved_locally: false,
        },
      ],
    };
    vi.mocked(getProviders).mockResolvedValue(status);
    vi.mocked(saveCredential).mockResolvedValue({
      ...status,
      providers: [
        { provider: 'openai', source: 'dotenv', configured: true, saved_locally: true },
        { provider: 'claude', source: 'exported', configured: true, saved_locally: false },
      ],
    });
    renderStudio('/providers');
    await screen.findByRole('heading', { name: 'OpenAI' });
    const input = screen.getByLabelText('API key') as HTMLInputElement;
    expect(input.type).toBe('password');
    fireEvent.change(input, { target: { value: 'synthetic-test-key' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save key' }));
    expect(await screen.findByText('Local key saved.')).toBeTruthy();
    expect(input.value).toBe('');
    expect(saveCredential).toHaveBeenCalledWith('openai', status.revision, 'synthetic-test-key');
    fireEvent.click(screen.getByRole('button', { name: 'Remove key' }));
    expect(screen.getByRole('button', { name: 'Confirm removal' })).toBeTruthy();
  });
});
