import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Upload } from 'lucide-react';
import { useId, useState } from 'react';
import {
  type BundlePreview,
  type BundleResolution,
  type BundleSelection,
  type WorkspaceBundle,
  exportWorkspaceBundle,
  getCollaborations,
  getOrganizations,
  discardWorkspaceBundle,
  getPendingWorkspaceBundle,
  getSkills,
  importWorkspaceBundle,
  previewWorkspaceBundle,
  resumeWorkspaceBundle,
} from '../api/client';
import { useWorkspace } from '../api/queries';
import { Field, FormMessage } from '../components/forms';
import { Badge } from '../components/ui';
import './WorkspaceBundles.css';

const empty: BundleSelection = {
  agents: [],
  knowledge: [],
  roles: [],
  teams: [],
  workflows: [],
  skills: [],
};
const kindLabels = {
  agent: 'Agent',
  knowledge: 'Knowledge',
  role: 'Role',
  team: 'Team',
  workflow: 'Workflow',
  skill: 'Skill',
};
const statusLabels = {
  add: 'Add',
  reuse: 'Reuse',
  skip: 'Already present',
  conflict: 'Needs attention',
};
const maxBytes = 2 * 1024 * 1024;

function errorMessage(cause: unknown, fallback: string) {
  return cause instanceof Error ? cause.message : fallback;
}

