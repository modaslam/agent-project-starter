import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, FileText, RefreshCw, Save, Settings2, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useLocation, useParams } from 'react-router';
import type { AgentEditor, EditableSettings } from '../api/client';
import {
  getAgentEditor,
  getCreationOptions,
  saveAgentConfig,
  saveAgentInstructions,
  saveAgentTools,
} from '../api/client';
import { Field, FormMessage, FormSection, useUnsavedWarning } from '../components/forms';
import { OllamaModelPicker } from '../components/OllamaModelPicker';
import { ModelCatalogPanel } from '../components/ModelCatalog';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { AgentVersions } from './AgentVersions';
import { ToolPicker } from '../components/ToolPicker';

type NumericKey = NonNullable<
  {
    [K in keyof EditableSettings]: EditableSettings[K] extends number ? K : never;
  }[keyof EditableSettings]
>;
const limits: Array<{ key: NumericKey; label: string; min: number; max: number; step?: string }> = [
  { key: 'max_output_tokens', label: 'Output tokens per request', min: 1, max: 1000000 },
  { key: 'max_rounds', label: 'Max tool rounds', min: 0, max: 1000 },
  { key: 'max_calls', label: 'Max tool calls', min: 0, max: 10000 },
  {
    key: 'request_timeout',
    label: 'Request timeout (seconds)',
    min: 0.001,
    max: 86400,
    step: 'any',
  },
  { key: 'deadline', label: 'Run deadline (seconds)', min: 0.001, max: 86400, step: 'any' },
  { key: 'max_context_bytes', label: 'Context limit (bytes)', min: 1, max: 100000000 },
];

