import { useMutation } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { discoverLocalModels } from '../api/client';
import { Field, FormMessage } from './forms';

export function OllamaModelPicker({
  selected,
  onSelect,
}: {
  selected?: string | null;
  onSelect: (model: string) => void;
}) {
  const discovery = useMutation({ mutationFn: discoverLocalModels });
  const models = discovery.data?.models ?? [];
  return (
    <div className="model-catalog">
      <p className="form-description">
        Select an installed Ollama model or enter its identifier. Ollama must run with cloud
        features disabled.
      </p>
      <div className="provider-actions">
        <button
          type="button"
          className="button secondary"
          disabled={discovery.isPending}
          onClick={() => discovery.mutate()}
        >
          <RefreshCw size={15} /> {discovery.isPending ? 'Discovering…' : 'Discover local models'}
        </button>
      </div>
      {discovery.isError && <FormMessage error={discovery.error.message} />}
      {discovery.isSuccess && !models.length && (
        <p className="form-description">No local models found in Ollama.</p>
      )}
      {discovery.data?.truncated && (
        <p className="form-description">Showing the first 200 installed models.</p>
      )}
      {models.length > 0 && (
        <Field label="Installed Ollama model">
          <select
            value={selected && models.includes(selected) ? selected : ''}
            onChange={(event) => onSelect(event.target.value)}
          >
            <option value="" disabled>
              Choose an installed model
            </option>
            {models.map((model) => (
              <option key={model} value={model}>
                {model}
              </option>
            ))}
          </select>
        </Field>
      )}
    </div>
  );
}
