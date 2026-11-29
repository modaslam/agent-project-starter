import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Database, RefreshCw, Search } from 'lucide-react';
import { useState } from 'react';
import {
  changeKnowledgeIndex,
  getKnowledgeIndex,
  previewKnowledgeIndex,
  retrieveKnowledge,
  searchKnowledge,
  type KnowledgeHit,
  type KnowledgeIndexPreview,
  type RetrievalHit,
  type RetrievalMode,
} from '../api/client';
import { Field, FormMessage } from './forms';
import {
  defaultRetrievalSettings,
  RetrievalLimits,
  RetrievalSettingsEditor,
} from './RetrievalSettings';
import { Badge } from './ui';

export function useKnowledgeIndex(name: string) {
  return useQuery({
    queryKey: ['knowledge-index', name],
    queryFn: ({ signal }) => getKnowledgeIndex(name, signal),
    staleTime: 0,
    retry: false,
  });
}

export function KnowledgeIndexPanel({ name, disabled }: { name: string; disabled: boolean }) {
  const client = useQueryClient();
  const query = useKnowledgeIndex(name);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [preview, setPreview] = useState<KnowledgeIndexPreview>();
  const [chunkSize, setChunkSize] = useState<string>();
  const [chunkOverlap, setChunkOverlap] = useState<string>();
  const [error, setError] = useState<string>();
  const previewCurrent = preview && preview.revision === query.data?.revision;
  const active = query.data?.chunking ?? { size: 1000, overlap: 200 };
  const size = Number(chunkSize ?? active.size);
  const overlap = Number(chunkOverlap ?? active.overlap);
  const validChunking =
    chunkSize !== '' &&
    chunkOverlap !== '' &&
    Number.isInteger(size) &&
    Number.isInteger(overlap) &&
    size >= 400 &&
    size <= 2000 &&
    overlap >= 0 &&
    overlap <= 400 &&
    size - overlap >= 400;

  async function review() {
    if (busy || disabled || !validChunking) return;
    setBusy(true);
    setError(undefined);
    setPreview(undefined);
    try {
      setPreview(await previewKnowledgeIndex(name, { size, overlap }));
      await query.refetch();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not preview chunks.');
    } finally {
      setBusy(false);
    }
  }

  async function change(action: 'rebuild' | 'clear') {
    if (!query.data || busy || disabled) return;
    const revision =
      action === 'rebuild' ? (previewCurrent ? preview.revision : null) : query.data.revision;
    if (!revision) return;
    setBusy(true);
    setError(undefined);
    try {
      await client.cancelQueries({ queryKey: ['knowledge-index', name] });
      client.setQueryData(
        ['knowledge-index', name],
        action === 'rebuild' && preview
          ? await changeKnowledgeIndex(name, revision, action, {
              chunking: preview.chunking,
              preview_token: preview.preview_token,
            })
          : await changeKnowledgeIndex(name, revision, action),
      );
      setConfirm(false);
      setPreview(undefined);
      setChunkSize(undefined);
      setChunkOverlap(undefined);
    } catch (cause) {
      setPreview(undefined);
      setError(cause instanceof Error ? cause.message : 'Index operation failed.');
      void query.refetch();
    } finally {
      setBusy(false);
    }
  }
  const index = query.data;
  return (
    <section className="card playground-card">
      <div className="playground-heading">
        <h2>Local vector index</h2>
        <Badge
          tone={
            index?.status === 'ready'
              ? 'green'
              : index?.status === 'stale' || index?.status === 'invalid'
                ? 'amber'
                : 'neutral'
          }
        >
          {index?.status ?? 'Checking'}
        </Badge>
      </div>
      <p className="form-description">
        Build a private, corpus-context vector index for this agent. It learns related words from
        your local notes; no external embedding model or API is used. Rebuild after editing notes.
      </p>
      {index && (
        <div className="playground-limits">
          <div>
            <small>Indexed documents</small>
            <strong>{index.document_count}</strong>
          </div>
          <div>
            <small>Chunks</small>
            <strong>{index.chunk_count}</strong>
          </div>
          <div>
            <small>Dimensions</small>
            <strong>{index.dimensions}</strong>
          </div>
        </div>
      )}
      {index?.indexed_at && (
        <p className="form-description">
          Last indexed: {new Date(index.indexed_at).toLocaleString()}
        </p>
      )}
      {index && (
        <RetrievalSettingsEditor
          name={name}
          preferences={
            index.retrieval_preferences ?? { revision: null, settings: defaultRetrievalSettings }
          }
          disabled={disabled || busy}
          refresh={query.refetch}
          onSaved={(preferences) => {
            client.setQueryData(['knowledge-index', name], (current: typeof index | undefined) => ({
              ...(current ?? index),
              retrieval_preferences: preferences,
            }));
            void client.invalidateQueries({ queryKey: ['knowledge-index', name] });
          }}
        />
      )}
      {query.isError && (
        <FormMessage error="Local index unavailable. Keyword search still works." />
      )}
      {index && (
        <div className="playground-form">
          <h3>Chunking</h3>
          <p className="form-description">
            Active: {active.size} characters with {active.overlap} overlap. Changes take effect when
            you approve a rebuild.
          </p>
          <Field label="Chunk size" help="400–2,000 characters">
            <input
              type="number"
              min={400}
              max={2000}
              step={1}
              value={chunkSize ?? active.size}
              disabled={busy || disabled}
              onChange={(event) => {
                setChunkSize(event.target.value);
                setPreview(undefined);
              }}
            />
          </Field>
          <Field
            label="Chunk overlap"
            help="0–400 characters. Chunk starts must be at least 400 characters apart."
          >
            <input
              type="number"
              min={0}
              max={400}
              step={1}
              value={chunkOverlap ?? active.overlap}
              disabled={busy || disabled}
              onChange={(event) => {
                setChunkOverlap(event.target.value);
                setPreview(undefined);
              }}
            />
          </Field>
          {!validChunking && (
            <FormMessage error="Enter whole numbers in range and leave at least 400 characters between chunk starts." />
          )}
        </div>
      )}
      <div className="provider-actions">
        <button
          type="button"
          className="button primary"
          disabled={disabled || busy || !index || query.isFetching || !validChunking}
          onClick={() => void review()}
        >
          <Database size={15} /> Preview chunks
        </button>
        <button
          type="button"
          className="button secondary"
          disabled={disabled || busy || !index || index.status === 'missing'}
          onClick={() => setConfirm(true)}
        >
          Clear index
        </button>
        <button
          type="button"
          className="button secondary"
          disabled={busy || query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={15} /> Refresh index
        </button>
      </div>
      {preview && (
        <section aria-label="Index preview" className="playground-form">
          <p className="form-description">
            {preview.chunks.length} chunks at {preview.chunking.size} characters with{' '}
            {preview.chunking.overlap} overlap. Expand a chunk to read it.
          </p>
          {!previewCurrent && (
            <FormMessage error="Documents changed. Preview the chunks again before indexing." />
          )}
          {preview.chunks.map((chunk) => (
            <details key={`${chunk.id}:${chunk.offset}`}>
              <summary>
                {chunk.title} · {chunk.source} · Character {chunk.offset + 1}
              </summary>
              <pre className="playground-response">{chunk.text}</pre>
            </details>
          ))}
          <div className="provider-actions">
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => setPreview(undefined)}
            >
              Close preview
            </button>
            <button
              type="button"
              className="button primary"
              disabled={disabled || busy || !previewCurrent || query.isFetching || query.isError}
              onClick={() => void change('rebuild')}
            >
              {index?.status === 'missing'
                ? 'Approve and build index'
                : 'Approve and rebuild index'}
            </button>
          </div>
        </section>
      )}
      {confirm && (
        <div className="form-message form-warning">
          Clear the vector index and restore the default chunk size and overlap? Your original notes
          remain.
          <div className="provider-actions">
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => setConfirm(false)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="button primary"
              disabled={disabled || busy}
              onClick={() => void change('clear')}
            >
              Confirm clear index
            </button>
          </div>
        </div>
      )}
      <FormMessage error={error} />
    </section>
  );
}

