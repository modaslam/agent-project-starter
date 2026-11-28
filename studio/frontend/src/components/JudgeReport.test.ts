import { describe, expect, it } from 'vitest';
import { parseJudgeReport } from './JudgeReport';

const report = {
  schema_version: 1,
  provider: 'openai',
  model: 'fixture-model',
  assessment: 'model-judge',
  status: 'PASS',
  pass_threshold: 1,
  calls: 1,
  cases: [
    {
      case_id: 'math',
      criteria: ['Answer 4'],
      status: 'PASS',
      results: [{ criterion_index: 0, score: 1, rationale: 'Fixture answer', evidence_ids: [] }],
    },
  ],
};

describe('Judge reports', () => {
  it('projects validated report scores', () => {
    expect(parseJudgeReport(report).cases[0]?.results?.[0]?.score).toBe(1);
  });
  it('rejects inconsistent decisions and malformed reports', () => {
    expect(() => parseJudgeReport({ ...report, status: 'FAIL' })).toThrow();
    expect(() => parseJudgeReport({ ...report, cases: [] })).toThrow();
    expect(() =>
      parseJudgeReport({ ...report, provider: 'demo', assessment: 'scripted-demo' }),
    ).toThrow();
  });
});
