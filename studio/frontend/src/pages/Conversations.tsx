import { useQuery, useQueryClient } from '@tanstack/react-query';
import { IconButton } from '@openuidev/react-ui/IconButton';
import { TextArea } from '@openuidev/react-ui/TextArea';
import '@openuidev/react-ui/index.css';
import {
  Archive,
  ArrowLeft,
  ArrowUp,
  Bot,
  ChevronDown,
  MessageSquare,
  Plus,
  Search,
  Settings2,
  X,
} from 'lucide-react';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router';
import type { PlaygroundPlan, RunRecord } from '../api/client';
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
import { useDraft } from '../drafts';
import { useVisibleAgents } from '../api/agentVisibility';
import {
  PaidAllowanceControl,
  usePaidAllowance,
  usesPaidProvider,
} from '../components/PaidAllowance';
import { Field, FormMessage } from '../components/forms';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { WorkflowDiagram } from '../features/workflows/WorkflowDiagram';
import { AgentResponse } from '../components/AgentResponse';
import { LiveResponse } from '../components/LiveResponse';
import { useResumedRun } from '../components/liveRun';
import { MaxCost } from '../components/MaxCost';
import { byteLength, maxCost } from '../features/analytics/cost';
import './Conversations.css';
import { runDiagramNodes } from '../features/workflows/runDiagramNodes';

function UserMessage({ prompt }: { prompt: string }) {
  return (
    <div className="chat-user-message">
      <span className="sr-only">You</span>
      <p>{prompt}</p>
    </div>
  );
}

function TranscriptRun({
  record,
  onDraft,
}: {
  record: RunRecord;
  onDraft?: (draft: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const run = record.run;
  return (
    <article className="chat-turn conversation-turn">
      <UserMessage prompt={record.prompt} />
      <div className="chat-agent-message">
        <div className="chat-avatar">
          <Bot size={19} aria-hidden="true" />
        </div>
        <div className="chat-agent-content">
          <div className="chat-message-heading">
            <strong>{run.agent}</strong>
            <time dateTime={record.saved_at}>
              {new Date(record.saved_at).toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
              })}
            </time>
          </div>
          {run.response ? (
            <AgentResponse
              response={run.response}
              format={run.response_format}
              onDraft={run.status === 'COMPLETED' ? onDraft : undefined}
            />
          ) : (
            <p className="chat-no-response">
              {run.outcome === 'INTERRUPTED'
                ? 'Request interrupted. It will not be replayed.'
                : 'No response available.'}
            </p>
          )}
          <div className="chat-turn-footer">
            {run.status !== 'COMPLETED' && <Badge tone="red">{run.status}</Badge>}
            <button
              className="chat-disclosure"
              type="button"
              aria-expanded={expanded}
              onClick={() => setExpanded(!expanded)}
            >
              <ChevronDown size={14} className={expanded ? 'chat-chevron-open' : ''} /> Execution
              details
            </button>
          </div>
          {expanded && (
            <div className="chat-execution-details">
              <p className="form-description">
                {new Date(record.saved_at).toLocaleString()} · {run.provider} ·{' '}
                {run.model ?? 'Demo'} · {run.outcome ?? run.status}
              </p>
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
              {run.events.length ? (
                <WorkflowDiagram
                  nodes={runDiagramNodes(run)}
                  label="Recorded conversation run diagram"
                  layout="sequence"
                />
              ) : (
                <p className="form-description">No events were recorded for this run.</p>
              )}
            </div>
          )}
        </div>
      </div>
    </article>
  );
}

function LiveTurn({
  prompt,
  owner,
  format,
}: {
  prompt: string;
  owner: string;
  format?: PlaygroundPlan['response_format'];
}) {
  return (
    <article className="chat-turn">
      <UserMessage prompt={prompt} />
      <div className="chat-agent-message">
        <div className="chat-avatar">
          <Bot size={19} aria-hidden="true" />
        </div>
        <div className="chat-agent-content">
          <LiveResponse surface="conversation" owner={owner} format={format} />
        </div>
      </div>
    </article>
  );
}

