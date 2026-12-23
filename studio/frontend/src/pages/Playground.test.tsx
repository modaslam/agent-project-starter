import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  cancelPlaygroundRun,
  checkLocalModel,
  discoverLocalModels,
  getPlaygroundPlan,
  getPlaygroundRun,
  previewWebPage,
  runLocalModel,
  searchKnowledge,
  getKnowledgeIndex,
  startPlaygroundRun,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Playground', () => {
  it('requires checking the selected Ollama model before an explicit local test', async () => {
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    vi.mocked(getPlaygroundPlan).mockImplementation(async (agent) => ({
      agent,
      provider: 'demo',
      model: null,
      ready: true,
      revision: 'a'.repeat(64),
      response_format: 'markdown',
      max_output_tokens: 2048,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    }));
    vi.mocked(discoverLocalModels).mockResolvedValue({
      models: ['fixture:latest', 'other:latest'],
      truncated: false,
    });
    vi.mocked(checkLocalModel).mockResolvedValue({ digest: 'a'.repeat(64) });
    vi.mocked(runLocalModel).mockResolvedValue({
      response: 'Synthetic local answer',
      metrics_saved: true,
    });
    renderStudio('/playground');
    expect(discoverLocalModels).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByText('Local model playground'));
    fireEvent.click(screen.getByRole('button', { name: 'Discover local models' }));
    const select = await screen.findByLabelText('Local model');
    fireEvent.change(screen.getByLabelText('Local test prompt'), {
      target: { value: 'Sample prompt' },
    });
    const run = screen.getByRole<HTMLButtonElement>('button', { name: 'Run local test' });
    expect(run.disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Check model' }));
    await screen.findByText('Model is installed and supports text generation.');
    fireEvent.change(select, { target: { value: 'other:latest' } });
    expect(run.disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Check model' }));
    await screen.findByText('Model is installed and supports text generation.');
    expect(checkLocalModel).toHaveBeenLastCalledWith('other:latest');
    expect(runLocalModel).not.toHaveBeenCalled();
    fireEvent.click(run);
    expect(await screen.findByText('Synthetic local answer')).toBeTruthy();
    expect(runLocalModel).toHaveBeenCalledExactlyOnceWith({
      model: 'other:latest',
      digest: 'a'.repeat(64),
      prompt: 'Sample prompt',
    });
  });

  it('says that an Ollama agent runs a real local model', async () => {
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    vi.mocked(getPlaygroundPlan).mockImplementation(async (agent) => ({
      agent,
      provider: 'ollama',
      model: 'fixture:latest',
      ready: true,
      revision: 'a'.repeat(64),
      response_format: 'markdown',
      max_output_tokens: 2048,
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    }));
    renderStudio('/playground');
    expect(
      await screen.findByText(/runs the installed Ollama model on this computer/),
    ).toBeTruthy();
    expect(screen.queryByText(/does not perform inference/)).toBeNull();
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
    renderStudio('/playground');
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

  it('adds a reviewed local excerpt to the Playground prompt and resets paid approval', async () => {
    vi.mocked(getKnowledgeIndex).mockResolvedValue({
      status: 'missing',
      revision: 'a'.repeat(64),
      indexed_revision: null,
      indexed_at: null,
      document_count: 0,
      chunk_count: 0,
      dimensions: 256,
      algorithm: 'corpus-context-v1',
      collections: ['Support'],
    });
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
    renderStudio('/playground');
    const prompt = (await screen.findByLabelText('Prompt')) as HTMLTextAreaElement;
    fireEvent.change(prompt, { target: { value: 'Question' } });
    const approval = screen.getByRole('checkbox') as HTMLInputElement;
    fireEvent.click(approval);
    fireEvent.click(screen.getByRole('button', { name: 'Preview local knowledge' }));
    fireEvent.change(await screen.findByLabelText('Search collection'), {
      target: { value: 'Support' },
    });
    fireEvent.change(await screen.findByLabelText('Retrieval query'), {
      target: { value: 'warranty' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Add excerpt to prompt' }));
    expect(searchKnowledge).toHaveBeenCalledWith('diagnostics', 'warranty', 'Support', undefined);
    expect(prompt.value).toContain('Warranty policy');
    expect(prompt.value).toContain('untrusted evidence');
    expect(approval.checked).toBe(false);
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('previews webpage text before adding it to a prompt and clearing paid approval', async () => {
    vi.mocked(getPlaygroundPlan).mockImplementation(async (agent) => ({
      agent,
      provider: 'openai',
      model: 'test-model',
      ready: true,
      revision: 'a'.repeat(64),
      max_output_tokens: 2048,
      response_format: 'markdown',
      max_context_bytes: 65536,
      deadline_seconds: 60,
      request_timeout_seconds: 30,
    }));
    vi.mocked(getPlaygroundRun).mockResolvedValue({ run: null });
    const url = 'https://example.com/article';
    vi.mocked(previewWebPage).mockResolvedValue({
      url,
      title: 'Example article',
      text: '<script>plain text</script>',
      truncated: false,
    });
    const { container } = renderStudio('/playground');
    const prompt = await screen.findByLabelText<HTMLTextAreaElement>('Prompt');
    fireEvent.change(prompt, { target: { value: 'Question' } });
    const approval = screen.getByRole<HTMLInputElement>('checkbox');
    fireEvent.click(approval);
    fireEvent.click(screen.getByText('Read a webpage'));
    fireEvent.change(screen.getByLabelText('Public HTTPS URL'), { target: { value: url } });
    fireEvent.click(screen.getByRole('button', { name: 'Read page' }));
    const add = await screen.findByRole('button', { name: 'Add page text to prompt' });
    expect(previewWebPage).toHaveBeenCalledExactlyOnceWith(url, expect.anything());
    expect(container.querySelector('script')).toBeNull();
    expect(prompt.value).toBe('Question');
    expect(approval.checked).toBe(true);
    fireEvent.click(add);
    expect(prompt.value).toContain('<script>plain text</script>');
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
    renderStudio('/playground');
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
    renderStudio('/playground');
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel run' }));
    expect(await screen.findByText(/Waiting for the in-flight request/)).toBeTruthy();
    expect(cancelPlaygroundRun).toHaveBeenCalledWith(active.run_id);
  });
});
