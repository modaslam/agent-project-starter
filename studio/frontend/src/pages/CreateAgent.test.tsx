import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { createAgent } from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('CreateAgent', () => {
  it('reviews and creates an agent only after explicit confirmation', async () => {
    renderStudio('/agents/new');
    await screen.findByRole('heading', { name: 'Create agent' });
    fireEvent.change(screen.getByLabelText(/Agent name/), { target: { value: 'fresh-agent' } });
    fireEvent.change(screen.getByLabelText(/Purpose/), {
      target: { value: 'Summarize synthetic data' },
    });
    fireEvent.change(screen.getByLabelText(/Toolset/), { target: { value: 'diagnostics' } });
    fireEvent.click(screen.getByRole('button', { name: 'Review agent' }));
    await screen.findByText('Review your new agent');
    expect(createAgent).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Create agent' }));
    expect(await screen.findByRole('heading', { name: 'fresh-agent' })).toBeTruthy();
    expect(createAgent).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'fresh-agent', toolset: 'diagnostics' }),
      expect.anything(),
    );
  });
});
