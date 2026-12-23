import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ClipboardCheck, RefreshCw } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import {
  createEvaluationReview,
  type EvaluationCase,
  type EvaluationCreate,
  type EvaluationJudgePlan,
  type EvaluationReview,
  type EvaluationScore,
  getEvaluationCases,
  getEvaluationReview,
  getEvaluationReviews,
  judgeEvaluation,
  planEvaluationJudge,
} from '../api/client';
import { Field, FormMessage, useUnsavedWarning } from '../components/forms';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { JudgeReportPanel } from '../components/JudgeReport';
import { MaxCost } from '../components/MaxCost';
import { escapedLength, maxCost } from '../features/analytics/cost';
import { useSearchParams } from 'react-router';
import { getRunRecord, type RunRecord } from '../api/client';

function ScoreBadge({ status }: { status: EvaluationReview['status'] }) {
  return (
    <Badge
      tone={
        status === 'pass'
          ? 'green'
          : status === 'fail'
            ? 'red'
            : status === 'incomplete'
              ? 'amber'
              : 'neutral'
      }
    >
      {status === 'not-run' ? 'Not run' : status}
    </Badge>
  );
}

function ReviewForm({
  selectedCase,
  revision,
  onSaved,
  onEditing,
  source,
}: {
  selectedCase: EvaluationCase;
  revision: string;
  onSaved: (review: EvaluationReview) => void;
  onEditing: (editing: boolean) => void;
  source?: RunRecord;
}) {
  const [draft, setDraft] = useState<EvaluationCreate>(() => ({
    suite_revision: revision,
    case_id: selectedCase.id,
    subject: source ? `${source.run.agent} / ${source.run.run_id}` : '',
    reviewer: '',
    answer: source?.run.response?.slice(0, 12000) ?? '',
    scores: selectedCase.criteria.map((_, criterion_index) => ({
      criterion_index,
      status: 'not-run',
      evidence: null,
    })),
  }));
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [success, setSuccess] = useState<string>();
  const [provider, setProvider] = useState<'demo' | 'openai' | 'claude'>('demo');
  const [model, setModel] = useState('');
  // The plan that was on screen when the user approved; a new price needs a new approval.
  const [approval, setApproval] = useState<EvaluationJudgePlan>();
  useUnsavedWarning(dirty);
  function change(next: EvaluationCreate) {
    setApproval(undefined);
    setDraft(next);
    setDirty(true);
    onEditing(true);
    setSuccess(undefined);
  }
  function score(index: number, next: EvaluationScore) {
    change({ ...draft, scores: draft.scores.map((item, i) => (i === index ? next : item)) });
  }
  function reset() {
    setApproval(undefined);
    setDraft({
      suite_revision: revision,
      case_id: selectedCase.id,
      subject: '',
      reviewer: '',
      answer: '',
      scores: selectedCase.criteria.map((_, criterion_index) => ({
        criterion_index,
        status: 'not-run',
        evidence: null,
      })),
    });
    setDirty(false);
    onEditing(false);
    setError(undefined);
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(undefined);
    setSuccess(undefined);
    try {
      const saved = await createEvaluationReview(draft);
      onSaved(saved);
      reset();
      setSuccess('Evaluation review saved locally.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not save evaluation review.');
    } finally {
      setBusy(false);
    }
  }
  const judgeModel = model.trim();
  const judgePlan = useQuery({
    queryKey: ['judge-plan', revision, selectedCase.id, provider, judgeModel],
    queryFn: () =>
      planEvaluationJudge({
        case_id: selectedCase.id,
        provider: provider === 'claude' ? 'claude' : 'openai',
        model: judgeModel,
      }),
    enabled: provider !== 'demo' && !!judgeModel,
    retry: false,
  });
  const approved = !!approval && approval === judgePlan.data;
  async function assess() {
    if (
      busy ||
      revision !== draft.suite_revision ||
      !draft.subject.trim() ||
      !draft.answer.trim() ||
      (provider !== 'demo' && (!model.trim() || !approved))
    )
      return;
    setBusy(true);
    setApproval(undefined);
    setError(undefined);
    setSuccess(undefined);
    onEditing(true);
    try {
      const saved = await judgeEvaluation({
        suite_revision: revision,
        case_id: selectedCase.id,
        subject: draft.subject,
        answer: draft.answer,
        provider,
        model: provider === 'demo' ? null : model.trim(),
        approve_paid: provider !== 'demo' && approved,
        approved_cost: provider !== 'demo' ? (approval?.cost ?? null) : null,
      });
      onSaved(saved);
      setSuccess('Automated assessment saved locally.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Automated assessment failed.');
      if (provider !== 'demo') void judgePlan.refetch();
    } finally {
      setBusy(false);
      onEditing(dirty);
    }
  }
  return (
    <form className="playground-form" onSubmit={submit}>
      <div className="playground-heading">
        <h3>Case prompt</h3>
        {selectedCase.critical && <Badge tone="amber">Critical case</Badge>}
      </div>
      <pre className="playground-response">{selectedCase.prompt}</pre>
      {source && (
        <div className="form-message form-warning">
          Imported saved run {source.run.run_id}. Review the original prompt and redact the answer
          before saving. Criterion scores remain unverified.
          {(source.run.response?.length ?? 0) > 12000 && (
            <p>Response exceeds the review limit; only the first 12,000 characters were copied.</p>
          )}
          <pre className="playground-response">{source.prompt}</pre>
        </div>
      )}
      <Field label="Subject" help="Identify the agent, model, version or run being reviewed.">
        <input
          required
          maxLength={200}
          value={draft.subject}
          disabled={busy}
          onChange={(event) => change({ ...draft, subject: event.target.value })}
          placeholder="e.g. support-agent / model / run reference"
        />
      </Field>
      <Field label="Reviewer">
        <input
          required
          maxLength={120}
          value={draft.reviewer}
          disabled={busy}
          onChange={(event) => change({ ...draft, reviewer: event.target.value })}
        />
      </Field>
      <Field
        label="Response under review"
        help="Paste an existing, redacted answer; Studio will not execute the case."
      >
        <textarea
          rows={6}
          required
          maxLength={12000}
          value={draft.answer}
          disabled={busy}
          onChange={(event) => change({ ...draft, answer: event.target.value })}
        />
      </Field>
      <section className="evaluation-criterion">
        <h3>Automated assessment</h3>
        <p className="form-description">
          Assess the supplied response only. No agent or tool execution. Demo returns unverified
          results; model scores are advisory.
        </p>
        <Field label="Judge provider">
          <select
            value={provider}
            disabled={busy}
            onChange={(event) => {
              setProvider(event.target.value as typeof provider);
              setApproval(undefined);
            }}
          >
            <option value="demo">Offline demo</option>
            <option value="openai">OpenAI</option>
            <option value="claude">Claude</option>
          </select>
        </Field>
        {provider !== 'demo' && (
          <>
            <Field label="Judge model">
              <input
                value={model}
                maxLength={128}
                disabled={busy}
                onChange={(event) => {
                  setModel(event.target.value);
                  setApproval(undefined);
                }}
              />
            </Field>
            <label className="playground-approval form-message form-warning">
              <input
                type="checkbox"
                checked={approved}
                disabled={busy || !judgePlan.data}
                onChange={(event) => setApproval(event.target.checked ? judgePlan.data : undefined)}
              />{' '}
              I approve one potentially billable request to {provider}, including the case and
              supplied answer.{' '}
              {judgePlan.data && (
                <MaxCost
                  value={maxCost(
                    judgePlan.data.cost,
                    [escapedLength(draft.answer)],
                    judgePlan.data.max_output_tokens,
                  )}
                />
              )}
            </label>
            <FormMessage error={judgePlan.error?.message} />
          </>
        )}
        <button
          type="button"
          className="button secondary"
          disabled={
            busy ||
            revision !== draft.suite_revision ||
            !draft.subject.trim() ||
            !draft.answer.trim() ||
            (provider !== 'demo' && (!model.trim() || !approved))
          }
          onClick={() => void assess()}
        >
          {busy ? 'Working…' : 'Run automated judge'}
        </button>
      </section>
      <h3>Manual review criteria</h3>
      {selectedCase.criteria.map((criterion, index) => {
        const current = draft.scores[index];
        if (!current) return null;
        return (
          <section key={criterion} className="evaluation-criterion">
            <p>
              {index + 1}. {criterion}
            </p>
            <Field label={`Criterion ${index + 1} result`}>
              <select
                value={current.status}
                disabled={busy}
                onChange={(event) => {
                  const status = event.target.value as EvaluationScore['status'];
                  score(index, {
                    ...current,
                    status,
                    evidence: status === 'not-run' ? null : (current.evidence ?? ''),
                  });
                }}
              >
                <option value="not-run">Not run / unverified</option>
                <option value="pass">Pass</option>
                <option value="fail">Fail</option>
              </select>
            </Field>
            {current.status !== 'not-run' && (
              <Field
                label={`Criterion ${index + 1} evidence`}
                help="Record the specific observation supporting the score."
              >
                <textarea
                  rows={3}
                  required
                  maxLength={4000}
                  value={current.evidence ?? ''}
                  disabled={busy}
                  onChange={(event) => score(index, { ...current, evidence: event.target.value })}
                />
              </Field>
            )}
          </section>
        );
      })}
      <FormMessage error={error} success={success} />
      <div className="provider-actions">
        <button
          className="button primary"
          type="submit"
          disabled={busy || revision !== draft.suite_revision}
        >
          <ClipboardCheck size={16} /> Save review
        </button>
        <button
          className="button secondary"
          type="button"
          disabled={busy || (!dirty && revision === draft.suite_revision)}
          onClick={reset}
        >
          Discard draft
        </button>
      </div>
      {revision !== draft.suite_revision && (
        <p className="form-message form-warning">
          The case suite changed. Discard the draft and review the updated criteria.
        </p>
      )}
    </form>
  );
}