function ExportBundle() {
  const workspace = useWorkspace();
  const organizations = useQuery({
    queryKey: ['organizations'],
    queryFn: ({ signal }) => getOrganizations(signal),
  });
  const workflows = useQuery({
    queryKey: ['collaborations'],
    queryFn: ({ signal }) => getCollaborations(signal),
  });
  const library = useQuery({
    queryKey: ['skills'],
    queryFn: ({ signal }) => getSkills(signal),
  });
  const [selection, setSelection] = useState(empty);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string>();
  const [error, setError] = useState<string>();
  const agents = workspace.data?.agents ?? [];
  const groups = [
    {
      key: 'agents',
      title: 'Project agents',
      choices: agents
        .filter((agent) => agent.source === 'project')
        .map((agent) => ({ id: agent.name, label: agent.name })),
    },
    {
      key: 'knowledge',
      title: 'Knowledge documents by agent',
      choices: agents.map((agent) => ({ id: agent.name, label: agent.name })),
    },
    {
      key: 'skills',
      title: 'Local skills',
      choices: (library.data ?? [])
        .filter((skill) => skill.source === 'studio')
        .map((skill) => ({ id: skill.name, label: skill.name })),
    },
    {
      key: 'teams',
      title: 'Teams',
      choices: (organizations.data?.teams ?? []).map((team) => ({
        id: team.id,
        label: team.title,
      })),
    },
    {
      key: 'roles',
      title: 'Standalone roles',
      choices: (organizations.data?.roles ?? []).map((role) => ({ id: role.id, label: role.role })),
    },
    {
      key: 'workflows',
      title: 'Collaboration workflows',
      choices: (workflows.data?.sessions ?? []).map((session) => ({
        id: session.id,
        label: session.title,
      })),
    },
  ] as const;
  const count = Object.values(selection).reduce((total, entries) => total + entries.length, 0);
  async function download() {
    setError(undefined);
    setNotice(undefined);
    setBusy(true);
    try {
      const bundle = await exportWorkspaceBundle(selection);
      const file = new Blob([JSON.stringify(bundle)], { type: 'application/json' });
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'studio-workspace-bundle.json';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice('Workspace bundle downloaded.');
    } catch (cause) {
      setError(errorMessage(cause, 'Could not export the selected assets.'));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card bundle-panel">
      <h2>Export bundle</h2>
      <p className="form-description">
        Select assets for a local JSON file. Selecting a team includes its roles. Select the agents
        those roles or workflows need if the destination lacks them.
      </p>
      {(workspace.isError || organizations.isError || workflows.isError || library.isError) && (
        <FormMessage error="Some export choices are unavailable. Reload this page to try again." />
      )}
      <div className="bundle-export-grid">
        {groups.map(({ key, title, choices }) => (
          <fieldset className="bundle-picker" key={key} disabled={busy}>
            <legend>{title}</legend>
            {choices.length === 0 && <p className="form-description">No items available.</p>}
            {choices.map(({ id, label }) => (
              <label key={id}>
                <input
                  type="checkbox"
                  checked={selection[key]?.includes(id) ?? false}
                  onChange={(event) => {
                    const checked = event.target.checked;
                    setSelection((prior) => ({
                      ...prior,
                      [key]: checked
                        ? [...(prior[key] ?? []), id]
                        : (prior[key] ?? []).filter((entry) => entry !== id),
                    }));
                  }}
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>
        ))}
      </div>
      <div className="provider-actions">
        <button
          className="button primary"
          type="button"
          disabled={!count || busy}
          onClick={() => void download()}
        >
          <Download size={16} /> Export JSON
        </button>
        {count > 0 && <small>{count} selected</small>}
      </div>
      <FormMessage error={error} success={notice} />
    </section>
  );
}

function ImportBundle() {
  const client = useQueryClient();
  const workspace = useWorkspace();
  const fileId = useId();
  const existingAgents = useId();
  const [bundle, setBundle] = useState<WorkspaceBundle>();
  const [fileName, setFileName] = useState('');
  const [showContents, setShowContents] = useState(false);
  const [resolution, setResolution] = useState<Record<string, BundleResolution>>({});
  const [review, setReview] = useState<BundlePreview>();
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const pending = useQuery({
    queryKey: ['pending-workspace-bundle'],
    queryFn: ({ signal }) => getPendingWorkspaceBundle(signal),
  });
  const choices = Object.values(resolution);

  async function read(file: File | undefined) {
    setReview(undefined);
    setBundle(undefined);
    setFileName(file?.name ?? '');
    setShowContents(false);
    setResolution({});
    setDirty(false);
    setError(undefined);
    setNotice(undefined);
    if (!file) return;
    setBusy(true);
    try {
      if (file.size > maxBytes) throw new Error('Choose a JSON bundle up to 2 MiB.');
      let value: WorkspaceBundle;
      try {
        const decoded = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
        value = JSON.parse(decoded);
      } catch {
        throw new Error('Choose a valid UTF-8 JSON bundle.');
      }
      setReview(await previewWorkspaceBundle({ bundle: value, resolutions: [] }));
      setBundle(value);
    } catch (cause) {
      setError(errorMessage(cause, 'Could not open the workspace bundle.'));
    } finally {
      setBusy(false);
    }
  }

  async function preview() {
    if (!bundle) return;
    setBusy(true);
    setError(undefined);
    setNotice(undefined);
    try {
      if (choices.some((choice) => !choice.target.trim())) {
        throw new Error('Enter a destination for each changed item.');
      }
      setReview(await previewWorkspaceBundle({ bundle, resolutions: choices }));
      setDirty(false);
    } catch (cause) {
      setError(errorMessage(cause, 'Could not refresh the import preview.'));
    } finally {
      setBusy(false);
    }
  }

  function refreshAssets() {
    for (const key of [
      'workspace',
      'organizations',
      'collaborations',
      'knowledge',
      'knowledge-index',
      'skills',
      'skill',
    ]) {
      void client.invalidateQueries({ queryKey: [key] });
    }
  }

  async function discard() {
    if (!pending.data) return;
    setBusy(true);
    setError(undefined);
    setNotice(undefined);
    try {
      await discardWorkspaceBundle(pending.data.revision);
      setNotice('Pending import discarded. Entries it had already added were kept.');
      refreshAssets();
    } catch (cause) {
      setError(errorMessage(cause, 'Could not discard the pending import.'));
    } finally {
      await pending.refetch();
      setBusy(false);
    }
  }

  async function apply(resume = false) {
    setBusy(true);
    setError(undefined);
    setNotice(undefined);
    try {
      const result =
        resume && pending.data
          ? await resumeWorkspaceBundle(pending.data.revision)
          : bundle && review?.ready && !dirty
            ? await importWorkspaceBundle({
                bundle,
                resolutions: choices,
                revision: review.revision,
              })
            : null;
      if (result) {
        setReview(undefined);
        setBundle(undefined);
        setFileName('');
        setResolution({});
        setNotice(
          `Imported ${result.entries} workspace ${result.entries === 1 ? 'entry' : 'entries'}.`,
        );
        refreshAssets();
      }
    } catch (cause) {
      setDirty(true);
      setError(errorMessage(cause, 'Could not finish the workspace import.'));
    } finally {
      await pending.refetch();
      setBusy(false);
    }
  }

  return (
    <section className="card bundle-panel">
      <h2>Import bundle</h2>
      <p className="form-description">
        Choose a workspace JSON bundle, review its contents, and resolve any conflicts.
      </p>
      {pending.isError && <FormMessage error="Could not check for an interrupted import." />}
      {pending.data && (
        <div className="form-message form-warning bundle-pending">
          <p>
            An interrupted import is ready to resume. Discarding it keeps any entries already added.
          </p>
          <button
            className="button secondary"
            type="button"
            disabled={busy}
            onClick={() => void apply(true)}
          >
            Resume import
          </button>
          <button
            className="button secondary"
            type="button"
            disabled={busy}
            onClick={() => void discard()}
          >
            Discard import
          </button>
        </div>
      )}
      <label className="form-field" htmlFor={fileId}>
        <span className="field-label">Workspace JSON file</span>
        <input
          id={fileId}
          className="file-picker"
          type="file"
          accept=".json,application/json"
          disabled={busy || !!pending.data || pending.isError}
          onChange={(event) => {
            const file = event.currentTarget.files?.[0];
            event.currentTarget.value = '';
            void read(file);
          }}
        />
      </label>
      {fileName && <small>{fileName}</small>}
      {review && bundle && (
        <>
          <details
            className="bundle-source"
            onToggle={(event) => setShowContents(event.currentTarget.open)}
          >
            <summary>Review bundle contents</summary>
            {showContents && <pre>{JSON.stringify(bundle, null, 2)}</pre>}
          </details>
          <datalist id={existingAgents}>
            {workspace.data?.agents.map((agent) => (
              <option key={agent.name} value={agent.name} />
            ))}
          </datalist>
          <div className="bundle-rows">
            {review.rows.map((row) => {
              const state = resolution[row.key] ?? {
                key: row.key,
                target: row.target,
                reuse: row.reuse ?? false,
              };
              function update(next: BundleResolution) {
                setDirty(true);
                setResolution((prior) => ({ ...prior, [row.key]: next }));
              }
              return (
                <div className="bundle-row" key={row.key}>
                  <div className="playground-heading">
                    <strong>
                      {kindLabels[row.kind]} · {row.source}
                    </strong>
                    <Badge
                      tone={
                        row.status === 'conflict'
                          ? 'amber'
                          : row.status === 'add'
                            ? 'green'
                            : 'blue'
                      }
                    >
                      {statusLabels[row.status]}
                    </Badge>
                  </div>
                  <p className="form-description">{row.detail}</p>
                  {row.editable && (
                    <div className="bundle-choice">
                      <Field label={`Destination for ${row.source}`}>
                        <input
                          value={state.target}
                          list={state.reuse ? existingAgents : undefined}
                          maxLength={
                            row.kind === 'agent' || row.kind === 'skill'
                              ? 64
                              : row.kind === 'role'
                                ? 80
                                : 120
                          }
                          disabled={busy}
                          onChange={(event) => update({ ...state, target: event.target.value })}
                        />
                      </Field>
                      {row.reuse != null && (
                        <label className="bundle-reuse">
                          <input
                            type="checkbox"
                            checked={state.reuse}
                            disabled={busy}
                            onChange={(event) => update({ ...state, reuse: event.target.checked })}
                          />
                          Use existing agent
                        </label>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          {dirty && (
            <p className="form-description">Preview the updated choices before importing.</p>
          )}
          {!dirty && !review.ready && review.rows.every((row) => row.status !== 'conflict') && (
            <p className="form-description">This bundle has no new entries to import.</p>
          )}
          <div className="provider-actions">
            <button
              className="button secondary"
              type="button"
              disabled={busy}
              onClick={() => void preview()}
            >
              Preview changes
            </button>
            <button
              className="button primary"
              type="button"
              disabled={busy || dirty || !review.ready || !!pending.data || pending.isError}
              onClick={() => void apply()}
            >
              <Upload size={16} /> Import reviewed bundle
            </button>
          </div>
        </>
      )}
      <FormMessage error={error} success={notice} />
    </section>
  );
}

export function WorkspaceBundlesPage() {
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Import &amp; export</h1>
          <p>Move agents, knowledge, skills, teams, and workflows between Studio workspaces.</p>
        </div>
      </div>
      <ImportBundle />
      <ExportBundle />
    </>
  );
}
