import { useMutation } from '@tanstack/react-query';
import { Globe } from 'lucide-react';
import { useState } from 'react';
import { previewWebPage, type WebPagePreview as Page } from '../api/client';
import { Field, FormMessage } from './forms';

export function WebPagePreview({
  disabled,
  onUse,
}: {
  disabled: boolean;
  onUse: (page: Page) => string | undefined;
}) {
  const [url, setUrl] = useState('');
  const [error, setError] = useState<string>();
  const read = useMutation({ mutationFn: previewWebPage });
  const page = read.data;
  return (
    <details className="card playground-card resource-disclosure">
      <summary>Read a webpage</summary>
      <Field
        label="Public HTTPS URL"
        help="Preview text from a single page before adding it to your prompt."
      >
        <input
          type="text"
          inputMode="url"
          maxLength={2048}
          placeholder="https://example.com/page"
          value={url}
          disabled={disabled || read.isPending}
          onChange={(event) => {
            setUrl(event.target.value);
            setError(undefined);
            read.reset();
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              if (!disabled && !read.isPending && url.trim()) read.mutate(url.trim());
            }
          }}
        />
      </Field>
      <button
        type="button"
        className="button secondary"
        disabled={disabled || read.isPending || !url.trim()}
        onClick={() => read.mutate(url.trim())}
      >
        <Globe size={16} /> {read.isPending ? 'Reading page…' : 'Read page'}
      </button>
      <FormMessage error={read.error?.message ?? error} />
      {page && (
        <div className="playground-form">
          {page.title && <strong>{page.title}</strong>}
          <pre className="playground-response">{page.text}</pre>
          {page.truncated && (
            <p className="form-description">Only the beginning of the page is shown.</p>
          )}
          <button
            type="button"
            className="button secondary"
            disabled={disabled}
            onClick={() => setError(onUse(page))}
          >
            Add page text to prompt
          </button>
        </div>
      )}
    </details>
  );
}
