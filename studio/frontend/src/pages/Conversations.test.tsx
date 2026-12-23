import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  getPlaygroundPlan,
  getRunHistory,
  getConversations,
  getConversation,
  getLiveProgress,
  createConversation,
  changeConversation,
  sendConversationMessage,
  startPlaygroundRun,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Conversations', () => {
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
    renderStudio(`/conversations?thread=${thread.id}`);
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
    renderStudio(`/conversations?thread=${thread.id}`);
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
    renderStudio('/conversations');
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
      cost: {
        input_per_million: 1,
        output_per_million: 10,
        request_tokens: 1000,
        message_tokens: 16,
      },
    });
    vi.mocked(sendConversationMessage).mockResolvedValue({ ...thread, revision: 'c'.repeat(32) });
    renderStudio('/conversations');
    fireEvent.click(await screen.findByRole('button', { name: /Chat/ }));
    const message = await screen.findByLabelText('Message');
    fireEvent.change(message, { target: { value: 'Hello' } });
    const button = screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    const consent = await screen.findByRole('checkbox', {
      name: /I approve one potentially billable request/,
    });
    expect(consent.closest('label')?.textContent).toMatch(/at most \$0\.02\d\d/);
    expect(screen.getByText(/All 5 together cost at most \$0\.4\d+/)).toBeTruthy();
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
    fireEvent.click(await screen.findByRole('button', { name: /Approve 5 paid sends/ }));
    expect(screen.getByText('5 approved paid sends remaining')).toBeTruthy();
    expect(sendConversationMessage).toHaveBeenCalledTimes(1);
    fireEvent.change(message, { target: { value: 'Follow-up' } });
    fireEvent.click(button);
    await waitFor(() =>
      expect(sendConversationMessage).toHaveBeenCalledWith(
        thread.id,
        expect.objectContaining({ prompt: 'Follow-up', approve_paid: true }),
      ),
    );
    expect(screen.getByText('4 approved paid sends remaining')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Revoke allowance' }));
    fireEvent.change(message, { target: { value: 'Third message' } });
    expect(button.disabled).toBe(true);
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  const base = {
    id: 'a'.repeat(32),
    agent: 'diagnostics',
    title: 'First chat',
    created_at: '2026-11-28T12:00:00Z',
    updated_at: '2026-11-28T12:00:00Z',
    archived: false,
    run_count: 0,
    revision: 'b'.repeat(32),
    runs: [],
  };
  const demoPlan = {
    agent: 'diagnostics',
    provider: 'demo' as const,
    model: null,
    ready: true,
    revision: 'd'.repeat(64),
    max_output_tokens: 2048,
    response_format: 'markdown' as const,
    max_context_bytes: 65536,
    deadline_seconds: 60,
    request_timeout_seconds: 30,
  };

  it('keeps unsent text when switching conversations and pages', async () => {
    const other = { ...base, id: 'e'.repeat(32), title: 'Other chat' };
    vi.mocked(getConversations).mockResolvedValue({
      threads: [base, other],
      capacity: 64,
      run_capacity: 32,
    });
    vi.mocked(getConversation).mockImplementation(async (id) => (id === base.id ? base : other));
    vi.mocked(getPlaygroundPlan).mockResolvedValue(demoPlan);
    renderStudio(`/conversations?thread=${base.id}`);
    const value = () => (screen.getByLabelText('Message') as HTMLTextAreaElement).value;
    fireEvent.change(await screen.findByLabelText('Message'), { target: { value: 'My draft' } });
    fireEvent.click(await screen.findByRole('button', { name: /Other chat/ }));
    await screen.findByRole('heading', { name: 'Other chat' });
    expect(value()).toBe('');
    fireEvent.click(screen.getByRole('button', { name: /First chat/ }));
    await screen.findByRole('heading', { name: 'First chat' });
    expect(value()).toBe('My draft');
    fireEvent.click(screen.getByRole('link', { name: 'Overview' }));
    await waitFor(() => expect(screen.queryByLabelText('Message')).toBeNull());
    fireEvent.click(screen.getByRole('link', { name: 'Conversations' }));
    fireEvent.click(await screen.findByRole('button', { name: /First chat/ }));
    await screen.findByRole('heading', { name: 'First chat' });
    expect(value()).toBe('My draft');
  });

  it('shows progress and Cancel again after returning to a running conversation', async () => {
    const runId = 'c'.repeat(32);
    const thread = (finished: boolean) => ({
      ...base,
      run_count: 1,
      runs: [
        {
          saved_at: base.created_at,
          prompt: 'Long question',
          run: {
            run_id: runId,
            agent: base.agent,
            provider: 'openai' as const,
            model: 'test',
            status: finished ? ('COMPLETED' as const) : ('FAILED' as const),
            outcome: finished ? 'COMPLETED' : 'INTERRUPTED',
            response: finished ? 'The answer' : null,
            response_format: 'markdown' as const,
            elapsed_ms: 10,
            history_saved: true,
            events: finished
              ? [{ stage: 'finished' as const, elapsed_ms: 10 }]
              : [{ stage: 'accepted' as const, elapsed_ms: 0 }],
          },
        },
      ],
    });
    vi.mocked(getConversations).mockResolvedValue({
      threads: [base],
      capacity: 64,
      run_capacity: 32,
    });
    // The copy from before the message was sent is replaced by one that includes it.
    vi.mocked(getConversation).mockResolvedValueOnce(base).mockResolvedValue(thread(false));
    vi.mocked(getPlaygroundPlan).mockResolvedValue(demoPlan);
    vi.mocked(getLiveProgress).mockResolvedValue({
      active: {
        run_id: runId,
        surface: 'conversation',
        owner: base.id,
        member: null,
        status: 'RUNNING',
        response: 'Partial text',
        elapsed_ms: 4200,
      },
    });
    renderStudio(`/conversations?thread=${base.id}`);
    expect(await screen.findByRole('button', { name: 'Cancel request' })).toBeTruthy();
    expect(await screen.findByText('Long question')).toBeTruthy();
    expect(screen.getByText('Partial text')).toBeTruthy();
    expect(screen.queryByText(/Request interrupted/)).toBeNull();
    expect((screen.getByLabelText('Message') as HTMLTextAreaElement).disabled).toBe(true);
    // The timer changes several times a second, so it must stay out of live announcements.
    const timer = screen.getByText('4.2s');
    expect(timer.closest('[role="status"]')).toBeNull();
    expect(timer.closest('[aria-live]')?.getAttribute('aria-live')).toBe('off');
    vi.mocked(getLiveProgress).mockResolvedValue({ active: null });
    vi.mocked(getConversation).mockResolvedValue(thread(true));
    expect(await screen.findByText('The answer')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Cancel request' })).toBeNull();
    expect((screen.getByLabelText('Message') as HTMLTextAreaElement).disabled).toBe(false);
  });
});
