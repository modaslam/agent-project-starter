import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link } from 'react-router';
import {
  getAgentEditor,
  getSkill,
  getSkills,
  previewSkillImport,
  saveAgentInstructions,
  saveSkill,
  type SkillEntry,
} from '../api/client';
import { useWorkspace } from '../api/queries';
import { AgentResponse } from '../components/AgentResponse';
import { Field, FormMessage } from '../components/forms';
import { Loading } from '../components/ui';

const libraryKey = ['skills'];
const skillLimit = 16000;
const instructionLimit = 32768;

function SkillPreview({ skill }: { skill: SkillEntry }) {
  const [view, setView] = useState<'preview' | 'raw'>('preview');
  const markdown = skill.text.replace(
    /^---[ \t]*\r?\n(?=[\w-]+:[ \t])(?:[^\n]*\n)*?---[ \t]*\r?(?:\n|$)/,
    '',
  );
  return (
    <>
      <fieldset className="provider-actions skill-view-options" aria-label="Skill view">
        {(['preview', 'raw'] as const).map((mode) => (
          <button
            key={mode}
            type="button"
            className={`button ${view === mode ? 'primary' : 'secondary'}`}
            aria-pressed={view === mode}
            onClick={() => setView(mode)}
          >
            {mode === 'preview' ? 'Preview' : 'Raw Markdown'}
          </button>
        ))}
      </fieldset>
      {view === 'raw' ? (
        <pre className="playground-response">{skill.text}</pre>
      ) : (
        <div className="playground-response skill-markdown-preview">
          <AgentResponse response={markdown} />
        </div>
      )}
    </>
  );
}

function ApplySkill({ skill }: { skill: SkillEntry }) {
  const workspace = useWorkspace();
  const [agent, setAgent] = useState('');
  const [instructions, setInstructions] = useState('');
  const agents = workspace.data?.agents.filter((item) => item.source === 'project') ?? [];
  const prepare = useMutation({
    mutationFn: async (name: string) => {
      const editor = await getAgentEditor(name);
      if (editor.instructions === null || editor.instructions_revision === null) {
        throw new Error('This agent has no editable instructions file.');
      }
      return { revision: editor.instructions_revision, instructions: editor.instructions };
    },
    onSuccess: (editor) =>
      setInstructions(
        `${editor.instructions.trimEnd()}\n\n# Skill: ${skill.name}\n\n${skill.text.trim()}\n`,
      ),
  });
  const save = useMutation({
    mutationFn: ({ name, revision, text }: { name: string; revision: string; text: string }) =>
      saveAgentInstructions(name, revision, text),
    onSuccess: () => prepare.reset(),
  });
  const busy = prepare.isPending || save.isPending;
  return (
    <div className="playground-form">
      <h3>Apply to an agent</h3>
      <p className="form-description">
        Review a copy of the skill in the agent’s instructions before saving.
      </p>
      <Field label="Agent">
        <select
          value={agent}
          disabled={busy || !agents.length}
          onChange={(event) => {
            setAgent(event.target.value);
            prepare.reset();
            save.reset();
          }}
        >
          <option value="">Select a project agent</option>
          {agents.map((item) => (
            <option key={item.name} value={item.name}>
              {item.name}
            </option>
          ))}
        </select>
      </Field>
      <button
        className="button secondary"
        type="button"
        disabled={!agent || busy}
        onClick={() => {
          save.reset();
          prepare.mutate(agent);
        }}
      >
        {prepare.isPending ? 'Loading instructions…' : 'Prepare instructions'}
      </button>
      <FormMessage
        error={workspace.error?.message ?? prepare.error?.message ?? save.error?.message}
        success={save.isSuccess ? `Instructions saved for ${agent}.` : undefined}
      />
      {prepare.data && (
        <>
          <Field
            label="Review agent instructions"
            help={`Limit: ${instructionLimit.toLocaleString()} characters.`}
          >
            <textarea
              rows={12}
              value={instructions}
              disabled={busy}
              onChange={(event) => setInstructions(event.target.value)}
            />
          </Field>
          {instructions.length > instructionLimit && (
            <FormMessage error="Shorten the instructions before saving." />
          )}
          <button
            type="button"
            className="button primary"
            disabled={busy || !instructions.trim() || instructions.length > instructionLimit}
            onClick={() =>
              save.mutate({ name: agent, revision: prepare.data.revision, text: instructions })
            }
          >
            {save.isPending ? 'Saving…' : 'Save agent instructions'}
          </button>
        </>
      )}
    </div>
  );
}

