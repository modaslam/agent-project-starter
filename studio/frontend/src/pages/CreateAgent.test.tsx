import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { createAgent, getCreationOptions } from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('CreateAgent', () => {
  it('starts with the preset tools and lets the user add tools from another preset', async () => {
    vi.mocked(getCreationOptions).mockResolvedValue({
      toolsets: ['none', 'diagnostics', 'fixture'],
      tools: [
        { ref: 'diagnostics/status', name: 'status', description: 'Read status' },
        { ref: 'fixture/note', name: 'note', description: 'Read a fixture note' },
      ],
    });
    renderStudio('/agents/new');
    fireEvent.change(await screen.findByLabelText(/Agent name/), {
      target: { value: 'fresh-agent' },
    });
    fireEvent.change(screen.getByLabelText(/Purpose/), {
      target: { value: 'Read synthetic data' },
    });
    fireEvent.change(screen.getByLabelText('Toolset'), { target: { value: 'diagnostics' } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'Customize tools' }));
    expect(screen.getByRole<HTMLInputElement>('checkbox', { name: /Read status/ }).checked).toBe(
      true,
    );
    fireEvent.click(screen.getByRole('checkbox', { name: /Read a fixture note/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Review agent' }));
    expect(await screen.findByText('diagnostics/status, fixture/note')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Create agent' }));
    expect(await screen.findByRole('heading', { name: 'fresh-agent' })).toBeTruthy();
    expect(createAgent).toHaveBeenCalledWith(
      expect.objectContaining({ tools: ['diagnostics/status', 'fixture/note'] }),
      expect.anything(),
    );
  });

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
