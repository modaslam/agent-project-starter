import { fireEvent, screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { getAnalytics, saveAnalyticsPricing } from '../api/client';
import { renderStudio, setupStudioTests } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

it('filters sources and updates estimated costs after saving model prices', async () => {
  const date = new Date().toISOString();
  vi.mocked(getAnalytics).mockResolvedValue({
    runs: [
      {
        source: 'conversation',
        provider: 'openai',
        model: 'fixture-model',
        saved_at: date,
        agent: 'test-agent',
        status: 'COMPLETED',
        elapsed_ms: 400,
        input_tokens: 1_000,
        output_tokens: 2_000,
      },
      {
        source: 'local-test',
        provider: 'ollama',
        model: 'local-model',
        saved_at: date,
        status: 'COMPLETED',
        elapsed_ms: 500,
      },
    ],
    pricing: { revision: '0'.repeat(32), prices: [] },
  });
  vi.mocked(saveAnalyticsPricing).mockImplementation(async (body) => ({
    ...body,
    revision: 'a'.repeat(32),
  }));
  renderStudio('/analytics');
  const comparison = within(await screen.findByRole('region', { name: 'Model metrics' }));
  expect(comparison.getByRole('rowheader', { name: /local-model/ })).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Source'), { target: { value: 'conversation' } });
  expect(comparison.queryByRole('rowheader', { name: /local-model/ })).toBeNull();
  expect(comparison.getByText('0 of 1 covered')).toBeTruthy();
  fireEvent.click(screen.getByText('Model pricing'));
  fireEvent.change(screen.getByLabelText('Model identifier'), {
    target: { value: 'fixture-model' },
  });
  fireEvent.change(screen.getByLabelText('Input price'), { target: { value: '2' } });
  fireEvent.change(screen.getByLabelText('Output price'), { target: { value: '5' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add price' }));
  expect(await comparison.findByText('$0.012')).toBeTruthy();
  expect(comparison.getByText('1 of 1 covered')).toBeTruthy();
});
