import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Link } from 'react-router';
import {
  type CollaborationCreate,
  type OrganizationIndex,
  type OrganizationRole,
  type OrganizationTeam,
  type WorkflowEdge,
  deleteOrganizationEntry,
  saveOrganizationRole,
  saveOrganizationTeam,
} from '../api/client';
import { organizationsKey, useOrganizations, useWorkspace } from '../api/queries';
import { useVisibleAgents } from '../api/agentVisibility';
import { WorkflowEditor } from '../features/workflows/WorkflowEditor';
import { resizeLayout, type WorkflowLayout } from '../features/workflows/graphLayout';
import '../features/workflows/workflow-forms.css';
import { Field, FormMessage } from '../components/forms';
import { Badge, ErrorPanel, Loading } from '../components/ui';

type Editor = { revision: string | null } & (
  | { kind: 'role'; entry?: OrganizationRole }
  | { kind: 'team'; entry?: OrganizationTeam }
  | { kind: 'delete'; target: 'role' | 'team'; id: string; name: string }
);

type EditorActions = {
  busy: boolean;
  feedback: ReactNode;
  close: () => void;
  submit: (action: () => Promise<OrganizationIndex>) => void;
};

function focusHeading(heading: HTMLHeadingElement | null) {
  heading?.focus();
}

function EditorButtons({
  close,
  busy,
  submitLabel,
  disabled = false,
  danger = false,
}: Pick<EditorActions, 'close' | 'busy'> & {
  submitLabel: string;
  disabled?: boolean;
  danger?: boolean;
}) {
  return (
    <div className="workflow-actions">
      <button type="button" className="button secondary" disabled={busy} onClick={close}>
        Cancel
      </button>
      <button
        type="submit"
        className={`button ${danger ? 'danger' : 'primary'}`}
        disabled={busy || disabled}
      >
        {submitLabel}
      </button>
    </div>
  );
}

