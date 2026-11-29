import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { getReadiness, getWorkspace } from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Readiness', () => {
  it('checks the selected agent and toggles developer tooling', async () => {
    renderStudio('/readiness?agent=test-agent');
    expect(await screen.findByRole('heading', { name: 'Needs attention' })).toBeTruthy();
    expect(screen.getByText('Api key missing')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Agent'), { target: { value: 'diagnostics' } });
    expect(await screen.findByRole('heading', { name: 'Ready locally' })).toBeTruthy();
    fireEvent.click(screen.getByRole('checkbox', { name: 'Include developer tooling' }));
    await waitFor(() =>
      expect(vi.mocked(getReadiness)).toHaveBeenCalledWith(
        'diagnostics',
        true,
        expect.any(AbortSignal),
      ),
    );
  });

  it('shows an actionable error and retries', async () => {
    vi.mocked(getWorkspace).mockRejectedValueOnce(new Error('offline'));
    renderStudio();
    expect(await screen.findByRole('alert')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByRole('heading', { name: 'Your agent workspace' })).toBeTruthy();
  });

  it('shows completion feedback for explicit readiness checks', async () => {
    renderStudio('/readiness');
    expect(await screen.findByText('Checks completed')).toBeTruthy();
    expect(screen.getByText(/Last checked:/)).toBeTruthy();
    expect(screen.getByText(/2.5 ms/)).toBeTruthy();
    const previous = vi.mocked(getReadiness).mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Run checks' }));
    await waitFor(() => expect(vi.mocked(getReadiness).mock.calls.length).toBe(previous + 1));
  });
});
