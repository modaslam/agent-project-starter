import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, Plus } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router';
import type { AgentCreate } from '../api/client';
import { createAgent, getCreationOptions } from '../api/client';
import { Field, FormMessage, FormSection, useUnsavedWarning } from '../components/forms';
import { OllamaModelPicker } from '../components/OllamaModelPicker';
import { ModelCatalogPanel } from '../components/ModelCatalog';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { ToolPicker } from '../components/ToolPicker';

export function CreateAgentPage() {
  const options = useQuery({
    queryKey: ['creation-options'],
    queryFn: ({ signal }) => getCreationOptions(signal),
  });
  const [review, setReview] = useState<AgentCreate | null>(null);
  const client = useQueryClient();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { isDirty },
    reset,
    watch,
    setValue,
  } = useForm<AgentCreate>({
    defaultValues: {
      name: '',
      purpose: '',
      provider: 'demo',
      model: null,
      toolset: 'none',
      tools: null,
    },
  });
  const provider = watch('provider');
  const selectedModel = watch('model');
  const toolset = watch('toolset');
  const tools = watch('tools');
  const mutation = useMutation({
    mutationFn: createAgent,
    onSuccess: async (result) => {
      reset();
      await client.invalidateQueries({ queryKey: ['workspace'] });
      navigate(`/agents/${encodeURIComponent(result.name)}/edit`, {
        replace: true,
        state: { created: true },
      });
    },
  });
  useUnsavedWarning(isDirty && !mutation.isSuccess);
  if (options.isError)
    return (
      <ErrorPanel
        message="Could not load creation options"
        onRetry={() => void options.refetch()}
      />
    );
  if (!options.data) return <Loading>Loading registered toolsets…</Loading>;
  return (
    <>
      <div className="page-heading">
        <div>
          <Link className="text-link" to="/agents">
            <ArrowLeft size={16} /> All agents
          </Link>
          <h1>Create agent</h1>
          <p>Generate a project-specific agent using the shared initializer.</p>
        </div>
        <Badge tone="blue">No inference requests</Badge>
      </div>
      <div className="wizard-steps">
        <span
          className={!review ? 'current' : 'complete'}
          aria-current={!review ? 'step' : undefined}
        >
          <span>1</span> Agent details
        </span>
        <ArrowRight size={17} />
        <span className={review ? 'current' : ''} aria-current={review ? 'step' : undefined}>
          <span>2</span> Review & create
        </span>
      </div>
      <form
        className="card editor-card"
        onSubmit={handleSubmit((data) => {
          if (review) mutation.mutate(review);
          else setReview(data);
        })}
      >
        {!review ? (
          <FormSection
            title="Agent details"
            description="Choose an identifier, purpose, provider and registered toolset. You can edit execution settings after creation."
          >
            <Field
              label="Agent name"
              help="Lowercase letters, numbers and single hyphens; e.g. research-agent."
            >
              <input
                {...register('name', { required: true })}
                required
                pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
                maxLength={64}
                placeholder="research-agent"
              />
            </Field>
            <div className="form-wide">
              <ToolPicker
                options={options.data}
                toolset={toolset}
                tools={tools ?? null}
                onChange={(preset, selection) => {
                  setValue('toolset', preset, { shouldDirty: true });
                  setValue('tools', selection, { shouldDirty: true });
                }}
              />
            </div>
            <div className="form-wide">
              <Field
                label="Purpose"
                help="This becomes the initial instructions and draft knowledge profile."
              >
                <textarea
                  {...register('purpose', { required: true })}
                  required
                  maxLength={2000}
                  rows={4}
                  placeholder="Describe what this agent should do…"
                />
              </Field>
            </div>
            <Field label="Provider">
              <select {...register('provider')}>
                <option value="demo">Demo (offline)</option>
                <option value="openai">OpenAI</option>
                <option value="claude">Claude</option>
                <option value="ollama">Ollama (local)</option>
              </select>
            </Field>
            <Field
              label="Model identifier"
              help="Optional for drafts. Enter a model ID manually or choose one from discovery."
            >
              <input
                {...register('model', {
                  setValueAs: (value) => (typeof value === 'string' ? value.trim() || null : null),
                })}
                maxLength={128}
                placeholder="Model ID"
                autoComplete="off"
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
                  onSelect={(model) =>
                    setValue('model', model, { shouldDirty: true, shouldValidate: true })
                  }
                />
              </div>
            ) : null}
          </FormSection>
        ) : (
          <FormSection
            title="Review your new agent"
            description="Studio will create five new files. Existing agents and files are never overwritten."
          >
            <div className="form-wide">
              <dl className="review-details">
                <dt>Name</dt>
                <dd>{review.name}</dd>
                <dt>Purpose</dt>
                <dd>{review.purpose}</dd>
                <dt>Provider</dt>
                <dd>{review.provider}</dd>
                <dt>Model</dt>
                <dd>{review.model ?? 'Unspecified'}</dd>
                <dt>Toolset</dt>
                <dd>
                  {review.tools == null ? review.toolset : review.tools.join(', ') || 'No tools'}
                </dd>
              </dl>
              <p className="form-description">
                The scaffold includes definition.json, config.json, instructions.md, README.md and a
                draft knowledge profile. No API calls or state writes are made.
              </p>
            </div>
          </FormSection>
        )}
        <FormMessage error={mutation.error?.message} />
        <div className="editor-actions">
          <button
            type="button"
            className="button secondary"
            disabled={mutation.isPending}
            onClick={() => {
              if (review) {
                setReview(null);
                mutation.reset();
              } else navigate('/agents');
            }}
          >
            {review ? 'Back' : 'Cancel'}
          </button>
          <button type="submit" className="button primary" disabled={mutation.isPending}>
            {review ? (
              <>
                <Plus size={17} />
                {mutation.isPending ? 'Creating…' : 'Create agent'}
              </>
            ) : (
              <>
                Review agent <ArrowRight size={17} />
              </>
            )}
          </button>
        </div>
      </form>
    </>
  );
}
