import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, configure, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, vi } from 'vitest';
import { App } from '../App';
import {
  type Agent,
  type AgentEditor,
  type Workspace,
  createAgent,
  getAgentEditor,
  getCreationOptions,
  getKnowledgeIndex,
  getLiveProgress,
  getModelCatalog,
  getReadiness,
  getSpending,
  getWorkspace,
  saveAgentConfig,
  saveAgentInstructions,
} from '../api/client';

export const diagnostics: Agent = {
  name: 'diagnostics',
  source: 'builtin',
  config_status: 'default',
  provider: 'demo',
  tool_count: 1,
  storage: 'none',
  version: '1',
};
export const example: Agent = {
  name: 'test-agent',
  source: 'project',
  config_status: 'configured',
  provider: 'openai',
  model: 'test-model',
  tool_count: 1,
  storage: 'none',
  version: '1',
};
export const workspace: Workspace = {
  name: 'test-workspace',
  api_version: 'v1',
  mode: 'local-workspace',
  agents: [diagnostics, example],
  archived_agents: [],
  environment_status: 'ready',
};

export const editor: AgentEditor = {
  name: 'test-agent',
  toolset: 'diagnostics',
  tools: null,
  config_revision: 'a'.repeat(64),
  instructions_revision: 'b'.repeat(64),
  instructions: '# Test prompt',
  environment_overrides: [],
  settings: {
    provider: 'openai',
    model: 'test-model',
    max_output_tokens: 2048,
    response_format: 'markdown' as const,
    max_rounds: 3,
    max_calls: 8,
    request_timeout: 30,
    deadline: 90,
    max_context_bytes: 262144,
    store: 'none',
    enable_memory: false,
    ttl_seconds: 86400,
    recover_read_only: false,
    log_backend: 'none',
    log_level: 'INFO',
    log_max_bytes: 1048576,
    log_backup_count: 3,
    metrics_backend: 'none',
  },
};

export function renderStudio(path = '/') {
  // Each test has its own client. Expiring data at once can drop a seeded query before its page mounts.
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Number.POSITIVE_INFINITY } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

export function setupStudioTests() {
  // A worker may load the lazy Conversations route and its OpenUI dependencies for the first time.
  configure({ asyncUtilTimeout: 3000 });
  beforeEach(() => {
    vi.mocked(getLiveProgress).mockResolvedValue({ active: null });
    vi.mocked(getWorkspace).mockResolvedValue(workspace);
    vi.mocked(getSpending).mockResolvedValue({
      month: '2026-11',
      revision: '0'.repeat(32),
      monthly_limit: null,
      spent: 0,
      reserved: 0,
      requests: 0,
      unpriced_requests: 0,
    });
    vi.mocked(getKnowledgeIndex).mockResolvedValue({
      status: 'missing',
      revision: 'a'.repeat(64),
      indexed_revision: null,
      indexed_at: null,
      document_count: 0,
      chunk_count: 0,
      dimensions: 256,
      algorithm: 'corpus-context-v1',
    });
    vi.mocked(getModelCatalog).mockImplementation(async (provider) => ({
      provider,
      status: 'not_loaded',
      models: [],
      fetched_at: null,
      truncated: false,
      error_code: null,
    }));
    vi.mocked(getCreationOptions).mockResolvedValue({
      toolsets: ['none', 'diagnostics'],
      tools: [
        {
          ref: 'diagnostics/get_service_status',
          name: 'get_service_status',
          description: 'Read synthetic status',
        },
      ],
    });
    vi.mocked(createAgent).mockImplementation(async (data) => ({ name: data.name }));
    vi.mocked(getAgentEditor).mockImplementation(async (name) => ({ ...editor, name }));
    vi.mocked(saveAgentConfig).mockImplementation(async (name, _revision, settings) => ({
      ...editor,
      name,
      settings,
      config_revision: 'c'.repeat(64),
    }));
    vi.mocked(saveAgentInstructions).mockImplementation(async (name, _revision, instructions) => ({
      ...editor,
      name,
      instructions,
      instructions_revision: 'd'.repeat(64),
    }));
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
      checked_at: new Date().toISOString(),
      duration_ms: 2.5,
    }));
  });
  afterEach(() => {
    cleanup();
    vi.resetAllMocks();
  });
}
