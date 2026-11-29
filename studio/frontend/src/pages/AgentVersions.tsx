import { useMutation, useQuery } from '@tanstack/react-query';
import { History, RotateCcw } from 'lucide-react';
import { useState } from 'react';
import {
  type AgentEditor,
  compareAgentVersions,
  getAgentVersions,
  restoreAgentVersion,
} from '../api/client';
import { Field, FormMessage } from '../components/forms';
import { ErrorPanel, Loading } from '../components/ui';
import './AgentVersions.css';

const labels = {
  baseline: 'Previous state',
  configuration: 'Configuration saved',
  instructions: 'Instructions saved',
  restore: 'Version restored',
};

function settingValue(value: string | number | boolean | null) {
  return value === null ? 'None' : String(value);
}

export function AgentVersions({
  editor,
  busy,
  onRestored,
}: {
  editor: AgentEditor;
  busy: boolean;
  onRestored: (value: AgentEditor) => void;
}) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState('');
  const [against, setAgainst] = useState('');
  const [confirm, setConfirm] = useState<string>();
  const name = editor.name;
  const history = useQuery({
    queryKey: ['agent-versions', name],
    queryFn: ({ signal }) => getAgentVersions(name, signal),
    enabled: open,
  });
  const versions = history.data?.versions ?? [];
  const target = versions.some((version) => version.id === selected)
    ? selected
    : (versions[0]?.id ?? '');
  const base = versions.some((version) => version.id === against && version.id !== target)
    ? against
    : '';
  const comparison = useQuery({
    queryKey: ['agent-version-comparison', name, target, base],
    queryFn: ({ signal }) => compareAgentVersions(name, target, base || undefined, signal),
    enabled: open && !!target,
  });
  const restore = useMutation({
    mutationKey: ['agent-save', name],
    mutationFn: ({ version, revision }: { version: string; revision: string }) =>
      restoreAgentVersion(name, version, revision),
    onSuccess: (updated) => {
      setConfirm(undefined);
      setSelected('');
      setAgainst('');
      onRestored(updated);
    },
    onError: () => {
      setConfirm(undefined);
      void comparison.refetch();
    },
  });
  const preview = comparison.data;
  const revision = preview?.restore_revision;
  const disabled = busy || restore.isPending || history.isFetching || comparison.isFetching;
  return (
    <details
      className="card version-history"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>
        <History size={19} /> Version history
      </summary>
      {open && (
        <div className="version-history-body">
          {history.isError ? (
            <ErrorPanel message={history.error.message} onRetry={() => void history.refetch()} />
          ) : !history.data ? (
            <Loading>Loading versions…</Loading>
          ) : versions.length === 0 ? (
            <p className="form-description">
              Version history starts when you save a change to configuration or instructions.
            </p>
          ) : (
            <>
              <div className="version-history-filters">
                <Field label="Saved version">
                  <select
                    value={target}
                    disabled={busy}
                    onChange={(event) => {
                      setSelected(event.target.value);
                      setConfirm(undefined);
                      restore.reset();
                    }}
                  >
                    {versions.map((entry) => (
                      <option key={entry.id} value={entry.id}>
                        {labels[entry.change]} · {new Date(entry.saved_at).toLocaleString()}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Compare with">
                  <select
                    value={base}
                    disabled={busy}
                    onChange={(event) => {
                      setAgainst(event.target.value);
                      setConfirm(undefined);
                      restore.reset();
                    }}
                  >
                    <option value="">Current saved files</option>
                    {versions
                      .filter((entry) => entry.id !== target)
                      .map((entry) => (
                        <option key={entry.id} value={entry.id}>
                          {labels[entry.change]} · {new Date(entry.saved_at).toLocaleString()}
                        </option>
                      ))}
                  </select>
                </Field>
              </div>
              <FormMessage error={restore.error?.message} />
              {comparison.isError ? (
                <ErrorPanel
                  message={comparison.error.message}
                  onRetry={() => void comparison.refetch()}
                />
              ) : !preview ? (
                <Loading>Comparing versions…</Loading>
              ) : (
                <>
                  {preview.settings.length > 0 && (
                    <section className="version-table-wrap" aria-label="Configuration changes">
                      <table className="version-table">
                        <thead>
                          <tr>
                            <th scope="col">Setting</th>
                            <th scope="col">Before</th>
                            <th scope="col">Selected version</th>
                          </tr>
                        </thead>
                        <tbody>
                          {preview.settings.map(({ field, before, after }) => (
                            <tr key={field}>
                              <th scope="row">{field.replaceAll('_', ' ')}</th>
                              <td>{settingValue(before)}</td>
                              <td>{settingValue(after)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </section>
                  )}
                  {preview.instructions_diff ? (
                    <section className="version-instruction-changes">
                      <h3>Instruction changes</h3>
                      <pre className="version-diff">
                        {Array.from(preview.instructions_diff.matchAll(/[^\n]+(?:\n|$)|\n/g)).map(
                          (line) => (
                            <span
                              key={line.index}
                              className={
                                line[0].startsWith('+')
                                  ? 'version-line-added'
                                  : line[0].startsWith('-')
                                    ? 'version-line-removed'
                                    : undefined
                              }
                            >
                              {line[0]}
                            </span>
                          ),
                        )}
                      </pre>
                    </section>
                  ) : null}
                  {!preview.settings.length && !preview.instructions_diff && (
                    <p className="form-description">No changes in the available settings.</p>
                  )}
                  {preview.instructions_diff == null && (
                    <p className="form-description">
                      Instruction comparison is available when both versions use the agent’s own
                      instructions file.
                    </p>
                  )}
                  {revision && confirm !== revision && (
                    <button
                      className="button secondary"
                      type="button"
                      disabled={disabled}
                      onClick={() => setConfirm(revision)}
                    >
                      <RotateCcw size={15} /> Restore this version
                    </button>
                  )}
                  {revision && confirm === revision && (
                    <div className="form-message form-warning">
                      Restore the reviewed changes as a new version? Unsaved editor drafts will be
                      discarded.
                      <div className="provider-actions">
                        <button
                          className="button secondary"
                          type="button"
                          disabled={disabled}
                          onClick={() => setConfirm(undefined)}
                        >
                          Cancel
                        </button>
                        <button
                          className="button primary"
                          type="button"
                          disabled={disabled}
                          onClick={() => restore.mutate({ version: target, revision })}
                        >
                          Confirm restore
                        </button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </div>
      )}
    </details>
  );
}
