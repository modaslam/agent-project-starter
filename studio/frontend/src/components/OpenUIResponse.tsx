import { createLibrary, defineComponent, Renderer } from '@openuidev/react-lang';
import { createContext, useContext, useId, useState } from 'react';
import { z } from 'zod/v4';
import { AgentResponse, ResponseComponent } from './AgentResponse';
import { validateOpenUI } from './openuiProgram';
import './OpenUIResponse.css';

const DraftContext = createContext<((draft: string) => void) | undefined>(undefined);
const label = z.string().min(1).max(120);
const text = z.string().max(2000);
const Section = defineComponent({
  name: 'Section',
  description: 'Plain text report section',
  props: z.object({ title: label, text }),
  component: ({ props }) => <ResponseComponent component={{ type: 'text', ...props }} />,
});
const Metric = defineComponent({
  name: 'Metric',
  description: 'Metric card',
  props: z.object({ title: label, value: text, detail: text }),
  component: ({ props }) => <ResponseComponent component={{ type: 'card', ...props }} />,
});
const Table = defineComponent({
  name: 'Table',
  description: 'Text table',
  props: z.object({
    title: label,
    columns: z.array(label).min(1).max(8),
    rows: z.array(z.array(text).max(8)).max(50),
  }),
  component: ({ props }) => <ResponseComponent component={{ type: 'table', ...props }} />,
});
const Chart = defineComponent({
  name: 'Chart',
  description: 'Signed horizontal bar chart',
  props: z.object({
    title: label,
    labels: z.array(label).min(1).max(20),
    values: z.array(z.number().min(-1e12).max(1e12)).min(1).max(20),
  }),
  component: ({ props }) => (
    <ResponseComponent
      component={{
        type: 'chart',
        title: props.title,
        items: props.labels.map((label, index) => ({ label, value: props.values[index] ?? 0 })),
      }}
    />
  ),
});
const FollowUp = defineComponent({
  name: 'FollowUp',
  description: 'Local draft-only follow-up form',
  props: z.object({
    title: label,
    labels: z.array(label).min(1).max(8),
    optionsPerField: z.array(z.array(label).max(12)).max(8),
  }),
  component: ({ props }) => {
    const onDraft = useContext(DraftContext);
    return (
      <ResponseComponent
        component={{
          type: 'form',
          title: props.title,
          fields: props.labels.map((label, index) => {
            const options = props.optionsPerField[index] ?? [];
            return { label, kind: options.length ? 'select' : 'text', options };
          }),
        }}
        onDraft={onDraft}
      />
    );
  },
});
const List = defineComponent({
  name: 'List',
  description: 'Bulleted list',
  props: z.object({ title: label, items: z.array(text).min(1).max(20) }),
  component: ({ props }) => (
    <section className="response-block">
      <h4>{props.title}</h4>
      <ul>
        {props.items.map((item, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: immutable ordered generated list
          <li key={index}>{item}</li>
        ))}
      </ul>
    </section>
  ),
});
const Callout = defineComponent({
  name: 'Callout',
  description: 'Highlighted information, success or warning',
  props: z.object({ title: label, text, tone: z.enum(['info', 'success', 'warning']) }),
  component: ({ props }) => (
    <section className={`response-block openui-callout openui-${props.tone}`}>
      <h4>{props.title}</h4>
      <p>{props.text}</p>
    </section>
  ),
});
const Progress = defineComponent({
  name: 'Progress',
  description: 'Illustrative percentage progress',
  props: z.object({ title: label, value: z.number().min(0).max(100), detail: text }),
  component: ({ props }) => (
    <section className="response-block">
      <h4>{props.title}</h4>
      <div className="openui-progress">
        <progress value={props.value} max={100} aria-label={props.title} />
        <strong>{props.value}%</strong>
      </div>
      <p>{props.detail}</p>
    </section>
  ),
});
const Checklist = defineComponent({
  name: 'Checklist',
  description: 'Local checklist with an optional draft action',
  props: z.object({ title: label, items: z.array(text).min(1).max(20) }),
  component: ({ props }) => {
    const id = useId();
    const onDraft = useContext(DraftContext);
    const [checked, setChecked] = useState<string[]>([]);
    return (
      <section className="response-block">
        <h4>{props.title}</h4>
        <div className="openui-checklist">
          {props.items.map((item, index) => (
            <label key={item} htmlFor={`${id}-${index}`}>
              <input
                id={`${id}-${index}`}
                type="checkbox"
                disabled={!onDraft}
                checked={checked.includes(item)}
                onChange={(event) =>
                  setChecked((previous) =>
                    event.target.checked
                      ? [...previous, item]
                      : previous.filter((value) => value !== item),
                  )
                }
              />
              {item}
            </label>
          ))}
        </div>
        {onDraft && (
          <button
            type="button"
            className="button secondary"
            onClick={() =>
              onDraft(
                `Checklist: ${props.title}\n${JSON.stringify(
                  props.items.map((item) => ({ item, checked: checked.includes(item) })),
                  null,
                  2,
                )}`,
              )
            }
          >
            Add checklist to prompt
          </button>
        )}
      </section>
    );
  },
});
const leafSchema = z.union([
  Section.ref,
  Metric.ref,
  Table.ref,
  Chart.ref,
  FollowUp.ref,
  List.ref,
  Callout.ref,
  Progress.ref,
  Checklist.ref,
]);
const Group = defineComponent({
  name: 'Group',
  description: 'Expandable group of blocks',
  props: z.object({ title: label, blocks: z.array(leafSchema).max(8) }),
  component: ({ props, renderNode }) => (
    <details className="response-block openui-group" open>
      <summary>{props.title}</summary>
      <div className="structured-response">{renderNode(props.blocks)}</div>
    </details>
  ),
});
const Grid = defineComponent({
  name: 'Grid',
  description: 'Responsive grid of blocks',
  props: z.object({ title: label, blocks: z.array(leafSchema).max(8) }),
  component: ({ props, renderNode }) => (
    <section className="openui-layout">
      <h4>{props.title}</h4>
      <div className="openui-grid">{renderNode(props.blocks)}</div>
    </section>
  ),
});
const Tabs = defineComponent({
  name: 'Tabs',
  description: 'Local switchable views',
  props: z.object({
    title: label,
    labels: z.array(label).max(8),
    blocks: z.array(leafSchema).max(8),
  }),
  component: ({ props, renderNode }) => {
    const [selected, setSelected] = useState(0);
    const index = Math.min(selected, Math.max(0, props.blocks.length - 1));
    return (
      <section className="response-block openui-tabs">
        <h4>{props.title}</h4>
        <div className="openui-tab-buttons">
          {props.labels.map((name, position) => (
            <button
              type="button"
              key={name}
              className="button secondary"
              aria-pressed={position === index}
              onClick={() => setSelected(position)}
            >
              {name}
            </button>
          ))}
        </div>
        {props.blocks[index] && renderNode(props.blocks[index])}
      </section>
    );
  },
});
const Report = defineComponent({
  name: 'Report',
  description: 'Report containing approved components',
  props: z.object({
    title: label,
    summary: text,
    blocks: z
      .array(
        z.union([
          Section.ref,
          Metric.ref,
          Table.ref,
          Chart.ref,
          FollowUp.ref,
          List.ref,
          Callout.ref,
          Progress.ref,
          Checklist.ref,
          Group.ref,
          Grid.ref,
          Tabs.ref,
        ]),
      )
      .max(12),
  }),
  component: ({ props, renderNode }) => (
    <div className="structured-response">
      <h3>{props.title}</h3>
      <p>{props.summary}</p>
      {renderNode(props.blocks)}
    </div>
  ),
});
const library = createLibrary({
  root: 'Report',
  components: [
    Report,
    Section,
    Metric,
    Table,
    Chart,
    FollowUp,
    List,
    Callout,
    Progress,
    Checklist,
    Group,
    Grid,
    Tabs,
  ],
});