function ConfigForm({
  editor,
  onSaved,
}: {
  editor: AgentEditor;
  onSaved: (value: AgentEditor) => void;
}) {
  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { isDirty },
  } = useForm<EditableSettings>({ defaultValues: editor.settings });
  const provider = watch('provider');
  const selectedModel = watch('model');
  const mutation = useMutation({
    mutationKey: ['agent-save', editor.name],
    mutationFn: (settings: EditableSettings) =>
      saveAgentConfig(editor.name, editor.config_revision, settings),
    onSuccess: (value) => {
      reset(value.settings);
      onSaved(value);
    },
  });
  const busy = useIsMutating({ mutationKey: ['agent-save', editor.name] }) > 0;
  useUnsavedWarning(isDirty);
  return (
    <form className="card editor-card" onSubmit={handleSubmit((data) => mutation.mutate(data))}>
      <div className="card-heading editor-title">
        <div>
          <h2>
            <Settings2 size={20} /> Configuration
          </h2>
          <p>Saved file settings. Environment overrides take precedence at execution.</p>
        </div>
        {isDirty && <Badge tone="amber">Unsaved changes</Badge>}
      </div>
      <fieldset className="editor-body" disabled={busy}>
        <FormSection
          title="Model"
          description="Discover available models or enter a model identifier manually."
        >
          <Field label="Provider">
            <select {...register('provider')}>
              <option value="demo">Demo</option>
              <option value="openai">OpenAI</option>
              <option value="claude">Claude</option>
              <option value="ollama">Ollama (local)</option>
            </select>
          </Field>
          <Field label="Model identifier">
            <input
              {...register('model', {
                setValueAs: (value) => (typeof value === 'string' ? value.trim() || null : null),
              })}
              maxLength={128}
              autoComplete="off"
              placeholder="Model ID"
            />
          </Field>
          {provider === 'ollama' ? (
            <div className="form-wide">
              <OllamaModelPicker
                selected={selectedModel}
                onSelect={(model) =>
                  setValue('model', model, { shouldDirty: true, shouldValidate: true })
                }
              />
            </div>
          ) : provider !== 'demo' ? (
            <div className="form-wide">
              <ModelCatalogPanel
                key={provider}
                provider={provider}
                selected={selectedModel}
                disabled={busy}
                onSelect={(model) =>
                  setValue('model', model, { shouldDirty: true, shouldValidate: true })
                }
              />
            </div>
          ) : null}
        </FormSection>
        <FormSection
          title="Response presentation"
          description="Studio only. Markdown remains the default."
        >
          <Field label="Response format">
            <select {...register('response_format')}>
              <option value="markdown">Markdown</option>
              <option value="structured">Interactive structured response</option>
              <option value="openui">OpenUI (progressive generative UI)</option>
            </select>
          </Field>
        </FormSection>
        <FormSection
          title="Execution limits"
          description="Studio runs are text-only and stop after 60 seconds at most. The command line uses all of these limits."
        >
          {limits.map((field) => (
            <Field label={field.label} key={field.key}>
              <input
                type="number"
                {...register(field.key, { valueAsNumber: true })}
                min={field.min}
                max={field.max}
                step={field.step ?? '1'}
                required
              />
            </Field>
          ))}
        </FormSection>
        <FormSection
          title="State and memory"
          description="Select persistent SQLite or in-process storage. Explicit memory requires storage."
        >
          <Field label="Storage">
            <select {...register('store')}>
              <option value="none">None</option>
              <option value="memory">In-process memory</option>
              <option value="sqlite">SQLite</option>
            </select>
          </Field>
          <Field label="Session retention (seconds)">
            <input
              type="number"
              {...register('ttl_seconds', { valueAsNumber: true })}
              min={1}
              max={315360000}
              required
            />
          </Field>
          <label className="checkbox-label">
            <input type="checkbox" {...register('enable_memory')} /> Enable explicit memory
          </label>
          <label className="checkbox-label">
            <input type="checkbox" {...register('recover_read_only')} /> Recover read-only tools
          </label>
        </FormSection>
        <FormSection
          title="Observability"
          description="Existing file destinations are preserved. No log or metrics files are created by saving."
        >
          <Field label="Logging backend">
            <select {...register('log_backend')}>
              <option value="none">None</option>
              <option value="console">Console</option>
              <option value="jsonl">JSONL</option>
              <option value="both">Console + JSONL</option>
            </select>
          </Field>
          <Field label="Log level">
            <select {...register('log_level')}>
              {['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'].map((level) => (
                <option key={level}>{level}</option>
              ))}
            </select>
          </Field>
          <Field label="Log rotation (bytes)">
            <input
              type="number"
              {...register('log_max_bytes', { valueAsNumber: true })}
              min={1}
              max={1000000000}
              required
            />
          </Field>
          <Field label="Backup count">
            <input
              type="number"
              {...register('log_backup_count', { valueAsNumber: true })}
              min={1}
              max={1000}
              required
            />
          </Field>
          <Field label="Metrics backend">
            <select {...register('metrics_backend')}>
              <option value="none">None</option>
              <option value="prometheus_textfile">Prometheus textfile</option>
            </select>
          </Field>
        </FormSection>
      </fieldset>
      <FormMessage error={mutation.error?.message} />
      <div className="editor-actions">
        <button
          type="button"
          className="button secondary"
          disabled={!isDirty || busy}
          onClick={() => {
            reset();
            mutation.reset();
          }}
        >
          Reset changes
        </button>
        <button type="submit" className="button primary" disabled={!isDirty || busy}>
          <Save size={17} />
          {mutation.isPending ? 'Saving…' : 'Save configuration'}
        </button>
      </div>
    </form>
  );
}

