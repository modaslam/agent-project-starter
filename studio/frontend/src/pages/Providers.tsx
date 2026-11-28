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
  ) => Promise<void>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [removing, setRemoving] = useState(false);
  const provider = status.provider;
  const editable = provider !== 'demo' && status.source !== 'exported';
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
      <p>
        {status.source === 'exported'
          ? 'Managed by the server environment. Exported values take precedence over .env, even when empty.'
          : status.source === 'dotenv'
            ? 'Stored in the project-root .env file.'
            : provider === 'demo'
              ? 'Run scripted examples without a model provider.'
              : 'Add a local API key to configure this provider.'}
      </p>
      {editable && (
        <form onSubmit={submit} className="provider-form" autoComplete="off">
          <label className="form-field">
            <span className="field-label">
              {status.saved_locally ? 'Replacement API key' : 'API key'}
            </span>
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
              {status.saved_locally ? 'Replace key' : 'Save key'}
            </button>
            {status.saved_locally && (
              <button
                className="button secondary"
                type="button"
                disabled={busy}
                onClick={() => setRemoving(true)}
              >
                Remove key
              </button>
            )}
          </div>
          {removing && status.saved_locally && (
            <div className="form-message form-warning" role="alert">
              Remove the saved local key? This does not revoke the key at the provider.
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
  async function save(provider: 'openai' | 'claude', revision: string, credential: string | null) {
    setBusy(true);
    setMessage(null);
    try {
      const result = await saveCredential(provider, revision, credential);
      client.setQueryData<Providers>(['providers'], result);
      await Promise.all([
        client.invalidateQueries({ queryKey: ['workspace'] }),
        client.invalidateQueries({ queryKey: ['readiness'] }),
        client.resetQueries({ queryKey: ['model-catalog', provider] }),
      ]);
      setMessage({
        text: credential === null ? 'Local key removed.' : 'Local key saved.',
        error: false,
      });
    } catch {
      setMessage({
        text: 'Could not update the key. Refresh provider status and review the local .env file or key format before retrying.',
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
