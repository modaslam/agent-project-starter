import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  createEvaluationReview,
  judgeEvaluation,
  getEvaluationCases,
  getEvaluationReview,
  getEvaluationReviews,
  getRunRecord,
  planEvaluationJudge,
  startPlaygroundRun,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Evaluations', () => {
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
    renderStudio(`/evaluations?run=${id}`);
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
    renderStudio('/evaluations');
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
    vi.mocked(planEvaluationJudge).mockResolvedValue({
      cost: {
        input_per_million: 1,
        output_per_million: 10,
        request_tokens: 1983,
        message_tokens: 16,
      },
      max_output_tokens: 2048,
    });
    vi.mocked(getEvaluationReview).mockResolvedValue(record);
    renderStudio('/evaluations');
    fireEvent.change(await screen.findByLabelText('Subject'), { target: { value: 'Example' } });
    fireEvent.change(screen.getByLabelText('Response under review'), { target: { value: '4' } });
    fireEvent.change(screen.getByLabelText('Judge provider'), { target: { value: 'openai' } });
    fireEvent.change(screen.getByLabelText('Judge model'), { target: { value: 'fixture-model' } });
    const button = screen.getByRole('button', { name: 'Run automated judge' }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(await screen.findByText('at most $0.0225')).toBeTruthy();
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
      expect.objectContaining({
        answer: '4 revised',
        approve_paid: true,
        provider: 'openai',
        approved_cost: {
          input_per_million: 1,
          output_per_million: 10,
          request_tokens: 1983,
          message_tokens: 16,
        },
      }),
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
    renderStudio('/evaluations');
    fireEvent.change(await screen.findByLabelText('Review status'), { target: { value: 'fail' } });
    expect(screen.queryByText('Passing model')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Failing model/ }));
    expect(await screen.findByText('Wrong answer')).toBeTruthy();
  });
});