function InstructionsForm({
  editor,
  onSaved,
}: {
  editor: AgentEditor;
  onSaved: (value: AgentEditor) => void;
}) {
  const {
    register,
    handleSubmit,
    reset,
    formState: { isDirty },
  } = useForm<{ instructions: string }>({
    defaultValues: { instructions: editor.instructions ?? '' },
  });
  const mutation = useMutation({
    mutationKey: ['agent-save', editor.name],
    mutationFn: (data: { instructions: string }) =>
      saveAgentInstructions(editor.name, editor.instructions_revision ?? '', data.instructions),
    onSuccess: (value) => {
      reset({ instructions: value.instructions ?? '' });
      onSaved(value);
    },
  });
  const busy = useIsMutating({ mutationKey: ['agent-save', editor.name] }) > 0;
  useUnsavedWarning(isDirty);
  if (editor.instructions === null || !editor.instructions_revision)
    return (
      <section className="card editor-card">
        <div className="card-heading">
          <div>
            <h2>Instructions</h2>
            <p>
              This agent uses an external or overridden instructions path. Edit that file locally.
            </p>
          </div>
        </div>
      </section>
    );
  return (
    <form className="card editor-card" onSubmit={handleSubmit((data) => mutation.mutate(data))}>
      <div className="card-heading editor-title">
        <div>
          <h2>
            <FileText size={20} /> Instructions
          </h2>
          <p>Application prompt stored in the agent's own instructions.md.</p>
        </div>
        {isDirty && <Badge tone="amber">Unsaved changes</Badge>}
      </div>
      <div className="instructions-body">
        <Field
          label="Agent instructions"
          help="Markdown is edited as plain text. Never include credentials or sensitive data."
        >
          <textarea
            className="instructions-input"
            {...register('instructions', { required: true })}
            rows={16}
            required
            maxLength={32768}
            disabled={busy}
          />
        </Field>
      </div>
      <FormMessage error={mutation.error?.message} />
      <div className="editor-actions">
        <button
          type="button"
          className="button secondary"
          disabled={!isDirty || busy}
          onClick={() => {
            reset();
            mutation.reset();
          }}
        >
          Reset changes
        </button>
        <button type="submit" className="button primary" disabled={!isDirty || busy}>
          <Save size={17} />
          {mutation.isPending ? 'Saving…' : 'Save instructions'}
        </button>
      </div>
    </form>
  );
}

function ToolsForm({
  editor,
  onSaved,
}: {
  editor: AgentEditor;
  onSaved: (value: AgentEditor) => void;
}) {
  const savedTools = editor.tools ?? null;
  const [selection, setSelection] = useState({ toolset: editor.toolset, tools: savedTools });
  const options = useQuery({
    queryKey: ['creation-options'],
    queryFn: ({ signal }) => getCreationOptions(signal),
  });
  const mutation = useMutation({
    mutationKey: ['agent-save', editor.name],
    mutationFn: () =>
      saveAgentTools(editor.name, { ...selection, revision: editor.config_revision }),
    onSuccess: onSaved,
  });
  const busy = useIsMutating({ mutationKey: ['agent-save', editor.name] }) > 0;
  const dirty =
    selection.toolset !== editor.toolset ||
    JSON.stringify(selection.tools) !== JSON.stringify(savedTools);
  useUnsavedWarning(dirty);
  return (
    <form
      className="card editor-card"
      onSubmit={(event) => {
        event.preventDefault();
        if (dirty && !busy) mutation.mutate();
      }}
    >
      <div className="card-heading editor-title">
        <div>
          <h2>Tools</h2>
          <p>Set the agent’s tool access for CLI runs.</p>
        </div>
        {dirty && <Badge tone="amber">Unsaved changes</Badge>}
      </div>
      <fieldset className="editor-body" disabled={busy}>
        {options.isError ? (
          <ErrorPanel
            message="Could not load registered tools"
            onRetry={() => void options.refetch()}
          />
        ) : options.data ? (
          <ToolPicker
            options={options.data}
            {...selection}
            onChange={(toolset, tools) => setSelection({ toolset, tools })}
          />
        ) : (
          <Loading>Loading registered tools…</Loading>
        )}
      </fieldset>
      <FormMessage error={mutation.error?.message} />
      <div className="editor-actions">
        <button className="button primary" type="submit" disabled={!dirty || busy || !options.data}>
          <Save size={17} /> Save tools
        </button>
      </div>
    </form>
  );
}

