import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  type CollaborationDetail,
  getPlaygroundPlan,
  getCollaborations,
  getCollaboration,
  getLiveProgress,
  createCollaboration,
  contributeCollaboration,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Collaboration', () => {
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
      layout: [null, { x: 238, y: 50 }],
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
    renderStudio('/collaboration');
    expect(await screen.findByRole('img', { name: 'Workflow dependency diagram' })).toBeTruthy();
    fireEvent.change(await screen.findByLabelText('Title'), {
      target: { value: 'Editorial team' },
    });
    fireEvent.change(screen.getByLabelText('Shared objective'), {
      target: { value: 'Improve article' },
    });
    fireEvent.change(screen.getByLabelText('Role to move'), { target: { value: '1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Move role down' }));
    fireEvent.click(screen.getByRole('button', { name: 'Create collaboration' }));
    await waitFor(() =>
      expect(createCollaboration).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Editorial team',
          objective: 'Improve article',
          handoffs: [{ source: 0, target: 1 }],
          layout: session.layout,
          assignments: expect.arrayContaining([
            expect.objectContaining({ role: 'Author' }),
            expect.objectContaining({ role: 'Reviewer' }),
          ]),
        }),
      ),
    );
    expect(await screen.findByRole('heading', { name: 'Editorial team' })).toBeTruthy();
    const reviewer = screen.getByRole('button', { name: 'Inspect Reviewer · Blocked' });
    expect(reviewer.getAttribute('transform')).toBe('translate(238,50)');
    fireEvent.keyDown(reviewer, { key: 'Enter' });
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
    const diagram = screen.getByRole('img', { name: 'Workflow dependency diagram' });
    expect(diagram.querySelector('[data-role-slot="1"]')?.getAttribute('transform')).toBe(
      'translate(238,50)',
    );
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
    renderStudio(`/collaboration?session=${session.id}`);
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
    fireEvent.click(screen.getByRole('button', { name: /Approve 5 paid sends/ }));
    expect(contributeCollaboration).not.toHaveBeenCalled();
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
    expect(screen.getByText('4 approved paid sends remaining')).toBeTruthy();
  });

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
    handoffs: [],
    members: [
      { role: 'Author', agent: 'diagnostics', responsibility: 'Draft', record: null },
      { role: 'Reviewer', agent: 'test-agent', responsibility: 'Review', record: null },
    ],
  };
  const plan = {
    agent: 'diagnostics',
    provider: 'demo' as const,
    model: null,
    ready: true,
    revision: 'c'.repeat(64),
    response_format: 'markdown' as const,
    max_output_tokens: 2048,
    max_context_bytes: 65536,
    deadline_seconds: 60,
    request_timeout_seconds: 30,
  };

  it('keeps an edited prompt when switching roles', async () => {
    vi.mocked(getCollaborations).mockResolvedValue({ sessions: [session], capacity: 32 });
    vi.mocked(getCollaboration).mockResolvedValue(session);
    vi.mocked(getPlaygroundPlan).mockResolvedValue(plan);
    renderStudio(`/collaboration?session=${session.id}`);
    const value = () => (screen.getByLabelText('Contribution prompt') as HTMLTextAreaElement).value;
    fireEvent.change(await screen.findByLabelText('Contribution prompt'), {
      target: { value: 'My edited prompt' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Reviewer.*test-agent/ }));
    await waitFor(() => expect(value()).toContain('Your role: Reviewer'));
    fireEvent.click(screen.getByRole('button', { name: /Author.*diagnostics/ }));
    await waitFor(() => expect(value()).toBe('My edited prompt'));
  });

  it('shows progress and Cancel again after returning to a running role', async () => {
    const runId = 'd'.repeat(32);
    const running = (finished: boolean): CollaborationDetail => ({
      ...session,
      members: session.members.map((member, index) =>
        index === 1
          ? {
              ...member,
              record: {
                saved_at: session.created_at,
                prompt: 'Review this',
                run: {
                  run_id: runId,
                  agent: 'test-agent',
                  provider: 'openai',
                  model: 'test',
                  status: finished ? 'COMPLETED' : 'FAILED',
                  outcome: finished ? 'COMPLETED' : 'INTERRUPTED',
                  response: finished ? 'The review' : null,
                  response_format: 'markdown',
                  elapsed_ms: 10,
                  history_saved: true,
                  events: [{ stage: finished ? 'finished' : 'accepted', elapsed_ms: 0 }],
                },
              },
            }
          : member,
      ),
    });
    vi.mocked(getCollaborations).mockResolvedValue({ sessions: [session], capacity: 32 });
    vi.mocked(getCollaboration).mockResolvedValue(running(false));
    vi.mocked(getPlaygroundPlan).mockResolvedValue(plan);
    vi.mocked(getLiveProgress).mockResolvedValue({
      active: {
        run_id: runId,
        surface: 'collaboration',
        owner: session.id,
        member: 1,
        status: 'RUNNING',
        response: 'Partial review',
        elapsed_ms: 1000,
      },
    });
    renderStudio(`/collaboration?session=${session.id}`);
    expect(await screen.findByRole('button', { name: 'Cancel request' })).toBeTruthy();
    expect(screen.getByText('Partial review')).toBeTruthy();
    expect(screen.queryByText(/No response recorded/)).toBeNull();
    vi.mocked(getLiveProgress).mockResolvedValue({ active: null });
    vi.mocked(getCollaboration).mockResolvedValue(running(true));
    expect(await screen.findByText('The review')).toBeTruthy();
  });
});
