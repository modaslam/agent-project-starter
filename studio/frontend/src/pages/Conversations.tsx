import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useSearchParams } from 'react-router';
import {
  changeConversation,
  createConversation,
  getConversation,
  getConversations,
  getPlaygroundPlan,
  getRunHistory,
  sendConversationMessage,
  type ConversationChange,
  type ConversationThread,
} from '../api/client';
import { useWorkspace } from '../api/queries';
import { Field, FormMessage } from '../components/forms';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { WorkflowDiagram } from '../components/WorkflowDiagram';
import { runNodes } from './Workflows';
import type { RunRecord } from '../api/client';

function TranscriptRun({ record }: { record: RunRecord }) {
  const [expanded, setExpanded] = useState(false);
  const run = record.run;
  return (
    <article className="knowledge-hit conversation-turn">
      <div className="playground-heading">
        <h3>{new Date(record.saved_at).toLocaleString()}</h3>
        <Badge>{run.status}</Badge>
      </div>
      <small>
        {run.provider} · {run.model ?? 'Demo'} · {run.outcome ?? run.status}
      </small>
      <div className="conversation-message conversation-message-user">
        <strong>You</strong>
        <pre className="playground-response">{record.prompt}</pre>
      </div>
      <div className="conversation-message conversation-message-agent">
        <strong>{run.agent}</strong>
        <pre className="playground-response">{run.response ?? 'No response available.'}</pre>
      </div>
      <div className="playground-limits">
        <div>
          <small>Elapsed</small>
          <strong>{(run.elapsed_ms / 1000).toFixed(2)}s</strong>
        </div>
        <div>
          <small>Input tokens</small>
          <strong>{run.input_tokens ?? '—'}</strong>
        </div>
        <div>
          <small>Output tokens</small>
          <strong>{run.output_tokens ?? '—'}</strong>
        </div>
      </div>
      <button
        className="button secondary"
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        {expanded ? 'Hide execution flowchart' : 'View execution flowchart'}
      </button>
      {expanded &&
        (run.events.length ? (
          <WorkflowDiagram
            nodes={runNodes(run)}
            label="Recorded conversation run diagram"
            layout="sequence"
          />
        ) : (
          <p className="form-description">No events were recorded for this run.</p>
        ))}
    </article>
  );
}

