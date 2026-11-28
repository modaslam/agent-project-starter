import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { discoverModels, getModelCatalog, type ModelProvider } from '../api/client';
import { Field, FormMessage } from './forms';
import { Badge } from './ui';

const labels = { openai: 'OpenAI', claude: 'Anthropic Claude' };
const errors: Record<string, string> = {
  AUTHENTICATION: 'The provider rejected the API key. Review the configured credential.',
  PERMISSION_DENIED: 'The API key does not have permission to list models.',
  RATE_LIMITED: 'The provider is rate limiting requests. Try again later.',
  QUOTA_EXCEEDED: 'The provider reported a quota or billing restriction.',
  TIMEOUT: 'The provider did not respond within the discovery timeout.',
  CONNECTION_ERROR: 'Could not connect to the provider.',
  PROVIDER_UNAVAILABLE: 'The provider is temporarily unavailable.',
  INVALID_RESPONSE: 'The provider returned an unexpected catalog response.',
  REDIRECT_REJECTED: 'The provider redirected the request. Discovery was stopped.',
};

export function ModelCatalogPanel({
  provider,
  selected,
  onSelect,
  disabled = false,
}: {
  provider: ModelProvider;
  selected?: string | null;
  onSelect?: (model: string) => void;
  disabled?: boolean;
}) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['model-catalog', provider],
    queryFn: ({ signal }) => getModelCatalog(provider, signal),
    staleTime: 0,
    retry: false,
  });
  const refresh = useMutation({
    mutationFn: () => discoverModels(provider),
    onSuccess: async (data) => {
      await client.cancelQueries({ queryKey: ['model-catalog', data.provider] });
      client.setQueryData(['model-catalog', data.provider], data);
    },
  });
  const data = query.data;
  const busy = disabled || query.isFetching || refresh.isPending;
  const status = data?.status;
  const canDiscover = status !== 'missing_key';
  return (
    <div className="model-catalog">
      <div className="playground-heading">
        <strong>Model catalog</strong>
        {status === 'ready' && <Badge tone="green">Loaded</Badge>}
        {status === 'stale' && <Badge tone="amber">Stale cache</Badge>}
      </div>
      <p className="form-description">
        Discover model IDs available to your configured {labels[provider]} API key. This sends an
        authenticated metadata request, not a prompt or inference request.
      </p>
      {query.isPending && <p className="form-description">Checking local catalog…</p>}
      {status === 'missing_key' && (
        <p className="form-description">
          Configure the provider key first, or enter the model ID manually.
        </p>
      )}
      {query.isError && (
        <FormMessage error="Local model catalog is unavailable. Manual model entry is still available." />
      )}
      {status === 'not_loaded' && <p className="form-description">No models discovered yet.</p>}
      {data?.error_code && (
        <FormMessage
          error={
            errors[data.error_code] ??
            'Could not discover models. You can still enter a model manually.'
          }
        />
      )}
      {refresh.isError && <FormMessage error={refresh.error.message} />}
      <div className="provider-actions">
        <button
          type="button"
          className="button secondary"
          disabled={busy || !canDiscover}
          onClick={() => refresh.mutate()}
        >
          <RefreshCw size={15} className={refresh.isPending ? 'spin' : ''} />
          {refresh.isPending
            ? 'Discovering…'
            : data?.fetched_at
              ? 'Refresh models'
              : 'Discover models'}
        </button>
        {data?.fetched_at && (
          <small className="form-description">
            {data.models.length} model IDs · {new Date(data.fetched_at).toLocaleString()}
          </small>
        )}
      </div>
      {data?.truncated && (
        <p className="form-description">
          The provider catalog exceeded the discovery limit. Enter another model ID manually if
          needed.
        </p>
      )}
      {data?.fetched_at && !data.models.length && (
        <p className="form-description">No usable model identifiers were returned.</p>
      )}
      {!!data?.models.length &&
        (onSelect ? (
          <Field
            label="Discovered models"
            help="Choose a model to fill the editable identifier. Listing does not prove compatibility with this agent."
          >
            <select
              value={selected && data.models.includes(selected) ? selected : ''}
              disabled={busy}
              onChange={(event) => {
                if (event.target.value) onSelect(event.target.value);
              }}
            >
              <option value="">Choose discovered model…</option>
              {data.models.map((model) => (
                <option key={model} value={model}>
                  {model}
                </option>
              ))}
            </select>
          </Field>
        ) : (
          <details className="model-catalog-list">
            <summary>
              Browse {data.models.length} model {data.models.length === 1 ? 'ID' : 'IDs'}
            </summary>
            <ul>
              {data.models.map((model) => (
                <li key={model}>
                  <code>{model}</code>
                </li>
              ))}
            </ul>
            <p className="form-description">
              This list does not establish inference compatibility or pricing.
            </p>
          </details>
        ))}
    </div>
  );
}