export function AgentEditorPage() {
  const { name = '' } = useParams();
  const location = useLocation();
  const client = useQueryClient();
  const [message, setMessage] = useState(
    location.state?.created ? 'Agent created. Review its configuration and instructions.' : '',
  );
  const [reloadVersion, setReloadVersion] = useState(0);
  const busy = useIsMutating({ mutationKey: ['agent-save', name] }) > 0;
  const query = useQuery({
    queryKey: ['agent-editor', name],
    queryFn: ({ signal }) => getAgentEditor(name, signal),
    enabled: !!name,
    staleTime: Infinity,
    gcTime: 0,
  });
  if (query.isError)
    return (
      <>
        <Link className="text-link" to="/agents">
          <ArrowLeft size={16} /> All agents
        </Link>
        <ErrorPanel message={query.error.message} onRetry={() => void query.refetch()} />
      </>
    );
  if (!query.data) return <Loading>Loading agent configuration…</Loading>;
  const editor = query.data;
  const updated = (value: AgentEditor, message: string) => {
    client.setQueryData(['agent-editor', name], value);
    void client.invalidateQueries({ queryKey: ['workspace'] });
    void client.invalidateQueries({ queryKey: ['readiness', name] });
    void client.invalidateQueries({ queryKey: ['agent-versions', name] });
    void client.invalidateQueries({ queryKey: ['agent-version-comparison', name] });
    void client.invalidateQueries({ queryKey: ['playground-plan', name] });
    void client.invalidateQueries({ queryKey: ['conversation-plan', name] });
    void client.invalidateQueries({ queryKey: ['collaboration-plan', name] });
    setMessage(message);
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <Link className="text-link" to="/agents">
            <ArrowLeft size={16} /> All agents
          </Link>
          <h1>{editor.name}</h1>
          <p>
            Project agent ·{' '}
            {editor.tools == null
              ? `Toolset: ${editor.toolset}`
              : `${editor.tools.length} selected tools`}
          </p>
        </div>
        <div className="heading-actions">
          <button
            type="button"
            className="button secondary"
            disabled={busy || query.isFetching}
            onClick={async () => {
              if (
                !window.confirm(
                  'Reload settings and instructions from disk? Unsaved edits will be discarded.',
                )
              )
                return;
              const result = await query.refetch();
              if (result.isSuccess) {
                setReloadVersion((value) => value + 1);
                setMessage('Agent files reloaded.');
                void client.invalidateQueries({ queryKey: ['agent-versions', name] });
                void client.invalidateQueries({ queryKey: ['agent-version-comparison', name] });
              }
            }}
          >
            <RefreshCw size={16} /> Reload files
          </button>
          <Link className="button secondary" to={`/readiness?agent=${encodeURIComponent(name)}`}>
            <ShieldCheck size={17} /> Check readiness
          </Link>
        </div>
      </div>
      <FormMessage success={message || undefined} />
      {editor.environment_overrides.length > 0 && (
        <div className="form-message form-warning">
          <strong>Environment overrides:</strong> {editor.environment_overrides.join(', ')}. Saved
          settings may differ from effective runtime settings.
        </div>
      )}
      <div className="editor-grid">
        <ConfigForm
          key={`${JSON.stringify(editor.settings)}:${reloadVersion}`}
          editor={editor}
          onSaved={(value) =>
            updated(value, 'Configuration saved. Run readiness to verify effective settings.')
          }
        />
        <InstructionsForm
          key={`${editor.instructions ?? 'external'}:${reloadVersion}`}
          editor={editor}
          onSaved={(value) =>
            updated(value, 'Instructions saved. Run readiness to verify effective settings.')
          }
        />
      </div>
      <ToolsForm
        key={`${editor.toolset}:${JSON.stringify(editor.tools)}:${reloadVersion}`}
        editor={editor}
        onSaved={(value) => updated(value, 'Tool selection saved.')}
      />
      <AgentVersions
        editor={editor}
        busy={busy || query.isFetching}
        onRestored={(value) => {
          setReloadVersion((previous) => previous + 1);
          updated(value, 'Restored as a new version.');
        }}
      />
    </>
  );
}