function Thread({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['conversation', id],
    queryFn: ({ signal }) => getConversation(id, signal),
  });
  const history = useQuery({
    queryKey: ['run-history'],
    queryFn: ({ signal }) => getRunHistory(signal),
  });
  const [runId, setRunId] = useState('');
  const [title, setTitle] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const thread = query.data;
  const [message, setMessage] = useState('');
  const [approval, setApproval] = useState('');
  const plan = useQuery({
    queryKey: ['conversation-plan', thread?.agent],
    queryFn: ({ signal }) => getPlaygroundPlan(thread?.agent ?? '', signal),
    enabled: !!thread && !thread.archived,
  });
  const paid = plan.data?.provider !== 'demo';
  const approvalKey = `${thread?.revision}:${plan.data?.revision}:${message}`;
  async function send() {
    if (
      !thread ||
      busy ||
      !plan.data?.ready ||
      !message.trim() ||
      (paid && approval !== approvalKey)
    )
      return;
    setBusy(true);
    setError(undefined);
    setApproval('');
    try {
      const result = await sendConversationMessage(id, {
        revision: thread.revision,
        plan_revision: plan.data.revision,
        prompt: message,
        approve_paid: paid && approval === approvalKey,
      });
      client.setQueryData(['conversation', id], result);
      setMessage('');
      await client.invalidateQueries({ queryKey: ['conversations'] });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Message failed. Refresh before retrying.');
      await query.refetch();
      await plan.refetch();
    } finally {
      setBusy(false);
    }
  }
  async function change(action: ConversationChange['action']) {
    if (!thread || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      const result = await changeConversation(id, {
        action,
        revision: thread.revision,
        ...(action === 'append'
          ? { run_id: runId }
          : action === 'rename'
            ? { title }
            : action === 'delete'
              ? { confirmation }
              : {}),
      });
      if (result) client.setQueryData(['conversation', id], result);
      await client.invalidateQueries({ queryKey: ['conversations'] });
      setRunId('');
      setTitle('');
      if (!result) onDeleted();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Conversation operation failed.');
      void query.refetch();
    } finally {
      setBusy(false);
    }
  }
  if (query.isError)
    return <ErrorPanel message="Conversation unavailable" onRetry={() => void query.refetch()} />;
  if (!thread) return <Loading />;
  const available = [...(history.data?.runs ?? []), ...(history.data?.archived_runs ?? [])].filter(
    (run) =>
      run.agent === thread.agent && !thread.runs.some((record) => record.run.run_id === run.run_id),
  );
  return (
    <section className="card playground-card">
      <div className="playground-heading">
        <h2>{thread.title}</h2>
        <Badge>{thread.archived ? 'Archived' : 'Active'}</Badge>
      </div>
      <p className="form-description">
        {thread.agent} · {thread.run_count} turns
      </p>
      {!thread.archived && (
        <>
          <Field label="Rename conversation">
            <input
              value={title}
              maxLength={120}
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>
          <button
            type="button"
            className="button secondary"
            disabled={busy || !title.trim()}
            onClick={() => void change('rename')}
          >
            Save title
          </button>
          <Field label="Saved run">
            <select value={runId} onChange={(event) => setRunId(event.target.value)}>
              <option value="">Select a run…</option>
              {available.map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  {new Date(run.saved_at).toLocaleString()} · {run.status} ·{' '}
                  {run.model ?? run.provider}
                </option>
              ))}
            </select>
          </Field>
          <button
            type="button"
            className="button secondary"
            disabled={busy || !runId}
            onClick={() => void change('append')}
          >
            Add saved run
          </button>
        </>
      )}
      {thread.runs.map((record) => (
        <TranscriptRun key={record.run.run_id} record={record} />
      ))}
      {!thread.runs.length && <p>Start the conversation with a message.</p>}
      {!thread.archived && (
        <form
          className="playground-form"
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
        >
          <h3>Send a message</h3>
          {plan.isError && (
            <ErrorPanel message="Agent plan unavailable" onRetry={() => void plan.refetch()} />
          )}
          {plan.data && (
            <p className="form-description">
              {plan.data.provider} · {plan.data.model ?? 'Scripted demo'} · Max output{' '}
              {plan.data.max_output_tokens} tokens · {plan.data.deadline_seconds}s deadline
            </p>
          )}
          <Field
            label="Message"
            help="Completed earlier turns, including added saved runs, are included as context. Failed turns are not reused."
          >
            <textarea
              rows={4}
              maxLength={16384}
              value={message}
              disabled={busy}
              onChange={(event) => {
                setMessage(event.target.value);
                setApproval('');
              }}
            />
          </Field>
          {plan.data && paid && (
            <label className="playground-approval form-message form-warning">
              <input
                type="checkbox"
                checked={approval === approvalKey}
                disabled={busy || !plan.data.ready}
                onChange={(event) => setApproval(event.target.checked ? approvalKey : '')}
              />
              <span>
                I approve one potentially billable request to {plan.data.provider}, including agent
                instructions and completed conversation turns.
              </span>
            </label>
          )}
          {plan.data?.provider === 'demo' && (
            <p className="form-description">
              Offline demo is scripted and does not perform inference.
            </p>
          )}
          <button
            type="submit"
            className="button primary"
            disabled={
              busy || !plan.data?.ready || !message.trim() || (paid && approval !== approvalKey)
            }
          >
            {busy ? 'Working…' : 'Send message'}
          </button>
        </form>
      )}
      <div className="provider-actions">
        <button
          type="button"
          className="button secondary"
          disabled={busy}
          onClick={() => void change(thread.archived ? 'restore' : 'archive')}
        >
          {thread.archived ? 'Restore conversation' : 'Archive conversation'}
        </button>
        <button
          type="button"
          className="button secondary"
          disabled={busy}
          onClick={() => setDeleting(true)}
        >
          Delete conversation
        </button>
      </div>
      {deleting && (
        <div className="playground-form">
          <p>Delete this notebook and its copies of runs? Original history is unchanged.</p>
          <Field label="Type exact conversation title">
            <input value={confirmation} onChange={(event) => setConfirmation(event.target.value)} />
          </Field>
          <button
            type="button"
            className="button danger"
            disabled={busy || confirmation !== thread.title}
            onClick={() => void change('delete')}
          >
            Confirm deletion
          </button>
          <button type="button" className="button secondary" onClick={() => setDeleting(false)}>
            Cancel
          </button>
        </div>
      )}
      <FormMessage error={error} />
    </section>
  );
}

