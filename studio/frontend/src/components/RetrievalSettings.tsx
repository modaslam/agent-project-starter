import { useState } from 'react';
import {
  saveRetrievalPreferences,
  type RetrievalPreferences,
  type RetrievalSettings,
} from '../api/client';
import { Field, FormMessage } from './forms';

type SearchMode = NonNullable<RetrievalSettings['default_mode']>;
export const defaultRetrievalSettings: Required<RetrievalSettings> = {
  default_mode: 'lexical',
  limit: 8,
  semantic_weight: 70,
};

export function RetrievalLimits({
  limit,
  semanticWeight,
  disabled,
  onLimit,
  onWeight,
  editingDefaults = false,
}: {
  limit: number;
  semanticWeight?: number;
  disabled: boolean;
  onLimit: (limit: number) => void;
  onWeight: (weight: number) => void;
  editingDefaults?: boolean;
}) {
  return (
    <>
      <Field label={editingDefaults ? 'Default maximum excerpts' : 'Maximum excerpts'}>
        <select
          value={limit}
          disabled={disabled}
          onChange={(event) => onLimit(Number(event.target.value))}
        >
          {Array.from({ length: 8 }, (_, index) => index + 1).map((count) => (
            <option key={count}>{count}</option>
          ))}
        </select>
      </Field>
      {semanticWeight !== undefined && (
        <Field
          label={editingDefaults ? 'Default hybrid semantic weight' : 'Hybrid semantic weight'}
          help={`${semanticWeight}% semantic similarity · ${100 - semanticWeight}% keyword matches`}
        >
          <input
            type="range"
            min={0}
            max={100}
            value={semanticWeight}
            disabled={disabled}
            onChange={(event) => onWeight(event.target.valueAsNumber)}
          />
        </Field>
      )}
    </>
  );
}

export function RetrievalSettingsEditor({
  name,
  preferences,
  disabled,
  onSaved,
  refresh,
}: {
  name: string;
  preferences: RetrievalPreferences;
  disabled: boolean;
  onSaved: (preferences: RetrievalPreferences) => void;
  refresh: () => Promise<unknown>;
}) {
  const [draft, setDraft] = useState<RetrievalPreferences>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ error?: string; success?: string }>({});
  const settings = { ...defaultRetrievalSettings, ...(draft ?? preferences).settings };
  const stale = !!draft && draft.revision !== preferences.revision;
  function update(patch: Partial<RetrievalSettings>) {
    setMessage({});
    setDraft({ revision: (draft ?? preferences).revision, settings: { ...settings, ...patch } });
  }
  return (
    <details>
      <summary>Retrieval defaults</summary>
      <form
        className="playground-form"
        onSubmit={async (event) => {
          event.preventDefault();
          if (!draft || stale || busy || disabled) return;
          setBusy(true);
          setMessage({});
          try {
            onSaved(await saveRetrievalPreferences(name, draft));
            setDraft(undefined);
            setMessage({ success: 'Retrieval defaults saved.' });
          } catch (cause) {
            setMessage({
              error: cause instanceof Error ? cause.message : 'Could not save retrieval defaults.',
            });
            await refresh();
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Default search mode">
          <select
            value={settings.default_mode}
            disabled={busy || disabled || stale}
            onChange={(event) => update({ default_mode: event.target.value as SearchMode })}
          >
            <option value="lexical">Keyword</option>
            <option value="semantic">Semantic (local corpus)</option>
            <option value="hybrid">Hybrid</option>
          </select>
        </Field>
        <RetrievalLimits
          editingDefaults
          limit={settings.limit}
          semanticWeight={settings.semantic_weight}
          disabled={busy || disabled || stale}
          onLimit={(limit) => update({ limit })}
          onWeight={(semantic_weight) => update({ semantic_weight })}
        />
        <FormMessage
          {...message}
          error={
            stale
              ? 'Retrieval defaults changed. Discard this draft to edit the latest settings.'
              : message.error
          }
        />
        <div className="provider-actions">
          <button
            type="submit"
            className="button primary"
            disabled={busy || disabled || !draft || stale}
          >
            Save retrieval defaults
          </button>
          {draft && (
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => {
                setDraft(undefined);
                setMessage({});
              }}
            >
              Discard settings draft
            </button>
          )}
        </div>
      </form>
    </details>
  );
}
