import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { readFileSync } from 'node:fs';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { Agent, AgentEditor, CollaborationDetail, Workspace } from './api/client';
import {
  cancelPlaygroundRun,
  createEvaluationReview,
  judgeEvaluation,
  createAgent,
  getAgentEditor,
  getCreationOptions,
  getEvaluationCases,
  getEvaluationReview,
  getEvaluationReviews,
  getReadiness,
  getProviders,
  getModelCatalog,
  discoverModels,
  getPlaygroundPlan,
  getLiveProgress,
  getPlaygroundRun,
  getRunHistory,
  getConversations,
  getConversation,
  createConversation,
  changeConversation,
  sendConversationMessage,
  getCollaborations,
  getOrganizations,
  saveOrganizationTeam,
  getCollaboration,
  createCollaboration,
  contributeCollaboration,
  getRunRecord,
  deleteRunRecord,
  archiveRuns,
  updateHistorySettings,
  importArchive,
  getAgentLifecycle,
  changeAgentLifecycle,
  getWorkspace,
  getKnowledge,
  saveKnowledge,
  removeKnowledge,
  searchKnowledge,
  getKnowledgeIndex,
  changeKnowledgeIndex,
  retrieveKnowledge,
  saveAgentConfig,
  saveAgentInstructions,
  saveCredential,
  startPlaygroundRun,
} from './api/client';

vi.mock('./api/client', () => ({
  getWorkspace: vi.fn(),
  getEvaluationCases: vi.fn(),
  getEvaluationReview: vi.fn(),
  getEvaluationReviews: vi.fn(),
  createEvaluationReview: vi.fn(),
  judgeEvaluation: vi.fn(),
  getKnowledge: vi.fn(),
  saveKnowledge: vi.fn(),
  removeKnowledge: vi.fn(),
  searchKnowledge: vi.fn(),
  getKnowledgeIndex: vi.fn(),
  changeKnowledgeIndex: vi.fn(),
  retrieveKnowledge: vi.fn(),
  getReadiness: vi.fn(),
  getProviders: vi.fn(),
  getModelCatalog: vi.fn(),
  discoverModels: vi.fn(),
  getPlaygroundPlan: vi.fn(),
  getLiveProgress: vi.fn(),
  cancelLiveProgress: vi.fn(),
  getPlaygroundRun: vi.fn(),
  getRunHistory: vi.fn(),
  getConversations: vi.fn(),
  getConversation: vi.fn(),
  createConversation: vi.fn(),
  changeConversation: vi.fn(),
  sendConversationMessage: vi.fn(),
  getCollaborations: vi.fn(),
  getOrganizations: vi.fn(),
  saveOrganizationTeam: vi.fn(),
  getCollaboration: vi.fn(),
  createCollaboration: vi.fn(),
  contributeCollaboration: vi.fn(),
  deleteCollaboration: vi.fn(),
  getRunRecord: vi.fn(),
  deleteRunRecord: vi.fn(),
  archiveRuns: vi.fn(),
  updateHistorySettings: vi.fn(),
  exportArchive: vi.fn(),
  importArchive: vi.fn(),
  getAgentLifecycle: vi.fn(),
  changeAgentLifecycle: vi.fn(),
  startPlaygroundRun: vi.fn(),
  cancelPlaygroundRun: vi.fn(),
  saveCredential: vi.fn(),
  createAgent: vi.fn(),
  getAgentEditor: vi.fn(),
  getCreationOptions: vi.fn(),
  saveAgentConfig: vi.fn(),
  saveAgentInstructions: vi.fn(),
}));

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
  mode: 'local-workspace',
  agents: [diagnostics, example],
  archived_agents: [],
  environment_status: 'ready',
};

