import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { getAnalytics, getSpending, saveAnalyticsPricing, saveSpendingLimit } from '../api/client';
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

it('estimates from bundled prices and links to the selected provider’s pricing page', async () => {
  vi.mocked(getAnalytics).mockResolvedValue({
    runs: [
      {
        source: 'playground',
        saved_at: new Date().toISOString(),
        provider: 'openai',
        model: 'gpt-5-mini',
        status: 'COMPLETED',
        input_tokens: 1000,
        output_tokens: 2000,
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
  expect(comparison.getByText('$0.00425')).toBeTruthy();
  expect(comparison.getByText('Bundled rate')).toBeTruthy();
  fireEvent.click(screen.getByText('Model pricing'));
  expect(screen.getByRole('link', { name: 'OpenAI pricing' }).getAttribute('href')).toBe(
    'https://developers.openai.com/api/docs/pricing',
  );
  fireEvent.change(screen.getByLabelText('Pricing provider'), { target: { value: 'claude' } });
  expect(screen.getByRole('link', { name: 'Claude pricing' }).getAttribute('href')).toBe(
    'https://platform.claude.com/docs/en/about-claude/pricing',
  );
  fireEvent.change(screen.getByLabelText('Pricing provider'), { target: { value: 'openai' } });
  fireEvent.change(screen.getByLabelText('Model identifier'), { target: { value: 'gpt-5-mini' } });
  const input = screen.getByLabelText<HTMLInputElement>('Input price');
  const output = screen.getByLabelText<HTMLInputElement>('Output price');
  expect(input.value).toBe('0.25');
  expect(output.value).toBe('2');
  fireEvent.change(input, { target: { value: '0' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save custom price' }));
  expect(await comparison.findByText('$0.004')).toBeTruthy();
  expect(comparison.queryByText('Bundled rate')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Use bundled rate for OpenAI gpt-5-mini' }));
  expect(await comparison.findByText('$0.00425')).toBeTruthy();
  expect(input.value).toBe('0.25');
});

it('shows this month’s spending and saves or removes the limit', async () => {
  vi.mocked(getAnalytics).mockResolvedValue({
    runs: [],
    pricing: { revision: '0'.repeat(32), prices: [] },
  });
  const spending = {
    month: '2026-11',
    revision: 'a'.repeat(32),
    monthly_limit: null,
    spent: 1.25,
    reserved: 0.5,
    requests: 3,
    unpriced_requests: 1,
  };
  vi.mocked(getSpending).mockResolvedValue(spending);
  vi.mocked(saveSpendingLimit).mockImplementation(async ({ monthly_limit }) => ({
    ...spending,
    monthly_limit,
    revision: 'b'.repeat(32),
  }));
  renderStudio('/analytics');
  const card = within(await screen.findByRole('region', { name: 'Monthly spending limit' }));
  expect(card.getByText('$1.25')).toBeTruthy();
  expect(card.getByText(/Another \$0\.50 is held/)).toBeTruthy();
  expect(card.getByText(/1 paid request used a model without a saved price/)).toBeTruthy();
  fireEvent.change(card.getByLabelText('Monthly limit (USD)'), { target: { value: '5' } });
  fireEvent.click(card.getByRole('button', { name: 'Save limit' }));
  expect(await card.findByText('Monthly limit saved.')).toBeTruthy();
  expect(vi.mocked(saveSpendingLimit).mock.calls[0]?.[0]).toEqual({
    revision: 'a'.repeat(32),
    monthly_limit: 5,
  });
  fireEvent.click(card.getByRole('button', { name: 'Remove limit' }));
  await waitFor(() =>
    expect(vi.mocked(saveSpendingLimit).mock.calls[1]?.[0]).toEqual({
      revision: 'b'.repeat(32),
      monthly_limit: null,
    }),
  );
  expect(await card.findByText('Monthly limit removed.')).toBeTruthy();
});