function EditSkill({
  initial,
  onSaved,
}: {
  initial?: SkillEntry;
  onSaved: (skill: SkillEntry) => void;
}) {
  const [name, setName] = useState(initial?.name ?? '');
  const [text, setText] = useState(initial?.text ?? '');
  const [url, setUrl] = useState('');
  const [fileError, setFileError] = useState<string>();
  const loadFile = useMutation({
    mutationFn: async (file: File) => {
      if (file.size > 65536) throw new Error('Choose a UTF-8 file of up to 64 KiB.');
      const value = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
      if (!value.trim() || value.length > skillLimit || value.includes('\0')) {
        throw new Error('Choose nonempty text of up to 16,000 characters.');
      }
      return value;
    },
    onSuccess: setText,
    onError: (error) => setFileError(error.message),
  });
  const loadUrl = useMutation({
    mutationFn: previewSkillImport,
    onSuccess: (draft) => setText(draft.text),
  });
  const save = useMutation({ mutationFn: saveSkill, onSuccess: onSaved });
  const busy = loadFile.isPending || loadUrl.isPending || save.isPending;
  return (
    <section className="card playground-card">
      <h2>{initial ? 'Edit local skill' : 'Create a skill'}</h2>
      <Field label="Skill name" help="Use lowercase letters, numbers, and hyphens.">
        <input
          value={name}
          maxLength={64}
          disabled={busy || !!initial}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <details className="resource-disclosure">
        <summary>Import Markdown</summary>
        <Field label="Markdown file" help="Choose a file to replace the draft text below.">
          <input
            className="file-picker"
            type="file"
            accept=".md,.markdown,.txt"
            disabled={busy}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = '';
              if (file) {
                setFileError(undefined);
                loadUrl.reset();
                loadFile.mutate(file);
              }
            }}
          />
        </Field>
        <Field
          label="Raw Markdown URL"
          help="Use a direct public HTTPS link to preview its text below."
        >
          <input
            type="url"
            maxLength={2048}
            value={url}
            disabled={busy}
            onChange={(event) => setUrl(event.target.value)}
          />
        </Field>
        <button
          className="button secondary"
          type="button"
          disabled={busy || !url.trim()}
          onClick={() => {
            setFileError(undefined);
            loadUrl.mutate(url.trim());
          }}
        >
          {loadUrl.isPending ? 'Loading preview…' : 'Preview from URL'}
        </button>
        <FormMessage error={fileError ?? loadUrl.error?.message} />
      </details>
      <Field
        label="Skill instructions"
        help="Review imported instructions before saving or applying them."
      >
        <textarea
          rows={12}
          maxLength={skillLimit}
          value={text}
          disabled={busy}
          onChange={(event) => setText(event.target.value)}
        />
      </Field>
      <FormMessage error={save.error?.message} />
      <button
        className="button primary"
        type="button"
        disabled={busy || !name.trim() || !text.trim()}
        onClick={() => save.mutate({ name: name.trim(), text, revision: initial?.revision })}
      >
        {save.isPending ? 'Saving…' : 'Save skill'}
      </button>
    </section>
  );
}

export function SkillsPage() {
  const client = useQueryClient();
  const [selected, setSelected] = useState('');
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<SkillEntry>();
  const [notice, setNotice] = useState<string>();
  const library = useQuery({ queryKey: libraryKey, queryFn: ({ signal }) => getSkills(signal) });
  const detail = useQuery({
    queryKey: ['skill', selected],
    enabled: !!selected,
    queryFn: ({ signal }) => getSkill(selected, signal),
  });
  const matching =
    library.data?.filter((skill) => skill.name.includes(search.trim().toLowerCase())) ?? [];
  const skill = detail.data;
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Skill library</h1>
          <p>Find reusable instructions, write your own, or import a Markdown skill.</p>
        </div>
      </div>
      <FormMessage success={notice} />
      <div className="playground-grid">
        <section className="card playground-card">
          <h2>Browse skills</h2>
          <FormMessage error={library.error?.message ?? detail.error?.message} />
          {library.isPending ? (
            <Loading />
          ) : (
            <>
              <Field label="Search skills">
                <input value={search} onChange={(event) => setSearch(event.target.value)} />
              </Field>
              <Field label="Select a skill">
                <select value={selected} onChange={(event) => setSelected(event.target.value)}>
                  <option value="">
                    {matching.length ? 'Choose a skill' : 'No matching skills'}
                  </option>
                  {matching.map((item) => (
                    <option key={item.name} value={item.name}>
                      {item.name} · {item.source === 'project' ? 'Project' : 'Local'}
                    </option>
                  ))}
                </select>
              </Field>
            </>
          )}
          {skill && (
            <>
              <h3>{skill.name}</h3>
              <SkillPreview skill={skill} />
              {skill.source === 'studio' && (
                <button
                  className="button secondary"
                  type="button"
                  onClick={() => setEditing(skill)}
                >
                  Edit this skill
                </button>
              )}
              <ApplySkill key={`${skill.name}:${skill.revision}`} skill={skill} />
            </>
          )}
        </section>
        <div className="playground-form">
          {editing && (
            <button
              className="button secondary"
              type="button"
              onClick={() => setEditing(undefined)}
            >
              New skill
            </button>
          )}
          <EditSkill
            key={editing ? `${editing.name}:${editing.revision}` : 'new'}
            initial={editing}
            onSaved={(entry) => {
              client.setQueryData(['skill', entry.name], entry);
              void client.invalidateQueries({ queryKey: libraryKey });
              setSearch('');
              setSelected(entry.name);
              setEditing(entry);
              setNotice(`Saved ${entry.name} to the local library.`);
            }}
          />
        </div>
      </div>
      <section className="card playground-card resource-card">
        <h2>Web reader</h2>
        <p>
          Preview text from one public HTTPS page in Playground, or select <code>read_webpage</code>{' '}
          when configuring tools for a CLI agent.
        </p>
        <Link className="button secondary" to="/playground">
          Open Playground
        </Link>
      </section>
    </>
  );
}