export function ConversationsPage() {
  const client = useQueryClient();
  const workspace = useWorkspace();
  const list = useQuery({
    queryKey: ['conversations'],
    queryFn: ({ signal }) => getConversations(signal),
  });
  const [params] = useSearchParams();
  const [agent, setAgent] = useState(params.get('agent') ?? '');
  const [runId, setRunId] = useState(params.get('run') ?? '');
  const [title, setTitle] = useState('');
  const [selected, setSelected] = useState('');
  const [archived, setArchived] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  async function create() {
    if (busy || !agent || !title.trim()) return;
    setBusy(true);
    setError(undefined);
    try {
      const thread: ConversationThread = await createConversation({
        agent,
        title,
        ...(runId ? { run_id: runId } : {}),
      });
      client.setQueryData(['conversation', thread.id], thread);
      await client.invalidateQueries({ queryKey: ['conversations'] });
      setSelected(thread.id);
      setArchived(false);
      setTitle('');
      setRunId('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create conversation.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Conversations</h1>
          <p>Chat with agents and resume persistent conversations.</p>
        </div>
        <Badge tone="green">Local only</Badge>
      </div>
      <div className="form-message form-warning">
        Conversations persist locally. Sending a message includes completed previous turns as
        context. Playground remains single-turn. Live providers require approval for every message.
      </div>
      <div className="playground-grid">
        <section className="card playground-card">
          <h2>New conversation</h2>
          <Field label="Conversation agent">
            <select
              value={agent}
              onChange={(event) => {
                setAgent(event.target.value);
                setRunId('');
              }}
            >
              <option value="">Choose agent</option>
              {agent && !workspace.data?.agents.some((item) => item.name === agent) && (
                <option value={agent}>{agent}</option>
              )}
              {workspace.data?.agents.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Conversation title">
            <input
              value={title}
              maxLength={120}
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>
          {runId && <p>Selected history run: {runId}</p>}
          <button
            type="button"
            className="button primary"
            disabled={busy || !agent || !title.trim()}
            onClick={() => void create()}
          >
            Create conversation
          </button>
          <FormMessage error={error} />
          <div className="playground-heading">
            <h2>Conversations</h2>
            <Badge>
              {list.data?.threads.length ?? 0} / {list.data?.capacity ?? 64}
            </Badge>
          </div>
          <label className="history-check">
            <input
              type="checkbox"
              checked={archived}
              onChange={(event) => {
                setArchived(event.target.checked);
                setSelected('');
              }}
            />{' '}
            Show archived
          </label>
          {list.isError ? (
            <ErrorPanel
              message="Could not load conversations"
              onRetry={() => void list.refetch()}
            />
          ) : !list.data ? (
            <Loading />
          ) : (
            list.data.threads
              .filter((thread) => thread.archived === archived)
              .map((thread) => (
                <button
                  type="button"
                  className="knowledge-document"
                  key={thread.id}
                  aria-pressed={selected === thread.id}
                  onClick={() => setSelected(thread.id)}
                >
                  <span>
                    <strong>{thread.title}</strong>
                    <small>
                      {thread.agent} · {thread.run_count} runs
                    </small>
                  </span>
                </button>
              ))
          )}
        </section>
        {selected && <Thread key={selected} id={selected} onDeleted={() => setSelected('')} />}
      </div>
    </>
  );
}
