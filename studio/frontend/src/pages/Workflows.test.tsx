import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { getPlaygroundRun, startPlaygroundRun } from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Workflows', () => {
  it('shows agent configuration relationships and switches the selected node', async () => {
    renderStudio('/workflows');
    const selector = await screen.findByLabelText('Agent');
    fireEvent.change(selector, { target: { value: 'test-agent' } });
    const provider = screen.getByRole('button', { name: /Provider & model/ });
    fireEvent.click(provider);
    expect(provider.getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByText('test-model')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Manage providers' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Reference knowledge/ }));
    expect(screen.getByRole('link', { name: 'Open knowledge' }).getAttribute('href')).toBe(
      '/knowledge?agent=test-agent',
    );
    expect(getPlaygroundRun).not.toHaveBeenCalled();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('renders only recorded execution events and exposes the actual outcome', async () => {
    vi.mocked(getPlaygroundRun).mockResolvedValue({
      run: {
        run_id: 'a'.repeat(32),
        response_format: 'markdown' as const,
        agent: 'test-agent',
        provider: 'openai',
        model: 'test-model',
        status: 'FAILED',
        history_saved: true,
        outcome: 'NOT_FOUND',
        elapsed_ms: 125,
        events: [
          { stage: 'accepted', elapsed_ms: 0 },
          { stage: 'model_started', elapsed_ms: 1 },
          { stage: 'model_finished', elapsed_ms: 124 },
          { stage: 'finished', elapsed_ms: 125 },
        ],
      },
    });
    renderStudio('/workflows');
    fireEvent.click(screen.getByRole('button', { name: 'Latest execution' }));
    const finished = await screen.findByRole('button', { name: /Run finished/ });
    fireEvent.click(finished);
    expect(screen.getByText('NOT_FOUND')).toBeTruthy();
    expect(screen.getByText('1.00 ms')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Cancellation requested/ })).toBeNull();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('shows an empty execution view without inventing events', async () => {
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    renderStudio('/workflows');
    fireEvent.click(screen.getByRole('button', { name: 'Latest execution' }));
    expect(await screen.findByText('No execution to visualize')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Run accepted/ })).toBeNull();
  });

  it('polls an active execution and stops after completion', async () => {
    const active = {
      run_id: 'a'.repeat(32),
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'RUNNING' as const,
      history_saved: false,
      elapsed_ms: 100,
      events: [{ stage: 'accepted' as const, elapsed_ms: 0 }],
    };
    vi.mocked(getPlaygroundRun)
      .mockResolvedValueOnce({ run: active })
      .mockResolvedValue({
        run: { ...active, status: 'COMPLETED', outcome: 'COMPLETED', history_saved: true },
      });
    renderStudio('/workflows');
    fireEvent.click(screen.getByRole('button', { name: 'Latest execution' }));
    expect(await screen.findByText('RUNNING')).toBeTruthy();
    expect(await screen.findByText('COMPLETED', {}, { timeout: 2500 })).toBeTruthy();
    const calls = vi.mocked(getPlaygroundRun).mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 1200));
    expect(getPlaygroundRun).toHaveBeenCalledTimes(calls);
  });
});