function Thread({
  id,
  onDeleted,
  onBack,
  onBusy,
}: {
  id: string;
  onDeleted: () => void;
  onBack: () => void;
  onBusy: (busy: boolean) => void;
}) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['conversation', id],
    queryFn: ({ signal }) => getConversation(id, signal),
  });
  const [manage, setManage] = useState(false);
  const [importRun, setImportRun] = useState(false);
  const history = useQuery({
    queryKey: ['run-history'],
    queryFn: ({ signal }) => getRunHistory(signal),
    enabled: importRun,
  });
  const [runId, setRunId] = useState('');
  const [title, setTitle] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [sending, setBusy] = useState(false);
  const busyRef = useRef(false);
  const [pending, setPending] = useState<string>();
  const [pendingAfter, setPendingAfter] = useState(0);
  const [error, setError] = useState<string>();
  const thread = query.data;
  const resumed = useResumedRun({
    surface: 'conversation',
    owner: id,
    records: thread?.runs,
    sending,
    refresh: () => {
      void query.refetch({ cancelRefetch: false });
    },
  });
  const busy = sending || !!resumed;
  const [message, setMessage] = useDraft(`conversation:${id}`);
  const [approval, setApproval] = useState('');
  const allowance = usePaidAllowance();
  const timeline = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const composer = useRef<HTMLTextAreaElement>(null);
  const plan = useQuery({
    queryKey: ['conversation-plan', thread?.agent],
    queryFn: ({ signal }) => getPlaygroundPlan(thread?.agent ?? '', signal),
    enabled: !!thread && !thread.archived,
  });
  const paid = usesPaidProvider(plan.data?.provider);
  const remaining = allowance.count(plan.data);
  // The same turns the server sends as context.
  const sentTexts = [
    ...(thread?.runs ?? []).flatMap(({ prompt, run }) =>
      run.status === 'COMPLETED' && run.response ? [prompt, run.response] : [],
    ),
    message,
  ];
  const approvalKey = `${thread?.revision}:${plan.data?.revision}:${message}`;
  const canSend =
    !!thread &&
    !thread.archived &&
    !busy &&
    !!plan.data?.ready &&
    !plan.isFetching &&
    !plan.isError &&
    !!message.trim() &&
    (!paid || approval === approvalKey || remaining > 0);
  useLayoutEffect(() => {
    if ((thread?.run_count || pending) && timeline.current) {
      timeline.current.scrollTop = timeline.current.scrollHeight;
      stickToBottom.current = true;
    }
  }, [thread?.run_count, pending]);
  const loaded = !!thread;
  useEffect(() => {
    const viewport = timeline.current;
    if (!loaded || !viewport || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      if (stickToBottom.current) viewport.scrollTop = viewport.scrollHeight;
    });
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [loaded]);
  useLayoutEffect(() => {
    const input = composer.current;
    if (input) {
      input.style.height = 'auto';
      if (message) input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
    }
  }, [message]);
  function setOperation(active: boolean) {
    busyRef.current = active;
    setBusy(active);
    onBusy(active);
  }
  async function send() {
    if (
      !thread ||
      busyRef.current ||
      resumed ||
      thread.archived ||
      !plan.data?.ready ||
      plan.isFetching ||
      plan.isError ||
      !message.trim() ||
      (paid && approval !== approvalKey && !allowance.spend(plan.data))
    )
      return;
    const prompt = message;
    const originalIds = new Set(thread.runs.map((record) => record.run.run_id));
    setOperation(true);
    setError(undefined);
    setPendingAfter(thread.runs.length);
    setPending(prompt);
    setMessage('');
    setApproval('');
    try {
      const result = await sendConversationMessage(id, {
        revision: thread.revision,
        plan_revision: plan.data.revision,
        prompt,
        approve_paid: paid,
        stream: true,
      });
      client.setQueryData(['conversation', id], result);
      setPending(undefined);
      await client.invalidateQueries({ queryKey: ['conversations'] });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Message failed. Refresh before retrying.');
      const refreshed = await query.refetch();
      const persisted = refreshed.data?.runs.some(
        (record) => !originalIds.has(record.run.run_id) && record.prompt === prompt,
      );
      if (!persisted) setMessage(prompt);
      await plan.refetch();
    } finally {
      setPending(undefined);
      setOperation(false);
      requestAnimationFrame(() => composer.current?.focus({ preventScroll: true }));
    }
  }
  async function change(action: ConversationChange['action']) {
    if (!thread || busyRef.current || resumed) return;
    setOperation(true);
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
      setDeleting(false);
      setConfirmation('');
      setManage(false);
      setImportRun(false);
      if (!result) onDeleted();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Conversation operation failed.');
      void query.refetch();
    } finally {
      setOperation(false);
    }
  }
  if (!thread)
    return (
      <section className="chat-panel">
        <header className="chat-header">
          <button
            type="button"
            className="button secondary chat-back"
            onClick={onBack}
            aria-label="Back to conversations"
          >
            <ArrowLeft size={18} />
          </button>
          <h2>Conversation</h2>
        </header>
        {query.isError ? (
          <ErrorPanel message="Conversation unavailable" onRetry={() => void query.refetch()} />
        ) : (
          <Loading />
        )}
      </section>
    );
  const available = [...(history.data?.runs ?? []), ...(history.data?.archived_runs ?? [])].filter(
    (run) =>
      run.agent === thread.agent && !thread.runs.some((record) => record.run.run_id === run.run_id),
  );
  return (
    <section className="chat-panel" aria-label="Selected conversation">
      <header className="chat-header">
        <button
          type="button"
          className="button secondary chat-back"
          onClick={onBack}
          disabled={sending}
          aria-label="Back to conversations"
        >
          <ArrowLeft size={18} />
        </button>
        <div className="chat-header-title">
          <h2>{thread.title}</h2>
          <p>
            {thread.agent}
            {plan.data
              ? plan.data.provider === 'demo'
                ? ' · Offline demo'
                : ` · ${plan.data.provider} / ${plan.data.model ?? 'Not configured'}`
              : ''}
            {thread.archived ? ' · Archived' : ''}
            {plan.data?.response_format === 'structured' ? ' · Interactive responses' : ''}
            {plan.data?.response_format === 'openui' ? ' · OpenUI responses' : ''}
          </p>
        </div>
        {!thread.archived && (
          <button
            type="button"
            className="button secondary chat-icon-button"
            aria-label="Import saved run"
            title="Import saved run"
            aria-expanded={importRun}
            disabled={busy}
            onClick={() => {
              setImportRun(!importRun);
              setManage(false);
            }}
          >
            <Archive size={17} />
          </button>
        )}
        <button
          type="button"
          className="button secondary chat-icon-button"
          aria-label="Conversation settings"
          title="Conversation settings"
          aria-expanded={manage}
          disabled={busy}
          onClick={() => {
            setManage(!manage);
            setImportRun(false);
            setDeleting(false);
            setTitle(thread.title);
          }}
        >
          <Settings2 size={18} />
        </button>
      </header>
      {manage && (
        <div className="chat-action-panel">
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
                disabled={busy || !title.trim() || title === thread.title}
                onClick={() => void change('rename')}
              >
                Save title
              </button>
            </>
          )}
          <div className="provider-actions">
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => void change(thread.archived ? 'restore' : 'archive')}
            >
              {thread.archived ? 'Restore' : 'Archive conversation'}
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
              <p>Delete this conversation and its copies of runs? Original history is unchanged.</p>
              <Field label="Type exact conversation title">
                <input
                  value={confirmation}
                  onChange={(event) => setConfirmation(event.target.value)}
                />
              </Field>
              <div className="provider-actions">
                <button
                  type="button"
                  className="button danger"
                  disabled={busy || confirmation !== thread.title}
                  onClick={() => void change('delete')}
                >
                  Confirm deletion
                </button>
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => setDeleting(false)}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </div>
      )}
      {importRun && (
        <div className="chat-action-panel">
          <p className="form-description">Import a saved Playground turn into this conversation.</p>
          {history.isError ? (
            <ErrorPanel
              message="Could not load saved runs"
              onRetry={() => void history.refetch()}
            />
          ) : history.isPending ? (
            <Loading />
          ) : (
            <>
              <Field label="Saved run">
                <select value={runId} onChange={(event) => setRunId(event.target.value)}>
                  <option value="">
                    {available.length ? 'Select a run…' : 'No matching saved runs'}
                  </option>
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
        </div>
      )}
      <div
        ref={timeline}
        className="chat-timeline"
        role="log"
        aria-label="Conversation messages"
        aria-live="polite"
        onScroll={(event) => {
          const viewport = event.currentTarget;
          stickToBottom.current =
            viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 48;
        }}
      >
        <div className="chat-timeline-inner">
          {thread.runs.map((record) =>
            record.run.run_id === resumed?.runId ? (
              <LiveTurn
                key={record.run.run_id}
                prompt={record.prompt}
                owner={id}
                format={record.run.response_format}
              />
            ) : (
              <TranscriptRun
                key={record.run.run_id}
                record={record}
                onDraft={
                  thread.archived || busy
                    ? undefined
                    : (draft) => {
                        const next = [message, draft].filter(Boolean).join('\n\n');
                        if (next.length > 16384) {
                          setError(
                            'Follow-up exceeds the message limit. Shorten the existing draft first.',
                          );
                          return;
                        }
                        setMessage(next);
                        setApproval('');
                        composer.current?.focus();
                      }
                }
              />
            ),
          )}
          {!thread.runs.length && !pending && !resumed && (
            <div className="chat-empty">
              <div className="chat-empty-icon">
                <Bot size={24} strokeWidth={1.5} />
              </div>
              <h3>Start a conversation</h3>
              <p>
                Ask {thread.agent} a question. Completed messages are remembered for your
                follow-ups.
              </p>
            </div>
          )}
          {resumed && !thread.runs.some((record) => record.run.run_id === resumed.runId) && (
            <LiveResponse surface="conversation" owner={id} format={plan.data?.response_format} />
          )}
          {pending && thread.runs.length === pendingAfter && (
            <LiveTurn prompt={pending} owner={id} format={plan.data?.response_format} />
          )}
        </div>
      </div>
      <footer className="chat-composer-area">
        <FormMessage error={error} />
        {thread.archived && (
          <div className="chat-archived-notice">
            <span>This conversation is archived.</span>
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => void change('restore')}
            >
              Restore conversation
            </button>
          </div>
        )}
        {!thread.archived && (
          <form
            className="chat-composer"
            onSubmit={(event) => {
              event.preventDefault();
              void send();
            }}
          >
            {plan.isError && (
              <ErrorPanel message="Agent plan unavailable" onRetry={() => void plan.refetch()} />
            )}
            {plan.data && !plan.data.ready && (
              <p className="form-description">
                Configure the agent's provider and model before sending.
              </p>
            )}
            <div className="chat-input-row">
              <TextArea
                ref={composer}
                aria-label="Message"
                placeholder={`Message ${thread.agent}…`}
                rows={1}
                maxLength={16384}
                value={message}
                disabled={busy}
                onChange={(event) => {
                  setMessage(event.target.value);
                  setApproval('');
                }}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void send();
                  }
                }}
              />
              <IconButton
                type="submit"
                className="chat-send-button"
                disabled={!canSend}
                aria-label="Send message"
                title="Send message"
                icon={<ArrowUp size={18} aria-hidden="true" />}
                size="large"
              />
            </div>
            {plan.data && paid && !remaining && (
              <label className="chat-paid-approval">
                <input
                  type="checkbox"
                  checked={approval === approvalKey}
                  disabled={busy || !plan.data.ready || !message.trim()}
                  onChange={(event) => setApproval(event.target.checked ? approvalKey : '')}
                />
                <span>
                  I approve one potentially billable request to {plan.data.provider}, including
                  agent instructions and completed conversation turns.{' '}
                  <MaxCost
                    value={maxCost(
                      plan.data.cost,
                      sentTexts.map(byteLength),
                      plan.data.max_output_tokens,
                    )}
                  />
                </span>
              </label>
            )}
            {plan.data && paid && (
              <PaidAllowanceControl
                plan={plan.data}
                allowance={allowance}
                scope="conversation"
                onGrant={() => setApproval('')}
                disabled={busy || !plan.data.ready || plan.isFetching || plan.isError}
              />
            )}
            <div className="chat-composer-meta">
              <span>
                {plan.data?.provider === 'demo'
                  ? 'Offline scripted demo'
                  : plan.data
                    ? `Max ${plan.data.max_output_tokens.toLocaleString()} output tokens · ${plan.data.deadline_seconds}s deadline`
                    : 'Completed turns are included as context.'}
              </span>
              <span>Enter to send · Shift+Enter for newline</span>
            </div>
          </form>
        )}
      </footer>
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
  const [params, setParams] = useSearchParams();
  const [agent, setAgent] = useState(params.get('agent') ?? '');
  const agents = useVisibleAgents(workspace.data?.agents, [agent]);
  const [runId, setRunId] = useState(params.get('run') ?? '');
  const [title, setTitle] = useState('');
  const selected = params.get('thread') ?? '';
  const [creating, setCreating] = useState(!!params.get('agent') || !!params.get('run'));
  const [search, setSearch] = useState('');
  const [threadBusy, setThreadBusy] = useState(false);
  const archived =
    list.data?.threads.find((thread) => thread.id === selected)?.archived ??
    params.get('view') === 'archived';
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  function select(id: string, archive = archived) {
    setParams(
      { ...(id ? { thread: id } : {}), ...(archive ? { view: 'archived' } : {}) },
      { replace: true },
    );
  }
  async function create() {
    if (busy || threadBusy || !agent || !title.trim()) return;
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
      select(thread.id, false);
      setCreating(false);
      setTitle('');
      setRunId('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create conversation.');
    } finally {
      setBusy(false);
    }
  }
  const visible =
    list.data?.threads.filter(
      (thread) =>
        thread.archived === archived &&
        `${thread.title} ${thread.agent}`.toLowerCase().includes(search.trim().toLowerCase()),
    ) ?? [];
  return (
    <div className={`chat-workspace${selected ? ' chat-has-selection' : ''}`}>
      <aside className="chat-sidebar" aria-label="Conversations">
        <div className="chat-sidebar-heading">
          <div>
            <h1>Conversations</h1>
            <small>Local workspace</small>
          </div>
          <button
            type="button"
            className="button primary chat-new-button"
            aria-label="New conversation"
            title="New conversation"
            disabled={threadBusy || busy}
            onClick={() => {
              setCreating(true);
              select('', false);
            }}
          >
            <Plus size={17} /> New chat
          </button>
        </div>
        {creating && (
          <form
            className="chat-create-form"
            onSubmit={(event) => {
              event.preventDefault();
              void create();
            }}
          >
            <div className="chat-form-heading">
              <strong>New conversation</strong>
              <button
                type="button"
                className="button secondary chat-icon-button"
                aria-label="Close new conversation"
                onClick={() => {
                  setCreating(false);
                  setRunId('');
                  select('', archived);
                }}
              >
                <X size={16} />
              </button>
            </div>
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
                {agents.map((item) => (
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
            {runId && <p className="form-description">Includes selected history run.</p>}
            <button
              type="submit"
              className="button primary"
              disabled={busy || threadBusy || !agent || !title.trim()}
            >
              Create conversation
            </button>
            <FormMessage error={error} />
          </form>
        )}
        <label className="chat-search">
          <Search size={16} />
          <input
            aria-label="Search conversations"
            placeholder="Search conversations"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <div className="chat-list-tabs">
          <button
            type="button"
            aria-pressed={!archived}
            disabled={threadBusy || busy}
            onClick={() => select('', false)}
          >
            Active
          </button>
          <button
            type="button"
            aria-pressed={archived}
            disabled={threadBusy || busy}
            onClick={() => select('', true)}
          >
            Archived
          </button>
        </div>
        <div className="chat-list">
          {list.isError ? (
            <ErrorPanel
              message="Could not load conversations"
              onRetry={() => void list.refetch()}
            />
          ) : !list.data ? (
            <Loading />
          ) : visible.length ? (
            visible.map((thread) => (
              <button
                type="button"
                className="chat-list-item"
                key={thread.id}
                aria-pressed={selected === thread.id}
                disabled={threadBusy || busy}
                onClick={() => {
                  setCreating(false);
                  select(thread.id, thread.archived);
                }}
              >
                <MessageSquare size={17} />
                <span>
                  <strong>{thread.title}</strong>
                  <small>
                    {thread.agent} · {thread.run_count} turns
                  </small>
                </span>
              </button>
            ))
          ) : (
            <p className="chat-list-empty">
              {search
                ? 'No matching conversations.'
                : archived
                  ? 'No archived conversations.'
                  : 'No conversations yet.'}
            </p>
          )}
        </div>
        <div className="chat-sidebar-footer">
          <span>
            {list.data?.threads.length ?? 0} / {list.data?.capacity ?? 64} conversations
          </span>
          <Badge tone="green">Local</Badge>
        </div>
      </aside>
      {selected ? (
        <Thread
          key={selected}
          id={selected}
          onDeleted={() => select('')}
          onBack={() => select('')}
          onBusy={setThreadBusy}
        />
      ) : (
        <section className="chat-panel chat-welcome">
          <div className="chat-empty">
            <div className="chat-empty-icon">
              <MessageSquare size={24} strokeWidth={1.5} />
            </div>
            <h2>No conversation open</h2>
            <p>Choose a conversation from the list, or start a new chat with an agent</p>
            <button
              type="button"
              className="button primary"
              onClick={() => {
                setCreating(true);
                select('', false);
              }}
            >
              <Plus size={17} /> Start a new chat
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
