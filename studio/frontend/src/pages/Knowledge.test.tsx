import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  getPlaygroundPlan,
  getPlaygroundRun,
  getKnowledge,
  getKnowledgeIndex,
  saveKnowledge,
  removeKnowledge,
  searchKnowledge,
  changeKnowledgeIndex,
  previewKnowledgeIndex,
  previewKnowledgePdf,
  saveRetrievalPreferences,
  retrieveKnowledge,
  startPlaygroundRun,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Knowledge', () => {
  it('opens a selected PDF page as a draft with its source page number', async () => {
    vi.mocked(getKnowledge).mockResolvedValue({ revision: 'a'.repeat(64), documents: [] });
    vi.mocked(previewKnowledgePdf).mockResolvedValue({
      page_count: 3,
      pages: [
        { page: 1, text: 'Introduction' },
        { page: 3, text: 'Product warranty' },
      ],
    });
    renderStudio('/knowledge');
    const picker = await screen.findByLabelText('Import text, Markdown or PDF');
    fireEvent.change(picker, { target: { files: [new File(['%PDF-synthetic'], 'guide.pdf')] } });
    fireEvent.change(await screen.findByLabelText('PDF page'), { target: { value: '3' } });
    fireEvent.click(screen.getByRole('button', { name: 'Review page' }));
    expect(screen.getByLabelText<HTMLInputElement>('Source').value).toBe('guide.pdf (page 3)');
    expect(screen.getByLabelText<HTMLTextAreaElement>('Document text').value).toBe(
      'Product warranty',
    );
    expect(saveKnowledge).not.toHaveBeenCalled();
    expect(changeKnowledgeIndex).not.toHaveBeenCalled();
  });
  it('saves retrieval defaults and shows them in the search controls', async () => {
    vi.mocked(getKnowledge).mockResolvedValue({ revision: 'a'.repeat(64), documents: [] });
    const previous = {
      revision: null,
      settings: { default_mode: 'lexical' as const, limit: 8, semantic_weight: 70 },
    };
    const settings = { default_mode: 'hybrid' as const, limit: 3, semantic_weight: 40 };
    const saved = { revision: 'b'.repeat(32), settings };
    const status = {
      status: 'ready' as const,
      revision: 'a'.repeat(64),
      indexed_revision: 'a'.repeat(64),
      indexed_at: null,
      document_count: 0,
      chunk_count: 0,
      dimensions: 256,
      algorithm: 'corpus-context-v1',
    };
    vi.mocked(getKnowledgeIndex).mockResolvedValue({ ...status, retrieval_preferences: previous });
    vi.mocked(saveRetrievalPreferences).mockImplementation(async () => {
      vi.mocked(getKnowledgeIndex).mockResolvedValue({ ...status, retrieval_preferences: saved });
      return saved;
    });
    renderStudio('/knowledge');
    fireEvent.click(await screen.findByText('Retrieval defaults'));
    fireEvent.change(screen.getByLabelText('Default search mode'), { target: { value: 'hybrid' } });
    fireEvent.change(screen.getByLabelText('Default maximum excerpts'), { target: { value: '3' } });
    fireEvent.change(screen.getByLabelText('Default hybrid semantic weight'), {
      target: { value: '40' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save retrieval defaults' }));
    expect(await screen.findByText('Retrieval defaults saved.')).toBeTruthy();
    expect(saveRetrievalPreferences).toHaveBeenCalledWith('diagnostics', {
      revision: null,
      settings,
    });
    expect(screen.getByLabelText<HTMLSelectElement>('Search mode').value).toBe('hybrid');
    expect(screen.getByLabelText<HTMLSelectElement>('Maximum excerpts').value).toBe('3');
    expect(screen.getByLabelText<HTMLInputElement>('Hybrid semantic weight').value).toBe('40');
  });

  it('loads a UTF-8 Markdown file into an editable draft without saving or indexing', async () => {
    vi.mocked(getKnowledge).mockResolvedValue({ revision: 'a'.repeat(64), documents: [] });
    renderStudio('/knowledge');
    const picker = await screen.findByLabelText('Import text, Markdown or PDF');
    const openPicker = vi.spyOn(picker, 'click');
    fireEvent.click(screen.getByRole('button', { name: 'Import file' }));
    expect(openPicker).toHaveBeenCalledOnce();
    const file = new File(['# Product guide\nWarranty exchange'], 'guide.md');
    fireEvent.change(picker, { target: { files: [file] } });
    expect((await screen.findByLabelText<HTMLInputElement>('Title')).value).toBe('guide');
    expect(screen.getByLabelText<HTMLInputElement>('Source').value).toBe('guide.md');
    expect(screen.getByLabelText<HTMLTextAreaElement>('Document text').value).toContain(
      '# Product guide',
    );
    expect(saveKnowledge).not.toHaveBeenCalled();
    expect(changeKnowledgeIndex).not.toHaveBeenCalled();
  });

  it('creates a local document and explicitly transfers a matching excerpt to Playground', async () => {
    const doc = {
      id: 'a'.repeat(32),
      title: 'Product guide',
      source: 'Fixture',
      collection_name: 'Support',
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
    renderStudio('/knowledge');
    fireEvent.click(await screen.findByRole('button', { name: 'Add document' }));
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: doc.title } });
    fireEvent.change(screen.getByLabelText('Source'), { target: { value: doc.source } });
    fireEvent.change(screen.getByLabelText('Collection'), {
      target: { value: doc.collection_name },
    });
    fireEvent.change(screen.getByLabelText('Document text'), { target: { value: doc.text } });
    fireEvent.click(screen.getByRole('button', { name: 'Save document' }));
    expect(await screen.findByText('Document saved locally.')).toBeTruthy();
    expect(saveKnowledge).toHaveBeenCalledWith(
      'diagnostics',
      expect.objectContaining({ title: doc.title, text: doc.text, collection_name: 'Support' }),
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
    renderStudio('/knowledge');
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
      collections: ['Support'],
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
    vi.mocked(previewKnowledgeIndex).mockResolvedValue({
      revision,
      chunking: { size: 600, overlap: 100 },
      preview_token: 'b'.repeat(64),
      chunks: [
        {
          id: 'a'.repeat(32),
          title: 'Product guide',
          source: 'Fixture',
          offset: 0,
          text: 'Warranty exchange',
        },
      ],
    });
    renderStudio('/knowledge');
    const previewButton = await screen.findByRole<HTMLButtonElement>('button', {
      name: 'Preview chunks',
    });
    await waitFor(() => expect(previewButton.disabled).toBe(false));
    fireEvent.change(screen.getByLabelText('Chunk size'), { target: { value: '600' } });
    fireEvent.change(screen.getByLabelText('Chunk overlap'), { target: { value: '100' } });
    fireEvent.click(previewButton);
    expect(await screen.findByText('Product guide · Fixture · Character 1')).toBeTruthy();
    expect(previewKnowledgeIndex).toHaveBeenCalledWith('diagnostics', { size: 600, overlap: 100 });
    expect(changeKnowledgeIndex).not.toHaveBeenCalled();
    const approve = screen.getByRole<HTMLButtonElement>('button', {
      name: 'Approve and build index',
    });
    await waitFor(() => expect(approve.disabled).toBe(false));
    fireEvent.click(approve);
    expect(await screen.findByText('ready')).toBeTruthy();
    expect(changeKnowledgeIndex).toHaveBeenCalledWith('diagnostics', revision, 'rebuild', {
      chunking: { size: 600, overlap: 100 },
      preview_token: 'b'.repeat(64),
    });
    fireEvent.change(screen.getByLabelText('Search mode'), { target: { value: 'hybrid' } });
    fireEvent.change(screen.getByLabelText('Search collection'), { target: { value: 'Support' } });
    fireEvent.change(screen.getByLabelText('Maximum excerpts'), { target: { value: '2' } });
    fireEvent.change(screen.getByLabelText('Hybrid semantic weight'), { target: { value: '0' } });
    fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'warranty' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByText('Relevant excerpt')).toBeTruthy();
    expect(retrieveKnowledge).toHaveBeenCalledWith('diagnostics', 'warranty', 'hybrid', 'Support', {
      limit: 2,
      semantic_weight: 0,
    });
    expect(startPlaygroundRun).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Clear index' }));
    expect(changeKnowledgeIndex).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Confirm clear index' }));
    await waitFor(() =>
      expect(changeKnowledgeIndex).toHaveBeenCalledWith('diagnostics', revision, 'clear'),
    );
  });
});