export function RetrievalPreview({
  name,
  disabled,
  queryLabel = 'Search terms',
  useLabel,
  onUse,
}: {
  name: string;
  disabled: boolean;
  queryLabel?: string;
  useLabel: string;
  onUse: (hit: KnowledgeHit) => void;
}) {
  const index = useKnowledgeIndex(name);
  const [query, setQuery] = useState('');
  const [modeOverride, setMode] = useState<'lexical' | RetrievalMode>();
  const [limitOverride, setLimit] = useState<number>();
  const [weightOverride, setWeight] = useState<number>();
  const [collection, setCollection] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [hits, setHits] = useState<(KnowledgeHit | RetrievalHit)[]>();
  const ready = index.data?.status === 'ready';
  const settings = { ...defaultRetrievalSettings, ...index.data?.retrieval_preferences?.settings };
  const preferredMode = modeOverride ?? settings.default_mode;
  const mode = ready ? preferredMode : 'lexical';
  const collections = index.data?.collections ?? [];
  async function search() {
    if (!query.trim() || busy || disabled || (mode !== 'lexical' && !ready)) return;
    setBusy(true);
    setError(undefined);
    setHits(undefined);
    try {
      setHits(
        mode === 'lexical'
          ? await searchKnowledge(name, query, collection || undefined, limitOverride)
          : await retrieveKnowledge(name, query, mode, collection || undefined, {
              limit: limitOverride,
              semantic_weight: mode === 'hybrid' ? weightOverride : undefined,
            }),
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Search failed.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="playground-form">
      {(collections.length > 0 || collection) && (
        <Field label="Search collection">
          <select
            value={collection}
            disabled={busy || disabled}
            onChange={(event) => {
              setCollection(event.target.value);
              setHits(undefined);
              setError(undefined);
            }}
          >
            <option value="">All documents</option>
            {collection && !collections.includes(collection) && (
              <option value={collection}>{collection} (unavailable)</option>
            )}
            {collections.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </Field>
      )}
      <Field label="Search mode">
        <select
          value={mode}
          disabled={busy || disabled}
          onChange={(event) => {
            setMode(event.target.value as typeof mode);
            setHits(undefined);
          }}
        >
          <option value="lexical">Keyword</option>
          <option value="semantic" disabled={!ready}>
            Semantic (local corpus)
          </option>
          <option value="hybrid" disabled={!ready}>
            Hybrid
          </option>
        </select>
      </Field>
      <RetrievalLimits
        limit={limitOverride ?? settings.limit}
        semanticWeight={
          mode === 'hybrid' ? (weightOverride ?? settings.semantic_weight) : undefined
        }
        disabled={busy || disabled}
        onLimit={(limit) => {
          setLimit(limit);
          setHits(undefined);
        }}
        onWeight={(weight) => {
          setWeight(weight);
          setHits(undefined);
        }}
      />
      {(modeOverride !== undefined ||
        limitOverride !== undefined ||
        weightOverride !== undefined) && (
        <button
          type="button"
          className="button secondary"
          disabled={busy || disabled}
          onClick={() => {
            setMode(undefined);
            setLimit(undefined);
            setWeight(undefined);
            setHits(undefined);
          }}
        >
          Use saved retrieval defaults
        </button>
      )}
      {!ready && (
        <p className="form-description">
          {preferredMode !== 'lexical'
            ? 'Using keyword search until the vector index is ready.'
            : 'Build or rebuild the vector index in Knowledge to enable semantic and hybrid search.'}
        </p>
      )}
      <Field label={queryLabel}>
        <input
          value={query}
          maxLength={500}
          disabled={busy || disabled}
          onChange={(event) => {
            setQuery(event.target.value);
            setHits(undefined);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              void search();
            }
          }}
          placeholder="e.g. product warranty"
        />
      </Field>
      <button
        type="button"
        className="button primary"
        disabled={busy || disabled || !query.trim() || (mode !== 'lexical' && !ready)}
        onClick={() => void search()}
      >
        <Search size={15} /> Search
      </button>
      <FormMessage error={error} />
      {hits &&
        (hits.length ? (
          hits.map((hit) => (
            <article key={hit.id} className="knowledge-hit">
              <h3>{hit.title}</h3>
              <small>
                Source: {hit.source} · {hit.matched_terms} matching terms
                {hit.collection_name ? ` · ${hit.collection_name}` : ''}
                {'score' in hit
                  ? ` · Character ${hit.offset + 1} · similarity ${Math.round(hit.similarity * 100)}% · rank ${hit.score.toFixed(2)}`
                  : ''}
              </small>
              <pre className="playground-response">{hit.excerpt}</pre>
              <button
                type="button"
                className="button secondary"
                disabled={busy || disabled}
                onClick={() => onUse(hit)}
              >
                {useLabel}
              </button>
            </article>
          ))
        ) : (
          <p>No matching excerpts found.</p>
        ))}
    </div>
  );
}