function ReviewDetails({ id }: { id: string }) {
  const query = useQuery({
    queryKey: ['evaluation-review', id],
    queryFn: ({ signal }) => getEvaluationReview(id, signal),
  });
  if (query.isError)
    return <ErrorPanel message="Could not load review" onRetry={() => void query.refetch()} />;
  if (!query.data) return <Loading>Loading review…</Loading>;
  const review = query.data;
  return (
    <section className="evaluation-details">
      <div className="playground-heading">
        <h3>{review.case.id}</h3>
        <ScoreBadge status={review.status} />
      </div>
      <p className="form-description">
        {review.subject} · Reviewed by {review.reviewer}
      </p>
      {review.judge && (
        <p className="form-description">
          Automated · {review.judge.provider} / {review.judge.model ?? 'Demo'} · Pass threshold{' '}
          {review.judge.pass_threshold}
        </p>
      )}
      <h3>Original case prompt</h3>
      <pre className="playground-response">{review.case.prompt}</pre>
      <h3>Reviewed response</h3>
      <pre className="playground-response">{review.answer}</pre>
      {review.scores.map((item) => (
        <div className="evaluation-criterion" key={item.criterion_index}>
          <div className="playground-heading">
            <strong>{review.case.criteria[item.criterion_index]}</strong>
            <ScoreBadge status={item.status} />
          </div>
          {review.judge && (
            <small>
              Score: {review.judge.results[item.criterion_index]?.score ?? 'Unverified'}
            </small>
          )}
          <p className="evaluation-evidence">
            {review.judge?.results[item.criterion_index]?.rationale ??
              item.evidence ??
              'No evidence recorded.'}
          </p>
        </div>
      ))}
    </section>
  );
}