export function OpenUIResponse({
  response,
  streaming = false,
  onDraft,
}: {
  response: string;
  streaming?: boolean;
  onDraft?: (draft: string) => void;
}) {
  const program = validateOpenUI(response, streaming);
  const [failedProgram, setFailedProgram] = useState<string>();
  if (!program && !streaming && !/^\s*(?:root\s*=|c(?:[1-9]|1[0-2])\s*=|```)/.test(response))
    return (
      <div>
        <p className="form-description">OpenUI response unavailable · showing Markdown</p>
        <AgentResponse response={response} format="markdown" />
      </div>
    );
  if (!program || failedProgram === program)
    return (
      <div>
        <p className="form-description">
          {streaming
            ? 'Receiving OpenUI response…'
            : 'OpenUI response unavailable · showing original text'}
        </p>
        <pre className="playground-response">{response}</pre>
      </div>
    );
  return (
    <DraftContext.Provider value={streaming ? undefined : onDraft}>
      <Renderer
        library={library}
        response={program}
        isStreaming={streaming}
        toolProvider={null}
        publishObservability={false}
        onError={(errors) => {
          if (errors.some((error) => error.severity !== 'warning')) setFailedProgram(program);
        }}
      />
      {!streaming && (
        <details>
          <summary>Original response</summary>
          <pre className="playground-response">{response}</pre>
        </details>
      )}
    </DraftContext.Provider>
  );
}