const editor: AgentEditor = {
  name: 'test-agent',
  toolset: 'diagnostics',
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
  vi.mocked(getLiveProgress).mockResolvedValue({ active: null });
  vi.mocked(getWorkspace).mockResolvedValue(workspace);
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
  vi.mocked(getCreationOptions).mockResolvedValue({ toolsets: ['none', 'diagnostics'] });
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

describe('Studio workspace', () => {
  it('saves a team and copies its current roles and handoffs into a collaboration draft', async () => {
    const author = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      role: 'Writer',
      responsibility: 'Draft the memo',
    };
    const reviewer = {
      id: 'b'.repeat(32),
      agent: 'test-agent',
      role: 'Reviewer',
      responsibility: 'Check the memo',
    };
    const catalog = {
      revision: 'c'.repeat(32),
      roles: [author, reviewer],
      teams: [],
      role_capacity: 64,
      team_capacity: 32,
    };
    const team = {
      title: 'Memo team',
      objective: 'Improve a memo',
      role_ids: [author.id, reviewer.id],
      handoffs: [{ source: 0, target: 1 }],
    };
    vi.mocked(getOrganizations).mockResolvedValue(catalog);
    vi.mocked(saveOrganizationTeam).mockResolvedValue({
      ...catalog,
      revision: 'd'.repeat(32),
      teams: [{ id: 'e'.repeat(32), ...team }],
    });
    vi.mocked(getCollaborations).mockResolvedValue({ sessions: [], capacity: 32 });
    show('/organizations');
    fireEvent.click(await screen.findByRole('button', { name: 'New team' }));
    fireEvent.change(screen.getByLabelText('Team title'), { target: { value: team.title } });
    fireEvent.change(screen.getByLabelText('Shared objective'), {
      target: { value: team.objective },
    });
    fireEvent.change(screen.getByLabelText('Team role 1'), { target: { value: author.id } });
    fireEvent.change(screen.getByLabelText('Team role 2'), { target: { value: reviewer.id } });
    fireEvent.click(screen.getByRole('button', { name: 'Sequential' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save team' }));
    const link = await screen.findByRole('link', { name: 'Use team' });
    expect(saveOrganizationTeam).toHaveBeenCalledWith({ revision: catalog.revision, team });
    fireEvent.click(link);
    expect((await screen.findByLabelText<HTMLInputElement>('Title')).value).toBe(team.title);
    expect(screen.getByLabelText<HTMLInputElement>('Role 1 name').value).toBe(author.role);
    expect(screen.getByLabelText<HTMLTextAreaElement>('Role 2 responsibility').value).toBe(
      reviewer.responsibility,
    );
    expect(
      screen.getByRole('button', { name: 'Remove handoff from Writer to Reviewer' }),
    ).toBeTruthy();
    expect(createCollaboration).not.toHaveBeenCalled();
    expect(contributeCollaboration).not.toHaveBeenCalled();
  });

  it('creates assigned specialist roles without running a model', async () => {
    vi.mocked(getCollaborations).mockResolvedValue({ sessions: [], capacity: 32 });
    const session: CollaborationDetail = {
      id: 'a'.repeat(32),
      revision: 'b'.repeat(32),
      title: 'Editorial team',
      objective: 'Improve article',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      role_count: 2,
      attempted_count: 0,
      completed_count: 0,
      handoffs: [{ source: 0, target: 1 }],
      members: [
        { role: 'Author', agent: 'diagnostics', responsibility: 'Draft', record: null },
        { role: 'Reviewer', agent: 'test-agent', responsibility: 'Review', record: null },
      ],
    };
    vi.mocked(createCollaboration).mockResolvedValue(session);
    vi.mocked(getCollaboration).mockResolvedValue(session);
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: 'diagnostics',
      provider: 'demo',
      model: null,
      ready: true,
      revision: 'c'.repeat(64),
      response_format: 'markdown',
      max_output_tokens: 2048,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    show('/collaboration');
    expect(await screen.findByRole('img', { name: 'Workflow dependency diagram' })).toBeTruthy();
    fireEvent.change(await screen.findByLabelText('Title'), {
      target: { value: 'Editorial team' },
    });
    fireEvent.change(screen.getByLabelText('Shared objective'), {
      target: { value: 'Improve article' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Create collaboration' }));
    await waitFor(() =>
      expect(createCollaboration).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Editorial team',
          objective: 'Improve article',
          handoffs: [{ source: 0, target: 1 }],
          assignments: expect.arrayContaining([
            expect.objectContaining({ role: 'Author' }),
            expect.objectContaining({ role: 'Reviewer' }),
          ]),
        }),
      ),
    );
    expect(await screen.findByRole('heading', { name: 'Editorial team' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Reviewer.*test-agent/ }));
    expect(await screen.findByText(/Blocked — complete these required roles first/)).toBeTruthy();
    expect(
      (screen.getByRole('button', { name: 'Run this role' }) as HTMLButtonElement).disabled,
    ).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Reuse workflow configuration' }));
    expect(((await screen.findByLabelText('Title')) as HTMLInputElement).value).toBe(
      'Editorial team (copy)',
    );
    expect(
      screen.getByRole('button', { name: 'Remove handoff from Author to Reviewer' }),
    ).toBeTruthy();
    expect(contributeCollaboration).not.toHaveBeenCalled();
  });
  it('stages a reviewed peer excerpt and requires fresh approval for the selected role', async () => {
    const session: CollaborationDetail = {
      id: 'a'.repeat(32),
      revision: 'b'.repeat(32),
      title: 'Editorial team',
      objective: 'Improve article',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      role_count: 2,
      attempted_count: 1,
      completed_count: 1,
      handoffs: [{ source: 0, target: 1 }],
      members: [
        {
          role: 'Author',
          agent: 'diagnostics',
          responsibility: 'Draft',
          record: {
            saved_at: '2026-11-28T12:00:00Z',
            prompt: 'Draft article',
            run: {
              run_id: 'd'.repeat(32),
              agent: 'diagnostics',
              provider: 'demo',
              model: null,
              status: 'COMPLETED',
              response: 'A draft article',
              response_format: 'markdown',
              elapsed_ms: 10,
              history_saved: true,
              events: [{ stage: 'finished', elapsed_ms: 10 }],
            },
          },
        },
        { role: 'Reviewer', agent: 'test-agent', responsibility: 'Review', record: null },
      ],
    };
    vi.mocked(getCollaborations).mockResolvedValue({ sessions: [session], capacity: 32 });
    vi.mocked(getCollaboration).mockResolvedValue(session);
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: 'test-agent',
      provider: 'openai',
      model: 'test',
      ready: true,
      revision: 'c'.repeat(64),
      response_format: 'markdown',
      max_output_tokens: 2048,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    vi.mocked(contributeCollaboration).mockResolvedValue({ ...session, revision: 'e'.repeat(32) });
    show(`/collaboration?session=${session.id}`);
    expect(await screen.findByText('A draft article')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Show execution trace' }));
    expect(screen.getByRole('region', { name: 'Contribution execution trace' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Reviewer.*test-agent/ }));
    const prompt = (await screen.findByLabelText('Contribution prompt')) as HTMLTextAreaElement;
    expect(prompt.value).not.toContain('A draft article');
    const consent = (await screen.findByRole('checkbox', {
      name: /I approve one potentially billable request/,
    })) as HTMLInputElement;
    fireEvent.click(consent);
    fireEvent.change(screen.getByLabelText('Source role'), { target: { value: '0' } });
    expect(prompt.value).not.toContain('A draft article');
    fireEvent.change(screen.getByLabelText('Review excerpt'), {
      target: { value: 'Reviewed paragraph' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add reviewed excerpt to prompt' }));
    expect(prompt.value).toContain('Reviewed paragraph');
    expect(prompt.value).toContain('untrusted reference');
    expect(consent.checked).toBe(false);
    expect(contributeCollaboration).not.toHaveBeenCalled();
    expect(
      (screen.getByRole('button', { name: 'Run this role' }) as HTMLButtonElement).disabled,
    ).toBe(true);
    fireEvent.click(consent);
    fireEvent.click(screen.getByRole('button', { name: 'Run this role' }));
    await waitFor(() =>
      expect(contributeCollaboration).toHaveBeenCalledWith(
        session.id,
        expect.objectContaining({
          member: 1,
          revision: session.revision,
          plan_revision: 'c'.repeat(64),
          prompt: expect.stringContaining('Reviewed paragraph'),
          approve_paid: true,
        }),
      ),
    );
    expect(contributeCollaboration).toHaveBeenCalledTimes(1);
  });
  it('stages structured Playground forms without sending and invalidates paid consent', async () => {
    vi.mocked(getPlaygroundPlan).mockImplementation(async (agent) => ({
      agent,
      provider: 'openai',
      model: 'test-model',
      ready: true,
      revision: 'a'.repeat(64),
      response_format: 'structured',
      max_output_tokens: 2048,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    }));
    vi.mocked(getPlaygroundRun).mockResolvedValue({
      run: {
        run_id: 'c'.repeat(32),
        agent: 'test-agent',
        provider: 'openai',
        model: 'test-model',
        status: 'COMPLETED',
        history_saved: true,
        response_format: 'structured',
        elapsed_ms: 100,
        events: [],
        response: JSON.stringify({
          version: 1,
          title: 'Report',
          summary: '',
          components: [
            {
              type: 'form',
              title: 'Follow-up',
              fields: [{ label: 'Preference', kind: 'text', options: [] }],
            },
          ],
        }),
      },
    });
    show('/playground');
    fireEvent.change(await screen.findByLabelText('Agent'), { target: { value: 'test-agent' } });
    const prompt = (await screen.findByLabelText('Prompt')) as HTMLTextAreaElement;
    fireEvent.change(prompt, { target: { value: 'Existing draft' } });
    const approval = screen.getByRole('checkbox') as HTMLInputElement;
    fireEvent.click(approval);
    fireEvent.change(await screen.findByLabelText('Preference'), {
      target: { value: 'Local choice' },
    });
    expect(prompt.value).toBe('Existing draft');
    fireEvent.click(screen.getByRole('button', { name: 'Add to prompt' }));
    expect(prompt.value).toContain('Existing draft');
    expect(prompt.value).toContain('Local choice');
    expect(approval.checked).toBe(false);
    expect((screen.getByRole('button', { name: 'Run agent' }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('stages structured conversation forms into the composer without sending', async () => {
    const thread = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      title: 'Structured chat',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      archived: false,
      run_count: 1,
      revision: 'b'.repeat(32),
      runs: [
        {
          saved_at: '2026-11-28T12:00:00Z',
          prompt: 'Original',
          run: {
            run_id: 'c'.repeat(32),
            agent: 'diagnostics',
            provider: 'openai' as const,
            model: 'test-model',
            status: 'COMPLETED' as const,
            history_saved: true,
            response_format: 'structured' as const,
            elapsed_ms: 100,
            events: [],
            response: JSON.stringify({
              version: 1,
              title: 'Report',
              summary: '',
              components: [
                {
                  type: 'form',
                  title: 'Follow-up',
                  fields: [{ label: 'Preference', kind: 'text', options: [] }],
                },
              ],
            }),
          },
        },
      ],
    };
    vi.mocked(getConversations).mockResolvedValue({
      threads: [thread],
      capacity: 64,
      run_capacity: 32,
    });
    vi.mocked(getConversation).mockResolvedValue(thread);
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: thread.agent,
      provider: 'openai',
      model: 'test-model',
      ready: true,
      revision: 'a'.repeat(64),
      response_format: 'structured',
      max_output_tokens: 2048,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    show(`/conversations?thread=${thread.id}`);
    const prompt = (await screen.findByLabelText('Message')) as HTMLTextAreaElement;
    fireEvent.change(prompt, { target: { value: 'Existing draft' } });
    const approval = (await screen.findByRole('checkbox', {
      name: /I approve one potentially billable request/,
    })) as HTMLInputElement;
    fireEvent.click(approval);
    fireEvent.change(screen.getByLabelText('Preference'), { target: { value: 'Local choice' } });
    expect(prompt.value).toBe('Existing draft');
    fireEvent.click(screen.getByRole('button', { name: 'Add to prompt' }));
    expect(prompt.value).toContain('Local choice');
    expect(approval.checked).toBe(false);
    expect(sendConversationMessage).not.toHaveBeenCalled();
  });
  it('groups interactions before analysis and renders copied run flowcharts without fetching history detail', async () => {
    const thread = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      title: 'Example notebook',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      archived: false,
      run_count: 1,
      revision: 'b'.repeat(32),
      runs: [
        {
          saved_at: '2026-11-28T12:00:00Z',
          prompt: 'Saved question',
          run: {
            run_id: 'c'.repeat(32),
            response_format: 'markdown' as const,
            agent: 'diagnostics',
            provider: 'demo' as const,
            model: null,
            status: 'COMPLETED' as const,
            history_saved: true,
            response:
              'Saved response\n\n**Important**\n\n```python\nprint("hello")\n```\n\n![remote](https://example.invalid/tracker.png)\n\n[unsafe](javascript:alert%281%29)\n\n<script>alert(1)</script>',
            elapsed_ms: 100,
            input_tokens: 12,
            output_tokens: 8,
            events: [{ stage: 'finished' as const, elapsed_ms: 100 }],
          },
        },
      ],
    };
    vi.mocked(getConversations).mockResolvedValue({
      threads: [thread],
      capacity: 64,
      run_capacity: 32,
    });
    vi.mocked(getConversation).mockResolvedValue(thread);
    vi.mocked(getRunHistory).mockResolvedValue({
      runs: [],
      archived_runs: [],
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
    });
    show('/conversations');
    const nav = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(Array.from(nav.querySelectorAll('a')).map((link) => link.textContent)).toEqual([
      'Overview',
      'Agents',
      'Organizations',
      'Providers',
      'Conversations',
      'Collaboration',
      'Playground',
      'Knowledge',
      'Workflows',
      'Evaluations',
      'History',
      'Readiness',
    ]);
    fireEvent.click(await screen.findByRole('button', { name: /Example notebook/ }));
    expect(await screen.findByText('Saved response')).toBeTruthy();
    expect(screen.getByText('Important').tagName).toBe('STRONG');
    expect(screen.getByText('print("hello")').tagName).toBe('CODE');
    expect(screen.getByText('[Image: remote]')).toBeTruthy();
    expect(screen.getByRole('log').querySelector('img, script')).toBeNull();
    expect(screen.getByText('unsafe').tagName).toBe('SPAN');
    expect(screen.queryByText('Input tokens')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Execution details' }));
    expect(
      await screen.findByRole('region', { name: 'Recorded conversation run diagram' }),
    ).toBeTruthy();
    expect(screen.getByRole('button', { name: /Run finished/ })).toBeTruthy();
    expect(getRunRecord).not.toHaveBeenCalled();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('resumes the URL-selected conversation, shows a pending message and sends only once on Enter', async () => {
    const thread = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      title: 'Resume chat',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      archived: false,
      run_count: 0,
      revision: 'b'.repeat(32),
      runs: [],
    };
    vi.mocked(getConversations).mockResolvedValue({
      threads: [thread, { ...thread, id: 'e'.repeat(32), title: 'Other chat' }],
      capacity: 64,
      run_capacity: 32,
    });
    vi.mocked(getConversation).mockResolvedValue(thread);
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: 'diagnostics',
      provider: 'demo',
      model: null,
      ready: true,
      revision: 'd'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown' as const,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    let finish: (result: Awaited<ReturnType<typeof sendConversationMessage>>) => void = () => {};
    vi.mocked(sendConversationMessage).mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    show(`/conversations?thread=${thread.id}`);
    await screen.findByRole('heading', { name: 'Resume chat' });
    const search = screen.getByLabelText('Search conversations');
    fireEvent.change(search, { target: { value: 'Resume' } });
    expect(screen.queryByRole('button', { name: /Other chat/ })).toBeNull();
    const input = screen.getByLabelText('Message');
    expect(input.classList.contains('openui-textarea')).toBe(true);
    expect(
      screen.getByRole('button', { name: 'Send message' }).classList.contains('openui-icon-button'),
    ).toBe(true);
    fireEvent.change(input, { target: { value: 'Hello again' } });
    await waitFor(() =>
      expect(
        (screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement).disabled,
      ).toBe(false),
    );
    fireEvent.keyDown(input, { key: 'Enter', shiftKey: true });
    expect(sendConversationMessage).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(await screen.findByText('Waiting for response…')).toBeTruthy();
    expect(screen.getByText('Hello again')).toBeTruthy();
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(sendConversationMessage).toHaveBeenCalledTimes(1);
    const completed: Awaited<ReturnType<typeof sendConversationMessage>> = {
      ...thread,
      revision: 'f'.repeat(32),
      run_count: 1,
      runs: [
        {
          saved_at: thread.created_at,
          prompt: 'Hello again',
          run: {
            run_id: 'c'.repeat(32),
            response_format: 'markdown' as const,
            agent: thread.agent,
            provider: 'demo',
            model: null,
            status: 'COMPLETED',
            response: 'Hello back',
            elapsed_ms: 10,
            events: [],
            history_saved: true,
          },
        },
      ],
    };
    finish(completed);
    expect(await screen.findByText('Hello back')).toBeTruthy();
    expect(screen.getAllByText('Hello again')).toHaveLength(1);
    expect(screen.queryByText('Waiting for response…')).toBeNull();
    vi.mocked(getConversation).mockResolvedValue(completed);
    vi.mocked(sendConversationMessage).mockRejectedValueOnce(new Error('Request unavailable'));
    await waitFor(() => expect((input as HTMLTextAreaElement).disabled).toBe(false));
    fireEvent.change(input, { target: { value: 'A follow-up' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(await screen.findByText('Request unavailable')).toBeTruthy();
    await waitFor(() => expect((input as HTMLTextAreaElement).value).toBe('A follow-up'));
    expect(screen.queryByText('Waiting for response…')).toBeNull();
    expect(sendConversationMessage).toHaveBeenCalledTimes(2);
  });
  it('creates a named notebook and requires exact title to delete it without inference', async () => {
    const thread = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      title: 'Research notes',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      archived: false,
      run_count: 0,
      revision: 'b'.repeat(32),
      runs: [],
    };
    vi.mocked(getConversations).mockResolvedValue({ threads: [], capacity: 64, run_capacity: 32 });
    vi.mocked(createConversation).mockResolvedValue(thread);
    vi.mocked(getConversation).mockResolvedValue(thread);
    vi.mocked(getRunHistory).mockResolvedValue({
      runs: [],
      archived_runs: [],
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
    });
    vi.mocked(changeConversation).mockResolvedValue(null);
    show('/conversations');
    fireEvent.click(await screen.findByRole('button', { name: 'New conversation' }));
    await screen.findByRole('option', { name: 'diagnostics' });
    fireEvent.change(await screen.findByLabelText('Conversation agent'), {
      target: { value: 'diagnostics' },
    });
    fireEvent.change(screen.getByLabelText('Conversation title'), {
      target: { value: 'Research notes' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Create conversation' }));
    await waitFor(() => expect(getConversation).toHaveBeenCalled());
    expect(getRunHistory).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole('button', { name: 'Conversation settings' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete conversation' }));
    const button = (await screen.findByRole('button', {
      name: 'Confirm deletion',
    })) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Type exact conversation title'), {
      target: { value: 'Research notes' },
    });
    fireEvent.click(button);
    await waitFor(() =>
      expect(changeConversation).toHaveBeenCalledWith(thread.id, {
        action: 'delete',
        revision: thread.revision,
        confirmation: thread.title,
      }),
    );
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('requires fresh paid approval and sends a conversation message with both revisions', async () => {
    const thread = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      title: 'Chat',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      archived: false,
      run_count: 0,
      revision: 'b'.repeat(32),
      runs: [],
    };
    vi.mocked(getConversations).mockResolvedValue({
      threads: [thread],
      capacity: 64,
      run_capacity: 32,
    });
    vi.mocked(getConversation).mockResolvedValue(thread);
    vi.mocked(getRunHistory).mockResolvedValue({
      runs: [],
      archived_runs: [],
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
    });
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: 'diagnostics',
      provider: 'openai',
      model: 'test',
      ready: true,
      revision: 'd'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown' as const,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    vi.mocked(sendConversationMessage).mockResolvedValue({ ...thread, revision: 'c'.repeat(32) });
    show('/conversations');
    fireEvent.click(await screen.findByRole('button', { name: /Chat/ }));
    const message = await screen.findByLabelText('Message');
    fireEvent.change(message, { target: { value: 'Hello' } });
    const button = screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    const consent = await screen.findByRole('checkbox', {
      name: /I approve one potentially billable request/,
    });
    fireEvent.click(consent);
    fireEvent.change(message, { target: { value: 'Edited' } });
    expect(button.disabled).toBe(true);
    fireEvent.click(consent);
    fireEvent.click(button);
    await waitFor(() =>
      expect(sendConversationMessage).toHaveBeenCalledWith(thread.id, {
        revision: thread.revision,
        plan_revision: 'd'.repeat(64),
        prompt: 'Edited',
        approve_paid: true,
        stream: true,
      }),
    );
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('applies one centered chevron and trailing padding to single-select controls', () => {
    render(
      <>
        <style>{readFileSync('src/styles.css', 'utf8')}</style>
        {['form-field', 'filter-field', 'readiness-config'].map((className) => (
          <div className={className} key={className}>
            <select aria-label={className}>
              <option>Example</option>
            </select>
          </div>
        ))}
        <select multiple aria-label="Multiple">
          <option>Example</option>
        </select>
      </>,
    );
    for (const name of ['form-field', 'filter-field', 'readiness-config']) {
      const style = window.getComputedStyle(screen.getByLabelText(name));
      expect(style.appearance).toBe('none');
      expect(style.backgroundPosition).toBe('calc(100% - 12px) 50%');
      expect(style.paddingInlineEnd).toBe('38px');
      expect(style.backgroundImage).toContain('data:image/svg+xml');
    }
    expect(window.getComputedStyle(screen.getByLabelText('Multiple')).appearance).toBe('auto');
  });
  it('discovers models only on explicit request and saves a selected model in the editor', async () => {
    vi.mocked(discoverModels).mockResolvedValue({
      provider: 'openai',
      status: 'ready',
      models: ['fixture-model', 'other-model'],
      fetched_at: '2026-11-28T12:00:00Z',
      truncated: false,
      error_code: null,
    });
    show('/agents/test-agent/edit');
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
    show('/agents/new');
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
    show('/providers');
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

  it('requires the exact agent name before submitting lifecycle deletion', async () => {
    const preview = {
      name: example.name,
      archived: false,
      active_run: false,
      can_duplicate: true,
      revision: 'a'.repeat(64),
      files: ['runtime/agents/test-agent/definition.json', 'runtime/agents/test-agent/config.json'],
      preserved: ['Run history', 'Provider credentials'],
    };
    vi.mocked(getAgentLifecycle).mockResolvedValue(preview);
    vi.mocked(changeAgentLifecycle).mockImplementation(async () => {
      vi.mocked(getWorkspace).mockResolvedValue({ ...workspace, agents: [diagnostics] });
      return { name: example.name };
    });
    show('/agents');
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }));
    expect(await screen.findByRole('dialog', { name: 'Manage test-agent' })).toBeTruthy();
    expect(await screen.findByText('runtime/agents/test-agent/definition.json')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'delete' } });
    const confirm = screen.getByRole('button', { name: 'Confirm deletion' }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Type the exact agent name to confirm deletion'), {
      target: { value: 'TEST-AGENT' },
    });
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Type the exact agent name to confirm deletion'), {
      target: { value: 'test-agent' },
    });
    expect(confirm.disabled).toBe(false);
    fireEvent.click(confirm);
    expect(await screen.findByText('test-agent deleted.')).toBeTruthy();
    expect(changeAgentLifecycle).toHaveBeenCalledWith('test-agent', {
      action: 'delete',
      revision: preview.revision,
      confirmation: 'test-agent',
    });
  });

  it('restores an archived agent without exposing built-in lifecycle actions', async () => {
    const archived = { ...workspace, agents: [diagnostics], archived_agents: ['test-agent'] };
    vi.mocked(getWorkspace).mockResolvedValue(archived);
    vi.mocked(getAgentLifecycle).mockResolvedValue({
      name: 'test-agent',
      archived: true,
      active_run: false,
      can_duplicate: true,
      revision: 'b'.repeat(64),
      files: ['.agent-state/studio-archived-agents/test-agent/config.json'],
      preserved: [],
    });
    vi.mocked(changeAgentLifecycle).mockImplementation(async () => {
      vi.mocked(getWorkspace).mockResolvedValue(workspace);
      return { name: 'test-agent' };
    });
    show('/agents');
    expect(await screen.findByRole('heading', { name: 'Archived agents (1)' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Manage$/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Manage test-agent' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Restore agent' }));
    expect(await screen.findByText('test-agent restored.')).toBeTruthy();
    expect(changeAgentLifecycle).toHaveBeenCalledWith('test-agent', {
      action: 'restore',
      revision: 'b'.repeat(64),
    });
  });

  it('duplicates a project agent only after entering a distinct valid target name', async () => {
    const preview = {
      name: 'test-agent',
      archived: false,
      active_run: false,
      can_duplicate: true,
      revision: 'c'.repeat(64),
      files: ['runtime/agents/test-agent/config.json'],
      preserved: ['Runtime data'],
    };
    vi.mocked(getAgentLifecycle).mockResolvedValue(preview);
    vi.mocked(changeAgentLifecycle).mockResolvedValue({ name: 'test-copy' });
    show('/agents');
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }));
    fireEvent.change(await screen.findByLabelText('Action'), { target: { value: 'duplicate' } });
    const submit = screen.getByRole('button', { name: 'Duplicate agent' }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('New agent name'), { target: { value: 'test-agent' } });
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('New agent name'), { target: { value: 'test-copy' } });
    expect(submit.disabled).toBe(false);
    fireEvent.click(submit);
    expect(await screen.findByText('Created test-copy from test-agent.')).toBeTruthy();
    expect(changeAgentLifecycle).toHaveBeenCalledWith('test-agent', {
      action: 'duplicate',
      revision: preview.revision,
      new_name: 'test-copy',
    });
  });

  it('shows saved history, retrieves a historical flowchart, and never starts a run', async () => {
    const id = 'a'.repeat(32);
    const run = {
      run_id: id,
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'COMPLETED' as const,
      elapsed_ms: 100,
      history_saved: true,
      events: [{ stage: 'finished' as const, elapsed_ms: 100 }],
    };
    vi.mocked(getRunHistory).mockResolvedValue({
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      archived_runs: [],
      runs: [{ ...run, saved_at: '2026-11-28T12:00:00Z', input_tokens: null, output_tokens: null }],
    });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: '2026-11-28T12:00:00Z',
      prompt: 'Previous prompt',
      run,
    });
    show('/history');
    fireEvent.click(await screen.findByRole('button', { name: /diagnostics/ }));
    expect(await screen.findByText('Previous prompt')).toBeTruthy();
    fireEvent.click(screen.getByRole('link', { name: 'View flowchart' }));
    expect(await screen.findByRole('heading', { name: 'Historical Playground run' })).toBeTruthy();
    expect(await screen.findByRole('button', { name: /Run finished/ })).toBeTruthy();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
    expect(getPlaygroundRun).not.toHaveBeenCalled();
  });

  it('requires explicit confirmation before deleting local run history', async () => {
    const id = 'a'.repeat(32);
    const run = {
      run_id: id,
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'COMPLETED' as const,
      elapsed_ms: 100,
      history_saved: true,
      events: [],
    };
    vi.mocked(getRunHistory).mockResolvedValue({
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      archived_runs: [],
      runs: [{ ...run, saved_at: '2026-11-28T12:00:00Z', input_tokens: null, output_tokens: null }],
    });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: '2026-11-28T12:00:00Z',
      prompt: 'Previous prompt',
      run,
    });
    vi.mocked(deleteRunRecord).mockResolvedValue({
      capacity: 200,
      retention_days: 90,
      runs: [],
      auto_archive: false,
      archive_capacity: 2000,
      archived_runs: [],
    });
    show('/history');
    fireEvent.click(await screen.findByRole('button', { name: /diagnostics/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete run' }));
    expect(deleteRunRecord).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm deletion' }));
    expect(await screen.findByText('Stored run deleted.')).toBeTruthy();
    expect(deleteRunRecord).toHaveBeenCalledWith(id);
  });
  it('archives selected runs and inspects archived responses without executing', async () => {
    const id = 'b'.repeat(32);
    const run = {
      run_id: id,
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'COMPLETED' as const,
      elapsed_ms: 100,
      history_saved: true,
      events: [{ stage: 'finished' as const, elapsed_ms: 100 }],
    };
    const summary = {
      ...run,
      saved_at: '2026-11-28T12:00:00Z',
      input_tokens: null,
      output_tokens: null,
    };
    const initial = {
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      runs: [summary],
      archived_runs: [],
    };
    vi.mocked(getRunHistory).mockResolvedValue(initial);
    vi.mocked(archiveRuns).mockResolvedValue({ ...initial, runs: [], archived_runs: [summary] });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: summary.saved_at,
      prompt: 'Archived prompt',
      run,
    });
    show('/history');
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select matching runs' }));
    fireEvent.click(screen.getByRole('button', { name: 'Archive selected (1)' }));
    expect(await screen.findByText('Selected runs archived.')).toBeTruthy();
    expect(archiveRuns).toHaveBeenCalledWith([id]);
    fireEvent.click(screen.getByRole('button', { name: 'Archives (1)' }));
    fireEvent.click(await screen.findByRole('button', { name: /diagnostics/ }));
    expect(await screen.findByText('Archived prompt')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Archive run' })).toBeNull();
    fireEvent.click(screen.getByRole('link', { name: 'View flowchart' }));
    expect(await screen.findByRole('heading', { name: 'Historical Playground run' })).toBeTruthy();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('saves explicit history retention and automatic archive settings', async () => {
    const initial = {
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      runs: [],
      archived_runs: [],
    };
    vi.mocked(getRunHistory).mockResolvedValue(initial);
    vi.mocked(updateHistorySettings).mockResolvedValue({
      ...initial,
      retention_days: 45,
      capacity: 100,
      auto_archive: true,
    });
    show('/history');
    fireEvent.change(await screen.findByLabelText('Retention (days)'), { target: { value: '45' } });
    fireEvent.change(screen.getByLabelText('History capacity'), { target: { value: '100' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /Automatically archive/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Save history settings' }));
    expect(await screen.findByText('History settings saved.')).toBeTruthy();
    expect(updateHistorySettings).toHaveBeenCalledWith({
      retention_days: 45,
      capacity: 100,
      auto_archive: true,
    });
  });
  it('imports selected local JSON into archives without running an agent', async () => {
    const initial = {
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      runs: [],
      archived_runs: [],
    };
    const bundle = {
      version: 1 as const,
      records: [
        {
          saved_at: '2026-11-28T12:00:00Z',
          prompt: 'Imported prompt',
          run: {
            run_id: 'c'.repeat(32),
            response_format: 'markdown' as const,
            agent: 'diagnostics',
            provider: 'demo' as const,
            model: null,
            status: 'COMPLETED' as const,
            elapsed_ms: 100,
            history_saved: true,
            events: [],
          },
        },
      ],
    };
    vi.mocked(getRunHistory).mockResolvedValue(initial);
    vi.mocked(importArchive).mockResolvedValue(initial);
    show('/history');
    fireEvent.click(await screen.findByRole('button', { name: 'Archives (0)' }));
    const file = new File([JSON.stringify(bundle)], 'studio-run-archive.json', {
      type: 'application/json',
    });
    Object.defineProperty(file, 'text', { value: async () => JSON.stringify(bundle) });
    fireEvent.change(screen.getByLabelText('Import archive JSON'), { target: { files: [file] } });
    expect(await screen.findByText('Archive imported; identical runs skipped.')).toBeTruthy();
    expect(importArchive).toHaveBeenCalledWith(bundle);
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('prefills a review from recorded history without automatically scoring it', async () => {
    const id = 'a'.repeat(32);
    vi.mocked(getEvaluationCases).mockResolvedValue({
      revision: 'b'.repeat(64),
      cases: [{ id: 'math', prompt: 'What is 2 + 2?', criteria: ['Answer 4'], critical: true }],
    });
    vi.mocked(getEvaluationReviews).mockResolvedValue({ reviews: [] });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: '2026-11-28T12:00:00Z',
      prompt: 'What is 2 + 2?',
      run: {
        run_id: id,
        response_format: 'markdown' as const,
        agent: 'diagnostics',
        provider: 'demo',
        model: null,
        status: 'COMPLETED',
        response: '4',
        history_saved: true,
        elapsed_ms: 100,
        events: [],
      },
    });
    show(`/evaluations?run=${id}`);
    expect(
      ((await screen.findByLabelText('Response under review')) as HTMLTextAreaElement).value,
    ).toBe('4');
    expect((screen.getByLabelText('Criterion 1 result') as HTMLSelectElement).value).toBe(
      'not-run',
    );
    expect(createEvaluationReview).not.toHaveBeenCalled();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
  it('reviews a supplied answer manually, records evidence and shows the saved result', async () => {
    const evalCase = {
      id: 'math',
      prompt: 'What is 2 + 2?',
      criteria: ['Answer 4', 'No tools'],
      critical: true,
    };
    vi.mocked(getEvaluationCases).mockResolvedValue({
      revision: 'a'.repeat(64),
      cases: [evalCase],
    });
    vi.mocked(getEvaluationReviews).mockResolvedValue({ reviews: [] });
    const record = {
      id: 'b'.repeat(32),
      created_at: '2026-11-28T12:00:00Z',
      case: evalCase,
      suite_revision: 'a'.repeat(64),
      subject: 'Example model',
      reviewer: 'Tester',
      answer: '4',
      scores: [
        { criterion_index: 0, status: 'pass' as const, evidence: 'Answer contains 4' },
        { criterion_index: 1, status: 'not-run' as const, evidence: null },
      ],
      status: 'incomplete' as const,
    };
    vi.mocked(createEvaluationReview).mockResolvedValue(record);
    vi.mocked(getEvaluationReview).mockResolvedValue(record);
    show('/evaluations');
    fireEvent.change(await screen.findByLabelText('Subject'), {
      target: { value: record.subject },
    });
    fireEvent.change(screen.getByLabelText('Reviewer'), { target: { value: record.reviewer } });
    fireEvent.change(screen.getByLabelText('Response under review'), {
      target: { value: record.answer },
    });
    fireEvent.change(screen.getByLabelText('Criterion 1 result'), { target: { value: 'pass' } });
    const evidence = screen.getByLabelText('Criterion 1 evidence') as HTMLTextAreaElement;
    expect(evidence.required).toBe(true);
    fireEvent.change(evidence, { target: { value: 'Answer contains 4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save review' }));
    expect(await screen.findByText('Evaluation review saved locally.')).toBeTruthy();
    expect(await screen.findByText('Answer contains 4')).toBeTruthy();
    expect(createEvaluationReview).toHaveBeenCalledWith(
      expect.objectContaining({ case_id: 'math', answer: '4', scores: record.scores }),
    );
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('requires fresh approval for a live judge and saves a separate automated result', async () => {
    const evalCase = {
      id: 'math',
      prompt: 'What is 2 + 2?',
      criteria: ['Answer 4'],
      critical: true,
    };
    const revision = 'a'.repeat(64);
    vi.mocked(getEvaluationCases).mockResolvedValue({ revision, cases: [evalCase] });
    vi.mocked(getEvaluationReviews).mockResolvedValue({ reviews: [] });
    const record = {
      id: 'b'.repeat(32),
      created_at: '2026-11-28T12:00:00Z',
      case: evalCase,
      suite_revision: revision,
      subject: 'Example',
      reviewer: 'Automated judge',
      answer: '4',
      scores: [{ criterion_index: 0, status: 'pass' as const, evidence: 'Correct answer' }],
      status: 'pass' as const,
      judge: {
        provider: 'openai' as const,
        model: 'fixture-model',
        rubric_id: 'criterion-evidence',
        rubric_version: '1',
        pass_threshold: 1,
        results: [{ criterion_index: 0, score: 1, rationale: 'Correct answer' }],
      },
    };
    vi.mocked(judgeEvaluation).mockResolvedValue(record);
    vi.mocked(getEvaluationReview).mockResolvedValue(record);
    show('/evaluations');
    fireEvent.change(await screen.findByLabelText('Subject'), { target: { value: 'Example' } });
    fireEvent.change(screen.getByLabelText('Response under review'), { target: { value: '4' } });
    fireEvent.change(screen.getByLabelText('Judge provider'), { target: { value: 'openai' } });
    fireEvent.change(screen.getByLabelText('Judge model'), { target: { value: 'fixture-model' } });
    const button = screen.getByRole('button', { name: 'Run automated judge' }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.click(
      screen.getByRole('checkbox', { name: /I approve one potentially billable request/ }),
    );
    fireEvent.change(screen.getByLabelText('Response under review'), {
      target: { value: '4 revised' },
    });
    expect(button.disabled).toBe(true);
    fireEvent.click(
      screen.getByRole('checkbox', { name: /I approve one potentially billable request/ }),
    );
    fireEvent.click(button);
    expect(await screen.findByText('Automated assessment saved locally.')).toBeTruthy();
    expect(judgeEvaluation).toHaveBeenCalledWith(
      expect.objectContaining({ answer: '4 revised', approve_paid: true, provider: 'openai' }),
    );
    expect(createEvaluationReview).not.toHaveBeenCalled();
  });

  it('filters saved evaluation reviews and opens their immutable snapshot', async () => {
    const evalCase = {
      id: 'math',
      prompt: 'What is 2 + 2?',
      criteria: ['Answer 4'],
      critical: true,
    };
    vi.mocked(getEvaluationCases).mockResolvedValue({
      revision: 'a'.repeat(64),
      cases: [evalCase],
    });
    vi.mocked(getEvaluationReviews).mockResolvedValue({
      reviews: [
        {
          id: 'a'.repeat(32),
          created_at: '2026-11-28T12:00:00Z',
          case_id: 'math',
          subject: 'Passing model',
          reviewer: 'Tester',
          status: 'pass',
          passed: 1,
          failed: 0,
          not_run: 0,
          automated: false,
        },
        {
          id: 'b'.repeat(32),
          created_at: '2026-11-28T12:00:00Z',
          case_id: 'math',
          subject: 'Failing model',
          reviewer: 'Tester',
          status: 'fail',
          passed: 0,
          failed: 1,
          not_run: 0,
          automated: false,
        },
      ],
    });
    vi.mocked(getEvaluationReview).mockResolvedValue({
      id: 'b'.repeat(32),
      created_at: '2026-11-28T12:00:00Z',
      case: evalCase,
      suite_revision: 'a'.repeat(64),
      subject: 'Failing model',
      reviewer: 'Tester',
      answer: '5',
      scores: [{ criterion_index: 0, status: 'fail', evidence: 'Wrong answer' }],
      status: 'fail',
    });
    show('/evaluations');
    fireEvent.change(await screen.findByLabelText('Review status'), { target: { value: 'fail' } });
    expect(screen.queryByText('Passing model')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Failing model/ }));
    expect(await screen.findByText('Wrong answer')).toBeTruthy();
  });
  it('shows agent configuration relationships and switches the selected node', async () => {
    show('/workflows');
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
    show('/workflows');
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
    show('/workflows');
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
    show('/workflows');
    fireEvent.click(screen.getByRole('button', { name: 'Latest execution' }));
    expect(await screen.findByText('RUNNING')).toBeTruthy();
    expect(await screen.findByText('COMPLETED', {}, { timeout: 2500 })).toBeTruthy();
    const calls = vi.mocked(getPlaygroundRun).mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 1200));
    expect(getPlaygroundRun).toHaveBeenCalledTimes(calls);
  });

  it('creates a local document and explicitly transfers a matching excerpt to Playground', async () => {
    const doc = {
      id: 'a'.repeat(32),
      title: 'Product guide',
      source: 'Fixture',
      text: 'Warranty coverage lasts twelve months.',
      updated_at: '2026-11-27',
    };
    vi.mocked(getKnowledge).mockResolvedValue({ revision: 'a'.repeat(64), documents: [] });
    vi.mocked(saveKnowledge).mockResolvedValue({ revision: 'b'.repeat(64), documents: [doc] });
    vi.mocked(searchKnowledge).mockResolvedValue([
      { id: doc.id, title: doc.title, source: doc.source, excerpt: doc.text, matched_terms: 1 },
    ]);
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: 'diagnostics',
      provider: 'demo',
      model: null,
      ready: true,
      revision: 'a'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown' as const,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    show('/knowledge');
    fireEvent.click(await screen.findByRole('button', { name: 'Add document' }));
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: doc.title } });
    fireEvent.change(screen.getByLabelText('Source'), { target: { value: doc.source } });
    fireEvent.change(screen.getByLabelText('Document text'), { target: { value: doc.text } });
    fireEvent.click(screen.getByRole('button', { name: 'Save document' }));
    expect(await screen.findByText('Document saved locally.')).toBeTruthy();
    expect(saveKnowledge).toHaveBeenCalledWith(
      'diagnostics',
      expect.objectContaining({ title: doc.title, text: doc.text }),
    );
    fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'warranty' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Use excerpt in Playground' }));
    const prompt = (await screen.findByLabelText('Prompt')) as HTMLTextAreaElement;
    expect(prompt.value).toContain(doc.text);
    expect(prompt.value).toContain('untrusted evidence');
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('requires confirmation before removing a knowledge document', async () => {
    const doc = {
      id: 'a'.repeat(32),
      title: 'Product guide',
      source: 'Fixture',
      text: 'Warranty coverage lasts twelve months.',
      updated_at: '2026-11-27',
    };
    vi.mocked(getKnowledge).mockResolvedValue({ revision: 'a'.repeat(64), documents: [doc] });
    vi.mocked(removeKnowledge).mockResolvedValue({ revision: 'b'.repeat(64), documents: [] });
    show('/knowledge');
    fireEvent.click(await screen.findByRole('button', { name: /Product guide/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
    expect(removeKnowledge).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm removal' }));
    expect(await screen.findByText('Document removed.')).toBeTruthy();
    expect(removeKnowledge).toHaveBeenCalledWith('diagnostics', doc.id, 'a'.repeat(64));
  });

  it('builds a local index and previews hybrid results without inference', async () => {
    const revision = 'a'.repeat(64);
    vi.mocked(getKnowledge).mockResolvedValue({
      revision,
      documents: [
        {
          id: 'a'.repeat(32),
          title: 'Product guide',
          source: 'Fixture',
          text: 'Warranty exchange',
          updated_at: '2026-11-28',
        },
      ],
    });
    vi.mocked(changeKnowledgeIndex).mockResolvedValue({
      status: 'ready',
      revision,
      indexed_revision: revision,
      indexed_at: '2026-11-28T12:00:00Z',
      document_count: 1,
      chunk_count: 1,
      dimensions: 256,
      algorithm: 'corpus-context-v1',
    });
    vi.mocked(retrieveKnowledge).mockResolvedValue([
      {
        id: 'a'.repeat(32),
        title: 'Relevant excerpt',
        source: 'Fixture',
        excerpt: 'Warranty exchange',
        matched_terms: 1,
        score: 0.8,
        similarity: 0.7,
        offset: 0,
      },
    ]);
    show('/knowledge');
    fireEvent.click(await screen.findByRole('button', { name: 'Build index' }));
    expect(await screen.findByText('ready')).toBeTruthy();
    expect(changeKnowledgeIndex).toHaveBeenCalledWith('diagnostics', revision, 'rebuild');
    fireEvent.change(screen.getByLabelText('Search mode'), { target: { value: 'hybrid' } });
    fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'warranty' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByText('Relevant excerpt')).toBeTruthy();
    expect(retrieveKnowledge).toHaveBeenCalledWith('diagnostics', 'warranty', 'hybrid');
    expect(startPlaygroundRun).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Clear index' }));
    expect(changeKnowledgeIndex).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Confirm clear index' }));
    await waitFor(() =>
      expect(changeKnowledgeIndex).toHaveBeenCalledWith('diagnostics', revision, 'clear'),
    );
  });

  it('adds a reviewed local excerpt to the Playground prompt and resets paid approval', async () => {
    vi.mocked(getPlaygroundPlan).mockImplementation(async (agent) => ({
      agent,
      provider: 'openai',
      model: 'test-model',
      ready: true,
      revision: 'a'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown' as const,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    }));
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    vi.mocked(searchKnowledge).mockResolvedValue([
      {
        id: 'a'.repeat(32),
        title: 'Reference',
        source: 'Fixture',
        excerpt: 'Warranty policy',
        matched_terms: 1,
      },
    ]);
    show('/playground');
    const prompt = (await screen.findByLabelText('Prompt')) as HTMLTextAreaElement;
    fireEvent.change(prompt, { target: { value: 'Question' } });
    const approval = screen.getByRole('checkbox') as HTMLInputElement;
    fireEvent.click(approval);
    fireEvent.click(screen.getByRole('button', { name: 'Preview local knowledge' }));
    fireEvent.change(await screen.findByLabelText('Retrieval query'), {
      target: { value: 'warranty' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Add excerpt to prompt' }));
    expect(prompt.value).toContain('Warranty policy');
    expect(prompt.value).toContain('untrusted evidence');
    expect(approval.checked).toBe(false);
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('requires explicit approval for a paid Playground run and displays the result', async () => {
    vi.mocked(getPlaygroundPlan).mockImplementation(async (agent) => ({
      agent,
      provider: agent === 'test-agent' ? 'openai' : 'demo',
      model: agent === 'test-agent' ? 'test-model' : null,
      ready: true,
      revision: agent === 'test-agent' ? 'a'.repeat(64) : 'b'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown' as const,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    }));
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    vi.mocked(startPlaygroundRun).mockResolvedValue({
      run_id: 'a'.repeat(32),
      response_format: 'markdown' as const,
      agent: 'test-agent',
      provider: 'openai',
      model: 'test-model',
      status: 'COMPLETED',
      history_saved: true,
      outcome: 'COMPLETED',
      response: 'Synthetic answer',
      elapsed_ms: 25,
      input_tokens: 5,
      output_tokens: 10,
      events: [{ stage: 'finished', elapsed_ms: 25 }],
    });
    show('/playground');
    const selector = await screen.findByLabelText('Agent');
    fireEvent.change(selector, { target: { value: 'test-agent' } });
    const prompt = await screen.findByLabelText('Prompt');
    fireEvent.change(prompt, { target: { value: 'Hello' } });
    const run = screen.getByRole('button', { name: 'Run agent' }) as HTMLButtonElement;
    expect(run.disabled).toBe(true);
    fireEvent.click(screen.getByRole('checkbox'));
    expect(run.disabled).toBe(false);
    fireEvent.click(run);
    expect(await screen.findByText('Synthetic answer')).toBeTruthy();
    expect(startPlaygroundRun).toHaveBeenCalledWith({
      agent: 'test-agent',
      revision: 'a'.repeat(64),
      prompt: 'Hello',
      approve_paid: true,
      stream: true,
    });
    expect((screen.getByRole('checkbox') as HTMLInputElement).checked).toBe(false);
  });

  it('requests cancellation for the current run', async () => {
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
    vi.mocked(getPlaygroundPlan).mockResolvedValue({
      agent: 'diagnostics',
      provider: 'demo',
      model: null,
      ready: true,
      revision: 'a'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown' as const,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    });
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: active });
    vi.mocked(cancelPlaygroundRun).mockResolvedValue({ run: { ...active, status: 'CANCELLING' } });
    show('/playground');
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel run' }));
    expect(await screen.findByText(/Waiting for the in-flight request/)).toBeTruthy();
    expect(cancelPlaygroundRun).toHaveBeenCalledWith(active.run_id);
  });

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

  it('shows completion feedback for explicit readiness checks', async () => {
    show('/readiness');
    expect(await screen.findByText('Checks completed')).toBeTruthy();
    expect(screen.getByText(/Last checked:/)).toBeTruthy();
    expect(screen.getByText(/2.5 ms/)).toBeTruthy();
    const previous = vi.mocked(getReadiness).mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Run checks' }));
    await waitFor(() => expect(vi.mocked(getReadiness).mock.calls.length).toBe(previous + 1));
  });

  it('reviews and creates an agent only after explicit confirmation', async () => {
    show('/agents/new');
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

  it('saves settings using the loaded revision and reports success', async () => {
    show('/agents/test-agent/edit');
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
    show('/providers');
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

  it('retains instructions after a rejected stale save', async () => {
    vi.mocked(saveAgentInstructions).mockRejectedValueOnce(
      new Error('Instructions changed; reload before saving'),
    );
    show('/agents/test-agent/edit');
    await screen.findByRole('heading', { name: 'test-agent' });
    const input = screen.getByLabelText(/Agent instructions/);
    fireEvent.change(input, { target: { value: 'New draft' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save instructions' }));
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect((input as HTMLTextAreaElement).value).toBe('New draft');
    expect(saveAgentInstructions).toHaveBeenCalledWith('test-agent', 'b'.repeat(64), 'New draft');
  });
});
