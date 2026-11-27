import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { Agent, Workspace } from './api/client';
import { getReadiness, getWorkspace } from './api/client';

vi.mock('./api/client', () => ({ getWorkspace: vi.fn(), getReadiness: vi.fn() }));

const diagnostics: Agent = {
  name: 'diagnostics',
  source: 'builtin',
  config_status: 'default',
  provider: 'demo',
  tool_count: 1,
  storage: 'none',
  version: '1',
};
const example: Agent = {
  name: 'test-agent',
  source: 'project',
  config_status: 'configured',
  provider: 'openai',
  model: 'test-model',
  tool_count: 1,
  storage: 'none',
  version: '1',
};
const workspace: Workspace = {
  name: 'test-workspace',
  api_version: 'v1',
  mode: 'local-read-only',
  agents: [diagnostics, example],
  environment_status: 'ready',
};

function show(path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.mocked(getWorkspace).mockResolvedValue(workspace);
  vi.mocked(getReadiness).mockImplementation(async (name) => ({
    agent: name === 'test-agent' ? example : diagnostics,
    status: name === 'test-agent' ? 'NOT_READY' : 'READY',
    network_checked: false,
    write_probe: false,
    checks: [
      {
        id: 'test:1',
        code: name === 'test-agent' ? 'API_KEY_MISSING' : 'PYTHON_SUPPORTED',
        status: name === 'test-agent' ? 'FAIL' : 'PASS',
        detail: 'Local test check',
      },
    ],
    notes: ['No provider requests.'],
  }));
});
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe('Studio workspace', () => {
  it('renders actual workspace and catalog values', async () => {
    show();
    expect(await screen.findByRole('heading', { name: 'Your agent workspace' })).toBeTruthy();
    expect(screen.getByText('test-workspace')).toBeTruthy();
    expect(screen.getByText('test-agent')).toBeTruthy();
    expect(screen.getByText('test-model')).toBeTruthy();
  });

  it('filters the catalog by search and source', async () => {
    show('/agents');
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

  it('checks the selected agent and toggles developer tooling', async () => {
    show('/readiness?agent=test-agent');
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
    show();
    expect(await screen.findByRole('alert')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByRole('heading', { name: 'Your agent workspace' })).toBeTruthy();
  });
});
