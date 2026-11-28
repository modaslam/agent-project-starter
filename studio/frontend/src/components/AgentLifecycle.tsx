import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useId, useRef, useState } from 'react';
import { changeAgentLifecycle, getAgentLifecycle, type LifecycleChange } from '../api/client';
import { Field, FormMessage } from './forms';
import { Badge, Loading } from './ui';

type Action = LifecycleChange['action'];

const messages: Record<Action, string> = {
  archive:
    'Move the four scaffold files into the local archive. The agent will no longer be available in Playground or the runtime registry. Restore it at any time.',
  restore:
    'Return the archived scaffold to the active agent library without overwriting existing files.',
  duplicate:
    'Create a separate agent using the saved instructions, registered toolset and editable configuration. New paths and scope are generated; associated data is not copied.',
  delete:
    'Permanently remove the four scaffold files from this workspace. The agent will no longer be runnable, and external references to its scaffold may break. This cannot be undone in Studio.',
};

export function AgentLifecycle({
  name,
  archived,
  onClose,
  onCompleted,
}: {
  name: string;
  archived: boolean;
  onClose: () => void;
  onCompleted: (message: string) => void;
}) {
  const client = useQueryClient();
  const ref = useRef<HTMLDialogElement>(null);
  const title = useId();
  const query = useQuery({
    queryKey: ['agent-lifecycle', name],
    queryFn: ({ signal }) => getAgentLifecycle(name, signal),
    staleTime: 0,
    retry: false,
  });
  const [action, setAction] = useState<Action>(archived ? 'restore' : 'archive');
  const [confirmation, setConfirmation] = useState('');
  const [newName, setNewName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
    return () => {
      if (typeof dialog.close === 'function') dialog.close();
    };
  }, []);
  const preview = query.data;
  const validName =
    /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(newName) && newName.length <= 64 && newName !== name;
  const canSubmit =
    preview &&
    !preview.active_run &&
    !busy &&
    !query.isFetching &&
    (action !== 'delete' || confirmation === name) &&
    (action !== 'duplicate' || (preview.can_duplicate && validName));
  async function submit() {
    if (!canSubmit || !preview) return;
    setBusy(true);
    setError(undefined);
    try {
      const result = await changeAgentLifecycle(name, {
        action,
        revision: preview.revision,
        ...(action === 'delete' ? { confirmation } : {}),
        ...(action === 'duplicate' ? { new_name: newName } : {}),
      });
      await client.invalidateQueries({ queryKey: ['workspace'] });
      for (const key of [
        'agent-editor',
        'readiness',
        'knowledge',
        'knowledge-index',
        'playground-plan',
        'agent-lifecycle',
      ]) {
        client.removeQueries({ queryKey: [key, name], type: 'inactive' });
      }
      onCompleted(
        action === 'duplicate'
          ? `Created ${result.name} from ${name}.`
          : `${name} ${action === 'archive' ? 'archived' : action === 'restore' ? 'restored' : 'deleted'}.`,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Lifecycle operation failed.');
      void query.refetch();
      void client.invalidateQueries({ queryKey: ['workspace'] });
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={ref}
      className="lifecycle-dialog"
      aria-labelledby={title}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
    >
      <div className="playground-card">
        <div className="playground-heading">
          <h2 id={title}>Manage {name}</h2>
          <Badge tone={(preview?.archived ?? archived) ? 'amber' : 'green'}>
            {(preview?.archived ?? archived) ? 'Archived' : 'Active'}
          </Badge>
        </div>
        {query.isError ? (
          <FormMessage
            error={query.error instanceof Error ? query.error.message : 'Cannot inspect agent.'}
          />
        ) : !preview ? (
          <Loading>Inspecting agent files…</Loading>
        ) : (
          <form
            className="playground-form"
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
          >
            <Field label="Action">
              <select
                value={action}
                disabled={busy}
                onChange={(event) => {
                  setAction(event.target.value as Action);
                  setConfirmation('');
                  setError(undefined);
                }}
              >
                <option value={archived ? 'restore' : 'archive'}>
                  {archived ? 'Restore agent' : 'Archive agent'}
                </option>
                <option value="duplicate" disabled={!preview.can_duplicate}>
                  Duplicate agent
                </option>
                <option value="delete">Delete agent</option>
              </select>
            </Field>
            <div className={`form-message ${action === 'delete' ? 'form-warning' : ''}`}>
              {messages[action]}
            </div>
            <h3>{action === 'duplicate' ? 'Source scaffold files' : 'Affected scaffold files'}</h3>
            <ul className="lifecycle-files">
              {preview.files.map((file) => (
                <li key={file}>
                  <code>{file}</code>
                </li>
              ))}
            </ul>
            <h3>Preserved (not modified)</h3>
            <ul className="lifecycle-files">
              {preview.preserved.map((file) => (
                <li key={file}>{file}</li>
              ))}
            </ul>
            {preview.active_run && (
              <FormMessage error="This agent has an active Playground run. Wait until it finishes, then refresh the preview." />
            )}
            {action === 'duplicate' && (
              <Field label="New agent name">
                <input
                  value={newName}
                  maxLength={64}
                  required
                  disabled={busy}
                  onChange={(event) => setNewName(event.target.value)}
                  placeholder="my-agent-copy"
                />
              </Field>
            )}
            {action === 'delete' && (
              <Field label="Type the exact agent name to confirm deletion">
                <input
                  value={confirmation}
                  disabled={busy}
                  onChange={(event) => setConfirmation(event.target.value)}
                  autoComplete="off"
                />
              </Field>
            )}
            <FormMessage error={error} />
            <div className="provider-actions">
              <button
                className={`button ${action === 'delete' ? 'danger' : 'primary'}`}
                type="submit"
                disabled={!canSubmit}
              >
                {busy
                  ? 'Working…'
                  : action === 'delete'
                    ? 'Confirm deletion'
                    : action === 'duplicate'
                      ? 'Duplicate agent'
                      : action === 'restore'
                        ? 'Restore agent'
                        : 'Archive agent'}
              </button>
              <button
                type="button"
                className="button secondary"
                disabled={busy || query.isFetching}
                onClick={() => void query.refetch()}
              >
                Refresh preview
              </button>
            </div>
          </form>
        )}
        <button type="button" className="button secondary" disabled={busy} onClick={onClose}>
          Close
        </button>
      </div>
    </dialog>
  );
}
