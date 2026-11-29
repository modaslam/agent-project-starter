import { useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, RefreshCw } from 'lucide-react';
import { type FormEvent, useRef, useState } from 'react';
import { getProviders, type Providers, type ProviderStatus, saveCredential } from '../api/client';
import { Badge, ErrorPanel, Loading } from '../components/ui';
import { ModelCatalogPanel } from '../components/ModelCatalog';

const labels = { demo: 'Offline demo', openai: 'OpenAI', claude: 'Anthropic Claude' };
const variables = {
  demo: 'No API key required',
  openai: 'OPENAI_API_KEY',
  claude: 'ANTHROPIC_API_KEY',
};

function keyDescription(status: ProviderStatus) {
  if (status.provider === 'demo') return 'Run scripted examples without a model provider.';
  if (status.source === 'exported') {
    return 'Studio uses a key from your system settings. Save a key here to use it in Studio instead.';
  }
  if (status.use_project_key) {
    return status.configured
      ? 'Studio uses the key saved here.'
      : 'The key was removed from Studio. Add a key here or restore the system key.';
  }
  return status.source === 'dotenv'
    ? 'Studio uses the key saved here.'
    : 'Add an API key to configure this provider.';
}

function ProviderCard({
  status,
  revision,
  busy,
  onSave,
}: {
  status: ProviderStatus;
  revision: string;
  busy: boolean;
  onSave: (
    provider: 'openai' | 'claude',
    revision: string,
    credential: string | null,
    useEnvironment?: boolean,
  ) => Promise<void>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [removing, setRemoving] = useState(false);
  const provider = status.provider;
  const hasKey = status.configured || status.saved_locally;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (provider === 'demo' || busy || !input.current) return;
    const value = input.current.value;
    input.current.value = '';
    await onSave(provider, revision, value);
  }
  return (
    <section className="card provider-card">
      <div className="provider-card-heading">
        <div>
          <KeyRound size={20} />
          <h2>{labels[provider]}</h2>
        </div>
        <Badge tone={status.configured ? 'green' : 'amber'}>
          {provider === 'demo'
            ? 'Offline ready'
            : status.configured
              ? 'Key present'
              : 'Key missing'}
        </Badge>
      </div>
      <p className="provider-variable">{variables[provider]}</p>
      <p>{keyDescription(status)}</p>
      {provider !== 'demo' && (
        <form onSubmit={submit} className="provider-form" autoComplete="off">
          <label className="form-field">
            <span className="field-label">{hasKey ? 'Replacement API key' : 'API key'}</span>
            <input
              ref={input}
              type="password"
              autoComplete="new-password"
              required
              maxLength={4096}
              disabled={busy}
              placeholder="Enter API key"
            />
          </label>
          <div className="provider-actions">
            <button className="button primary" type="submit" disabled={busy}>
              {hasKey ? 'Replace key' : 'Save key'}
            </button>
            {hasKey && (
              <button
                className="button secondary"
                type="button"
                disabled={busy}
                onClick={() => setRemoving(true)}
              >
                Remove key
              </button>
            )}
            {status.use_project_key && (
              <button
                className="button secondary"
                type="button"
                disabled={busy || removing}
                onClick={() => void onSave(provider, revision, null, true)}
              >
                Use system key
              </button>
            )}
          </div>
          {removing && hasKey && (
            <div className="form-message form-warning" role="alert">
              Remove this key from Studio? To revoke it, use your provider's account settings.
              <div className="provider-actions">
                <button
                  className="button secondary"
                  type="button"
                  disabled={busy}
                  onClick={() => setRemoving(false)}
                >
                  Cancel
                </button>
                <button
                  className="button primary"
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setRemoving(false);
                    void onSave(provider, revision, null);
                  }}
                >
                  Confirm removal
                </button>
              </div>
            </div>
          )}
        </form>
      )}
      {provider !== 'demo' && <ModelCatalogPanel provider={provider} disabled={busy} />}
    </section>
  );
}

export function ProvidersPage() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['providers'],
    queryFn: ({ signal }) => getProviders(signal),
  });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  async function save(
    provider: 'openai' | 'claude',
    revision: string,
    credential: string | null,
    useEnvironment = false,
  ) {
    setBusy(true);
    setMessage(null);
    try {
      const result = useEnvironment
        ? await saveCredential(provider, revision, null, true)
        : await saveCredential(provider, revision, credential);
      client.setQueryData<Providers>(['providers'], result);
      await Promise.all([
        client.invalidateQueries({ queryKey: ['workspace'] }),
        client.invalidateQueries({ queryKey: ['readiness'] }),
        client.invalidateQueries({ queryKey: ['playground-plan'] }),
        client.invalidateQueries({ queryKey: ['conversation-plan'] }),
        client.invalidateQueries({ queryKey: ['collaboration-plan'] }),
        client.resetQueries({ queryKey: ['model-catalog', provider] }),
      ]);
      setMessage({
        text: useEnvironment
          ? 'Studio will use the system key when available.'
          : credential === null
            ? 'Key removed from Studio.'
            : 'Local key saved.',
        error: false,
      });
    } catch (cause) {
      setMessage({
        text: cause instanceof Error ? cause.message : 'Could not update the key.',
        error: true,
      });
      await query.refetch();
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Providers</h1>
          <p>Manage local model provider credentials. Keys are never displayed after saving.</p>
        </div>
        <button
          type="button"
          className="button secondary"
          disabled={busy || query.isFetching}
          onClick={() => {
            void query.refetch();
            void client.invalidateQueries({ queryKey: ['model-catalog'] });
          }}
        >
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      <div className="form-message form-warning">
        Credentials are stored in plaintext in your gitignored project-root .env file. Presence is
        checked locally. Model discovery makes an explicit authenticated metadata request only; it
        does not run an inference or submit a prompt.
      </div>
      {message && (
        <div
          role={message.error ? 'alert' : 'status'}
          className={`form-message ${message.error ? 'form-error' : 'form-success'}`}
        >
          {message.text}
        </div>
      )}
      {query.isError ? (
        <ErrorPanel message="Provider status unavailable" onRetry={() => void query.refetch()} />
      ) : !query.data ? (
        <Loading>Loading providers…</Loading>
      ) : (
        <div className="provider-grid">
          {query.data.providers.map((status) => (
            <ProviderCard
              key={status.provider}
              status={status}
              revision={query.data.revision}
              busy={busy || query.isFetching}
              onSave={save}
            />
          ))}
        </div>
      )}
    </>
  );
}
