import { Play, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { checkLocalModel, discoverLocalModels, runLocalModel } from '../api/client';
import { Field, FormMessage } from './forms';

export function LocalModelPlayground({ agentRunActive }: { agentRunActive: boolean }) {
  const [catalog, setCatalog] = useState<Awaited<ReturnType<typeof discoverLocalModels>>>();
  const [model, setModel] = useState('');
  const [digest, setDigest] = useState('');
  const [prompt, setPrompt] = useState('');
  const [answer, setAnswer] = useState('');
  const [metricsSaved, setMetricsSaved] = useState(true);
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState<'discover' | 'check' | 'run'>();

  async function discover() {
    setPending('discover');
    setDigest('');
    setAnswer('');
    setError(undefined);
    try {
      const next = await discoverLocalModels();
      setCatalog(next);
      setModel(next.models.includes(model) ? model : (next.models[0] ?? ''));
    } catch (cause) {
      setCatalog(undefined);
      setModel('');
      setError(cause instanceof Error ? cause.message : 'Could not discover local models.');
    } finally {
      setPending(undefined);
    }
  }

  async function check() {
    setPending('check');
    setDigest('');
    setAnswer('');
    setError(undefined);
    try {
      setDigest((await checkLocalModel(model)).digest);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not check the selected model.');
    } finally {
      setPending(undefined);
    }
  }

  async function run() {
    if (!digest || !prompt.trim() || pending || agentRunActive) return;
    setPending('run');
    setAnswer('');
    setMetricsSaved(true);
    setError(undefined);
    try {
      const result = await runLocalModel({ model, digest, prompt });
      setAnswer(result.response);
      setMetricsSaved(result.metrics_saved);
    } catch (cause) {
      setDigest('');
      setError(cause instanceof Error ? cause.message : 'Could not run the local model test.');
    } finally {
      setPending(undefined);
    }
  }

  return (
    <details className="card local-model-playground">
      <summary>Local model playground</summary>
      <div className="playground-card">
        <p className="form-description">
          Test an installed Ollama model. Start Ollama with cloud features disabled. The prompt and
          response are kept in this view.
        </p>
        <button
          type="button"
          className="button secondary"
          disabled={Boolean(pending)}
          onClick={() => void discover()}
        >
          <RefreshCw size={15} />{' '}
          {pending === 'discover' ? 'Discovering…' : 'Discover local models'}
        </button>
        {catalog?.models.length === 0 && <p>No local models found in Ollama.</p>}
        {catalog?.truncated && <p>Showing the first 200 installed models.</p>}
        {model && (
          <>
            <Field label="Local model">
              <select
                value={model}
                disabled={Boolean(pending)}
                onChange={(event) => {
                  setModel(event.target.value);
                  setDigest('');
                  setAnswer('');
                  setError(undefined);
                }}
              >
                {catalog?.models.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </Field>
            <button
              type="button"
              className="button secondary"
              disabled={Boolean(pending)}
              onClick={() => void check()}
            >
              {pending === 'check' ? 'Checking…' : 'Check model'}
            </button>
            {digest && <FormMessage success="Model is installed and supports text generation." />}
            <form
              className="playground-form"
              onSubmit={(event) => {
                event.preventDefault();
                void run();
              }}
            >
              <Field label="Local test prompt">
                <textarea
                  rows={4}
                  maxLength={8192}
                  value={prompt}
                  disabled={pending === 'run'}
                  onChange={(event) => {
                    setPrompt(event.target.value);
                    setAnswer('');
                  }}
                />
              </Field>
              <button
                type="submit"
                className="button primary"
                disabled={!digest || !prompt.trim() || Boolean(pending) || agentRunActive}
              >
                <Play size={15} /> {pending === 'run' ? 'Running local test…' : 'Run local test'}
              </button>
            </form>
          </>
        )}
        <FormMessage error={error} />
        {answer && (
          <>
            <h3>Local model response</h3>
            <pre className="playground-response">{answer}</pre>
            {!metricsSaved && (
              <p className="form-description">This run’s metrics could not be saved.</p>
            )}
          </>
        )}
      </div>
    </details>
  );
}
