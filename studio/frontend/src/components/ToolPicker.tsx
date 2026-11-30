import type { CreationOptions } from '../api/client';
import { Field } from './forms';

export function ToolPicker({
  options,
  toolset,
  tools,
  onChange,
}: {
  options: CreationOptions;
  toolset: string;
  tools: string[] | null;
  onChange: (toolset: string, tools: string[] | null) => void;
}) {
  const selected = new Set(tools ?? []);
  const registered = options.tools ?? [];
  const selectedNames = new Set(
    registered.filter((tool) => selected.has(tool.ref)).map((tool) => tool.name),
  );
  return (
    <div className="playground-form">
      <Field
        label="Toolset"
        help="Choose a preset, or customize which registered tools the agent can use in CLI runs."
      >
        <select value={toolset} onChange={(event) => onChange(event.target.value, null)}>
          {options.toolsets.map((preset) => (
            <option key={preset} value={preset}>
              {preset}
            </option>
          ))}
        </select>
      </Field>
      {registered.length > 0 && (
        <label className="tool-picker-choice">
          <input
            type="checkbox"
            checked={tools !== null}
            onChange={(event) =>
              onChange(
                toolset,
                event.target.checked
                  ? registered
                      .filter((tool) => tool.ref.startsWith(`${toolset}/`))
                      .map((tool) => tool.ref)
                  : null,
              )
            }
          />
          Customize tools
        </label>
      )}
      {tools !== null && (
        <fieldset className="tool-picker-list">
          <legend>Registered tools</legend>
          {registered.map((tool) => {
            const checked = selected.has(tool.ref);
            return (
              <label className="tool-picker-choice" key={tool.ref}>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={!checked && (selectedNames.has(tool.name) || tools.length >= 64)}
                  onChange={() =>
                    onChange(
                      toolset,
                      checked ? tools.filter((ref) => ref !== tool.ref) : [...tools, tool.ref],
                    )
                  }
                />
                <span>
                  <strong>{tool.name}</strong>
                  <small>
                    {tool.ref.split('/')[0]} · {tool.description}
                  </small>
                </span>
              </label>
            );
          })}
        </fieldset>
      )}
    </div>
  );
}