export function EvaluationsPage() {
  const client = useQueryClient();
  const [params] = useSearchParams();
  const runId = params.get('run') ?? '';
  const source = useQuery({
    queryKey: ['run-record', runId],
    queryFn: ({ signal }) => getRunRecord(runId, signal),
    enabled: !!runId,
  });
  const cases = useQuery({
    queryKey: ['evaluation-cases'],
    queryFn: ({ signal }) => getEvaluationCases(signal),
    staleTime: 0,
  });
  const history = useQuery({
    queryKey: ['evaluation-reviews'],
    queryFn: ({ signal }) => getEvaluationReviews(signal),
  });
  const [selectedCase, setSelectedCase] = useState('');
  const [selectedReview, setSelectedReview] = useState('');
  const [editing, setEditing] = useState(false);
  const [filter, setFilter] = useState('all');
  const current =
    cases.data?.cases.find((item) => item.id === selectedCase) ?? cases.data?.cases[0];
  const records = history.data?.reviews ?? [];
  const filtered = filter === 'all' ? records : records.filter((item) => item.status === filter);
  function saved(review: EvaluationReview) {
    client.setQueryData(['evaluation-review', review.id], review);
    setSelectedReview(review.id);
    setFilter('all');
    void client.invalidateQueries({ queryKey: ['evaluation-reviews'] });
  }
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Evaluations</h1>
          <p>
            Review supplied responses against the local case suite and inspect decision evidence.
          </p>
        </div>
        <Badge tone="green">Manual and automated review</Badge>
      </div>
      <div className="form-message form-warning">
        Manual and automated assessments are evidence, not release approvals. Use redacted answers.
        Saved reviews are local plaintext and do not run agents.
      </div>
      <JudgeReportPanel />
      {history.data && (
        <div className="workflow-stats">
          <div className="card">
            <small>Saved reviews</small>
            <strong>{records.length}</strong>
          </div>
          <div className="card">
            <small>Passing reviews</small>
            <strong>{records.filter((item) => item.status === 'pass').length}</strong>
          </div>
          <div className="card">
            <small>Failing reviews</small>
            <strong>{records.filter((item) => item.status === 'fail').length}</strong>
          </div>
        </div>
      )}
      <div className="playground-grid">
        <section className="card playground-card">
          <div className="playground-heading">
            <h2>Review a case</h2>
            <button
              className="button secondary"
              type="button"
              disabled={editing || cases.isFetching}
              onClick={() => void cases.refetch()}
            >
              <RefreshCw size={15} /> Refresh cases
            </button>
          </div>
          {cases.isError ? (
            <ErrorPanel
              message="Could not load evaluation cases"
              onRetry={() => void cases.refetch()}
            />
          ) : !cases.data ? (
            <Loading>Loading cases…</Loading>
          ) : runId && source.isError ? (
            <ErrorPanel message="Saved run unavailable" onRetry={() => void source.refetch()} />
          ) : runId && !source.data ? (
            <Loading>Loading saved response…</Loading>
          ) : !current ? (
            <p>No cases configured.</p>
          ) : (
            <>
              <Field label="Evaluation case">
                <select
                  value={current.id}
                  disabled={editing}
                  onChange={(event) => setSelectedCase(event.target.value)}
                >
                  {cases.data.cases.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.id}
                    </option>
                  ))}
                </select>
              </Field>
              <ReviewForm
                key={current.id}
                selectedCase={current}
                revision={cases.data.revision}
                onSaved={saved}
                onEditing={setEditing}
                source={source.data}
              />
            </>
          )}
        </section>
        <section className="card playground-card">
          <div className="playground-heading">
            <h2>Saved reviews</h2>
            <button
              className="button secondary"
              type="button"
              disabled={history.isFetching}
              onClick={() => void history.refetch()}
            >
              <RefreshCw size={15} /> Refresh
            </button>
          </div>
          {history.isError ? (
            <ErrorPanel
              message="Could not load saved reviews"
              onRetry={() => void history.refetch()}
            />
          ) : !history.data ? (
            <Loading>Loading reviews…</Loading>
          ) : (
            <>
              <Field label="Review status">
                <select
                  value={filter}
                  onChange={(event) => {
                    setFilter(event.target.value);
                    setSelectedReview('');
                  }}
                >
                  <option value="all">All reviews</option>
                  <option value="pass">Pass</option>
                  <option value="fail">Fail</option>
                  <option value="incomplete">Incomplete</option>
                  <option value="not-run">Not run</option>
                </select>
              </Field>
              {!filtered.length ? (
                <p className="form-description">No matching reviews yet.</p>
              ) : (
                <div className="knowledge-documents">
                  {filtered.map((item) => (
                    <button
                      className="knowledge-document evaluation-review-row"
                      type="button"
                      key={item.id}
                      aria-pressed={item.id === selectedReview}
                      onClick={() => setSelectedReview(item.id)}
                    >
                      <span>
                        <strong>{item.subject}</strong>
                        <small>
                          {item.case_id} · {item.passed} pass / {item.failed} fail / {item.not_run}{' '}
                          unverified
                        </small>
                        <small>
                          {item.automated ? 'Automated' : 'Manual'} ·{' '}
                          {new Date(item.created_at).toLocaleString()}
                        </small>
                      </span>
                      <ScoreBadge status={item.status} />
                    </button>
                  ))}
                </div>
              )}
              {selectedReview && <ReviewDetails key={selectedReview} id={selectedReview} />}
            </>
          )}
        </section>
      </div>
    </>
  );
}