function RoleEditor({
  editor,
  agents,
  actions,
}: {
  editor: Extract<Editor, { kind: 'role' }>;
  agents: string[];
  actions: EditorActions;
}) {
  const { entry, revision } = editor;
  const [agent, setAgent] = useState(entry?.agent ?? '');
  const [role, setRole] = useState(entry?.role ?? '');
  const [responsibility, setResponsibility] = useState(entry?.responsibility ?? '');
  return (
    <form
      className="card workflow-card"
      onSubmit={(event) => {
        event.preventDefault();
        if (!agents.includes(agent)) return;
        actions.submit(() =>
          saveOrganizationRole({ revision, id: entry?.id, role: { agent, role, responsibility } }),
        );
      }}
    >
      <h2 ref={focusHeading} tabIndex={-1}>
        {entry ? 'Edit role' : 'New role'}
      </h2>
      {entry && (
        <p className="form-description">
          Changes apply to future drafts from teams that use this role.
        </p>
      )}
      <Field label="Role name">
        <input
          required
          maxLength={80}
          value={role}
          disabled={actions.busy}
          onChange={(event) => setRole(event.target.value)}
        />
      </Field>
      <Field label="Agent">
        <select
          required
          value={agent}
          disabled={actions.busy}
          onChange={(event) => setAgent(event.target.value)}
        >
          <option value="">Select an agent</option>
          {agent && !agents.includes(agent) && (
            <option value={agent} disabled>
              {agent} (unavailable)
            </option>
          )}
          {agents.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Responsibility">
        <textarea
          required
          maxLength={2000}
          rows={3}
          value={responsibility}
          disabled={actions.busy}
          onChange={(event) => setResponsibility(event.target.value)}
        />
      </Field>
      {actions.feedback}
      <EditorButtons {...actions} submitLabel="Save role" disabled={!agents.includes(agent)} />
    </form>
  );
}

function TeamEditor({
  editor,
  roles,
  actions,
}: {
  editor: Extract<Editor, { kind: 'team' }>;
  roles: OrganizationRole[];
  actions: EditorActions;
}) {
  const { entry, revision } = editor;
  const [title, setTitle] = useState(entry?.title ?? '');
  const [objective, setObjective] = useState(entry?.objective ?? '');
  const [roleIds, setRoleIds] = useState(entry?.role_ids ?? ['', '']);
  const [handoffs, setHandoffs] = useState<WorkflowEdge[]>(entry?.handoffs ?? []);
  const [layout, setLayout] = useState<WorkflowLayout>(entry?.layout ?? null);
  const graphRoles = roleIds.map(
    (id) => roles.find((role) => role.id === id) ?? { role: '', agent: '' },
  );
  return (
    <form
      className="card workflow-card"
      onSubmit={(event) => {
        event.preventDefault();
        actions.submit(() =>
          saveOrganizationTeam({
            revision,
            id: entry?.id,
            team: {
              title,
              objective,
              role_ids: roleIds,
              handoffs,
              layout: resizeLayout(layout, roleIds.length),
            },
          }),
        );
      }}
    >
      <h2 ref={focusHeading} tabIndex={-1}>
        {entry ? 'Edit team' : 'New team'}
      </h2>
      <Field label="Team title">
        <input
          required
          maxLength={120}
          value={title}
          disabled={actions.busy}
          onChange={(event) => setTitle(event.target.value)}
        />
      </Field>
      <Field label="Shared objective">
        <textarea
          required
          maxLength={4000}
          rows={3}
          value={objective}
          disabled={actions.busy}
          onChange={(event) => setObjective(event.target.value)}
        />
      </Field>
      <div className="workflow-assignments">
        {roleIds.map((id, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: the graph uses stable numbered slots
          <Field key={index} label={`Team role ${index + 1}`}>
            <select
              required
              value={id}
              disabled={actions.busy}
              onChange={(event) => {
                const next = event.target.value;
                setRoleIds(roleIds.map((value, position) => (position === index ? next : value)));
              }}
            >
              <option value="">Select a role</option>
              {roles.map((role) => (
                <option
                  key={role.id}
                  value={role.id}
                  disabled={role.id !== id && roleIds.includes(role.id)}
                >
                  {role.role} · {role.agent}
                </option>
              ))}
            </select>
          </Field>
        ))}
      </div>
      <div className="workflow-actions">
        <button
          type="button"
          className="button secondary"
          disabled={actions.busy || roleIds.length >= Math.min(4, roles.length)}
          onClick={() => setRoleIds([...roleIds, ''])}
        >
          <Plus size={16} /> Add role slot
        </button>
        {roleIds.length > 2 && (
          <button
            type="button"
            className="button secondary"
            disabled={actions.busy}
            onClick={() => {
              const last = roleIds.length - 1;
              setRoleIds(roleIds.slice(0, last));
              setLayout(resizeLayout(layout, last));
              setHandoffs(
                handoffs.filter(({ source, target }) => source !== last && target !== last),
              );
            }}
          >
            Remove last role slot
          </button>
        )}
      </div>
      <WorkflowEditor
        roles={graphRoles}
        edges={handoffs}
        layout={layout}
        onChange={setHandoffs}
        onLayoutChange={setLayout}
        disabled={actions.busy}
      />
      {actions.feedback}
      <EditorButtons {...actions} submitLabel="Save team" />
    </form>
  );
}

function DeleteEntry({
  editor,
  actions,
}: {
  editor: Extract<Editor, { kind: 'delete' }>;
  actions: EditorActions;
}) {
  const [confirmation, setConfirmation] = useState('');
  return (
    <form
      className="card workflow-card"
      onSubmit={(event) => {
        event.preventDefault();
        if (editor.revision && confirmation === editor.name) {
          const revision = editor.revision;
          actions.submit(() =>
            deleteOrganizationEntry({ revision, kind: editor.target, id: editor.id, confirmation }),
          );
        }
      }}
    >
      <h2 ref={focusHeading} tabIndex={-1}>
        Delete {editor.target}
      </h2>
      <Field label="Confirm deletion" help={`Enter ${editor.name} exactly.`}>
        <input
          required
          maxLength={120}
          value={confirmation}
          disabled={actions.busy}
          onChange={(event) => setConfirmation(event.target.value)}
        />
      </Field>
      {actions.feedback}
      <EditorButtons
        {...actions}
        submitLabel={`Delete ${editor.target}`}
        disabled={confirmation !== editor.name}
        danger
      />
    </form>
  );
}

export function OrganizationsPage() {
  const client = useQueryClient();
  const workspace = useWorkspace();
  const query = useOrganizations();
  const [editor, setEditor] = useState<Editor>();
  const [notice, setNotice] = useState<string>();
  const mutation = useMutation({
    mutationFn: async (save: () => Promise<OrganizationIndex>) => {
      await client.cancelQueries({ queryKey: organizationsKey });
      return save();
    },
    onSuccess: (catalog) => {
      client.setQueryData(organizationsKey, catalog);
      setNotice(editor?.kind === 'delete' ? 'Entry deleted.' : 'Changes saved.');
      setEditor(undefined);
    },
    onError: () => void client.invalidateQueries({ queryKey: organizationsKey }),
  });

  const catalog = query.data;
  const agents =
    workspace.data?.agents
      .filter((agent) => agent.config_status !== 'invalid')
      .map((agent) => agent.name) ?? [];
  const visibleAgents = useVisibleAgents(
    workspace.data?.agents,
    editor?.kind === 'role' && editor.entry ? [editor.entry.agent] : [],
  )
    .filter((agent) => agent.config_status !== 'invalid')
    .map((agent) => agent.name);
  const stale = editor && catalog && editor.revision !== catalog.revision;
  function open(next: Editor) {
    setNotice(undefined);
    mutation.reset();
    setEditor(next);
  }
  const actions: EditorActions = {
    busy: mutation.isPending,
    close: () => {
      setEditor(undefined);
      mutation.reset();
    },
    submit: (save) => {
      if (!stale && !mutation.isPending) mutation.mutate(save);
    },
    feedback: (
      <FormMessage
        error={
          stale
            ? 'The catalog changed. Cancel and reopen the editor to use the latest version.'
            : mutation.error?.message
        }
      />
    ),
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Agent organizations</h1>
          <p>Save specialist roles and assemble teams for recurring collaboration.</p>
        </div>
        <Link className="button secondary" to="/collaboration">
          Collaboration
        </Link>
      </div>
      {!catalog ? (
        query.isError ? (
          <ErrorPanel message="Could not load organizations" onRetry={() => void query.refetch()} />
        ) : (
          <Loading>Loading organizations…</Loading>
        )
      ) : (
        <div className="workflow-workspace">
          {workspace.isError && (
            <ErrorPanel message="Could not load agents" onRetry={() => void workspace.refetch()} />
          )}
          <FormMessage success={notice} />
          {editor?.kind === 'role' && (
            <RoleEditor editor={editor} agents={visibleAgents} actions={actions} />
          )}
          {editor?.kind === 'team' && (
            <TeamEditor editor={editor} roles={catalog.roles} actions={actions} />
          )}
          {editor?.kind === 'delete' && <DeleteEntry editor={editor} actions={actions} />}
          <section className="card workflow-card">
            <div className="workflow-heading">
              <h2>Teams</h2>
              <button
                type="button"
                className="button secondary"
                disabled={
                  !!editor ||
                  catalog.roles.length < 2 ||
                  catalog.teams.length >= catalog.team_capacity
                }
                onClick={() => open({ kind: 'team', revision: catalog.revision })}
              >
                <Plus size={16} /> New team
              </button>
            </div>
            {!catalog.teams.length && (
              <p className="form-description">
                {catalog.roles.length < 2
                  ? 'Save two roles to build your first team.'
                  : 'Create a team from the role library.'}
              </p>
            )}
            {catalog.teams.length >= catalog.team_capacity && (
              <p className="form-description">Team limit reached ({catalog.team_capacity}).</p>
            )}
            <div className="workflow-assignments">
              {catalog.teams.map((team) => {
                const assignments = team.role_ids.flatMap((id) => {
                  const role = catalog.roles.find((entry) => entry.id === id);
                  return role
                    ? [{ agent: role.agent, role: role.role, responsibility: role.responsibility }]
                    : [];
                });
                const teamDraft: CollaborationCreate = {
                  title: team.title,
                  objective: team.objective,
                  handoffs: team.handoffs ?? [],
                  layout: team.layout,
                  assignments,
                };
                return (
                  <article key={team.id} className="workflow-role">
                    <h3>{team.title}</h3>
                    <p className="workflow-objective">{team.objective}</p>
                    <ul>
                      {assignments.map(({ role }) => (
                        <li key={role}>{role}</li>
                      ))}
                    </ul>
                    <div className="workflow-actions">
                      <Link className="button primary" to="/collaboration" state={{ teamDraft }}>
                        Use team
                      </Link>
                      <button
                        type="button"
                        className="button secondary"
                        aria-label={`Edit ${team.title}`}
                        disabled={!!editor}
                        onClick={() =>
                          open({ kind: 'team', revision: catalog.revision, entry: team })
                        }
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="button secondary"
                        aria-label={`Delete ${team.title}`}
                        disabled={!!editor}
                        onClick={() =>
                          open({
                            kind: 'delete',
                            target: 'team',
                            id: team.id,
                            name: team.title,
                            revision: catalog.revision,
                          })
                        }
                      >
                        Delete
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
          <section className="card workflow-card">
            <div className="workflow-heading">
              <h2>Role library</h2>
              <button
                type="button"
                className="button secondary"
                disabled={
                  !!editor || !visibleAgents.length || catalog.roles.length >= catalog.role_capacity
                }
                onClick={() => open({ kind: 'role', revision: catalog.revision })}
              >
                <Plus size={16} /> New role
              </button>
            </div>
            {!catalog.roles.length && (
              <p className="form-description">
                Add a role for a registered agent and describe its responsibility.
              </p>
            )}
            {catalog.roles.length >= catalog.role_capacity && (
              <p className="form-description">Role limit reached ({catalog.role_capacity}).</p>
            )}
            <div className="workflow-assignments">
              {catalog.roles.map((role) => {
                const used = catalog.teams.some((team) => team.role_ids.includes(role.id));
                return (
                  <article key={role.id} className="workflow-role">
                    <div className="workflow-heading">
                      <h3>{role.role}</h3>
                      <Badge
                        tone={workspace.data && !agents.includes(role.agent) ? 'amber' : 'neutral'}
                      >
                        {role.agent}
                        {workspace.data && !agents.includes(role.agent) ? ' · Unavailable' : ''}
                      </Badge>
                    </div>
                    <p className="workflow-objective">{role.responsibility}</p>
                    <div className="workflow-actions">
                      <button
                        type="button"
                        className="button secondary"
                        aria-label={`Edit ${role.role}`}
                        disabled={!!editor || !agents.length}
                        onClick={() =>
                          open({ kind: 'role', revision: catalog.revision, entry: role })
                        }
                      >
                        Edit
                      </button>
                      {used ? (
                        <span className="form-description">Used by a team</span>
                      ) : (
                        <button
                          type="button"
                          className="button secondary"
                          aria-label={`Delete ${role.role}`}
                          disabled={!!editor}
                          onClick={() =>
                            open({
                              kind: 'delete',
                              target: 'role',
                              id: role.id,
                              name: role.role,
                              revision: catalog.revision,
                            })
                          }
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        </div>
      )}
    </>
  );
}
