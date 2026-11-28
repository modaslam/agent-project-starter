import {
  Component as ReactComponent,
  lazy,
  type ReactNode,
  Suspense,
  useId,
  useState,
} from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { type Component, parseStructuredResponse } from './structuredResponse';
import './AgentResponse.css';

function LocalForm({
  component,
  onDraft,
}: {
  component: Extract<Component, { type: 'form' }>;
  onDraft?: (draft: string) => void;
}) {
  const [values, setValues] = useState<string[]>(() => component.fields.map(() => ''));
  const id = useId();
  return (
    <form
      className="response-form"
      onSubmit={(event) => {
        event.preventDefault();
        onDraft?.(
          `Follow-up: ${component.title}\n${JSON.stringify(
            component.fields.map((field, index) => ({ label: field.label, value: values[index] })),
            null,
            2,
          )}`,
        );
      }}
    >
      {component.fields.map((field, index) => (
        <label key={field.label} htmlFor={`${id}-${index}`}>
          {field.label}
          {field.kind === 'select' ? (
            <select
              id={`${id}-${index}`}
              value={values[index]}
              disabled={!onDraft}
              required
              onChange={(event) => {
                setValues((previous) =>
                  previous.map((value, position) =>
                    position === index ? event.target.value : value,
                  ),
                );
              }}
            >
              <option value="">Choose an option</option>
              {field.options.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          ) : (
            <input
              id={`${id}-${index}`}
              value={values[index]}
              disabled={!onDraft}
              maxLength={500}
              onChange={(event) => {
                setValues((previous) =>
                  previous.map((value, position) =>
                    position === index ? event.target.value : value,
                  ),
                );
              }}
            />
          )}
        </label>
      ))}
      {onDraft && (
        <button type="submit" className="button secondary">
          Add to prompt
        </button>
      )}
      <small>
        {onDraft
          ? 'Review the draft and explicitly send or run it. Do not enter secrets. No request is made here.'
          : 'Read-only response.'}
      </small>
    </form>
  );
}

export function ResponseComponent({
  component,
  onDraft,
}: {
  component: Component;
  onDraft?: (draft: string) => void;
}) {
  return (
    <section className="response-block">
      <h4>{component.title}</h4>
      {component.type === 'text' && <p>{component.text}</p>}
      {component.type === 'card' && (
        <>
          <strong className="response-metric">{component.value}</strong>
          <p>{component.detail}</p>
        </>
      )}
      {component.type === 'table' && (
        <div className="response-table">
          <table>
            <thead>
              <tr>
                {component.columns.map((column, index) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: immutable ordered model output
                  <th scope="col" key={index}>
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {component.rows.map((row, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: immutable ordered model output
                <tr key={index}>
                  {row.map((cell, position) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: immutable ordered model output
                    <td key={position}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {component.type === 'chart' && (
        <div className="response-chart">
          {component.items.map((item, index) => {
            const max = Math.max(...component.items.map((entry) => Math.abs(entry.value))) || 1;
            return (
              // biome-ignore lint/suspicious/noArrayIndexKey: immutable ordered model output
              <div key={index} className="response-chart-row">
                <span>{item.label}</span>
                <strong>{String(item.value)}</strong>
                <div className="response-chart-track" aria-hidden="true">
                  <div
                    className={item.value < 0 ? 'negative' : ''}
                    style={{ width: `${(Math.abs(item.value) / max) * 50}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
      {component.type === 'form' && <LocalForm component={component} onDraft={onDraft} />}
    </section>
  );
}

const OpenUIResponse = lazy(async () => {
  // The pinned renderer auto-mounts developer tools in development; Studio
  // deliberately uses only the renderer and the official chat component library.
  Reflect.set(globalThis, Symbol.for('openui.devtools.autoMount'), true);
  return import('./OpenUIResponse').then((module) => ({ default: module.OpenUIResponse }));
});

class OpenUIBoundary extends ReactComponent<
  { response: string; children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidUpdate(previous: { response: string }) {
    if (previous.response !== this.props.response && this.state.failed)
      this.setState({ failed: false });
  }
  render() {
    return this.state.failed ? (
      <div>
        <p className="form-description">OpenUI renderer unavailable · showing original text</p>
        <pre className="playground-response">{this.props.response}</pre>
      </div>
    ) : (
      this.props.children
    );
  }
}

export function AgentResponse({
  response,
  format = 'markdown',
  onDraft,
  streaming = false,
}: {
  response: string;
  format?: 'markdown' | 'structured' | 'openui';
  onDraft?: (draft: string) => void;
  streaming?: boolean;
}) {
  if (format === 'openui')
    return (
      <OpenUIBoundary response={response}>
        <Suspense fallback={<p className="form-description">Loading OpenUI renderer…</p>}>
          <OpenUIResponse response={response} streaming={streaming} onDraft={onDraft} />
        </Suspense>
      </OpenUIBoundary>
    );
  if (format === 'structured') {
    const report = parseStructuredResponse(response);
    if (!report)
      return (
        <div>
          <p className="form-description">
            Structured response unavailable · showing original text
          </p>
          <pre className="playground-response">{response}</pre>
        </div>
      );
    return (
      <div className="structured-response">
        <h3>{report.title}</h3>
        <p>{report.summary}</p>
        {report.components.map((component, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: immutable ordered model output
          <ResponseComponent key={index} component={component} onDraft={onDraft} />
        ))}
        <details>
          <summary>Original response</summary>
          <pre className="playground-response">{response}</pre>
        </details>
      </div>
    );
  }
  return (
    <div className="chat-markdown">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          img: ({ alt }) => <span>[Image: {alt || 'external image'}]</span>,
          a: ({ href, children }) =>
            href ? (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ) : (
              <span>{children}</span>
            ),
        }}
      >
        {response}
      </Markdown>
    </div>
  );
}
