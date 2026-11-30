# Add an individual agent without editing the loop

The configurable agent_definition selects a registered AgentDefinition. It is distinct from agent, which is a caller-supplied storage namespace. Defaults remain the diagnostics example. A text-assistant definition demonstrates a different prompt and an empty tool registry.

```sh
.venv/bin/python -m runtime --agent-definition text-assistant --provider openai --model YOUR_MODEL_ID "Explain this concept."
```

This command requires OPENAI_API_KEY; use --provider claude with ANTHROPIC_API_KEY for Claude. Choose your own supported model ID. The text assistant has no scripted demo, so selecting it with --provider demo fails explicitly. Windows uses `.\.venv\Scripts\python.exe`.

## The extension contract

[AgentDefinition](../runtime/definitions.py) supplies a name, version, default project-relative instruction file, ToolRegistry, and optional scripted demo factory. The CLI passes the selected schemas and dispatcher into the existing provider-neutral loop. [init](INITIALIZE.md) can now create data-only declarations for registered toolsets; Python registration is still available for custom application code. Do not add domain branches to agent.py.

1. Add project instructions and application-specific tool code under runtime/agents/ (or your chosen application package).
2. Define one Tool per operation in [tools.py](../runtime/tools.py)'s format: name, description, input schema, independent argument validator, and executable handler.
3. The validator accepts an unknown object and returns a normalized argument dictionary or raises InvalidArguments. The handler returns a dictionary containing a boolean ok field. Unknown tools and invalid arguments never reach the handler.
4. Construct a ToolRegistry and explicitly register the AgentDefinition in definitions.py. Import your module there. Configuration selects names and validated data-only declarations; it does not import arbitrary code or execute hooks from JSON.
5. Select it through JSON agent_definition, AGENT_AGENT_DEFINITION, or --agent-definition. An explicit instructions_file overrides that definition's default; null selects the registered default.
6. Add argument, authorization, failure, and behavioral tests. Run quality and regression gates. Bump the definition version when its contract changes.

Minimal registry/definition shape for a no-tool assistant:

```python
from runtime.definitions import AgentDefinition, register
from runtime.tools import ToolRegistry

register(
    AgentDefinition(
        name="my-agent",
        version="1",
        instructions_file="runtime/agents/my-agent.md",
        tools=ToolRegistry(()),
    )
)
```

Put that registration into a trusted module imported by definitions.py, or add it directly to definitions.py using its existing imports. A separately executed snippet does not register an agent in a later CLI process. The given prompt file must exist before execution.

## Recovery and permissions

A tool is eligible for explicit read-only replay only when application code marks BOTH read_only and idempotent. These declarations must reflect actual audited behavior; they do not enforce authorization or magically make an operation safe. Replay also requires the caller's recover_read_only opt-in. Write tools remain excluded by default and need domain-specific authorization, idempotency, and reconciliation.

Tool schemas are defensively copied for provider requests; argument callbacks remain the independent execution boundary. The registry is intentionally small and does not pretend to validate arbitrary JSON Schemas automatically. Registry registration must be unique. Live endpoints, credentials, and identity authorization remain application responsibilities.

## Session compatibility

Session bindings now include definition name/version, registered schemas, and replay policy. Existing stored sessions from the pre-definition runtime generally require a NEW session ID after this upgrade. Old records can still be inspected/deleted; there is no automatic history migration. Do not delete your whole state database just to start a new session.

## Data-only generated agents

Unknown names may resolve to runtime/agents/NAME/definition.json. Required fields are name, version, instructions_file, toolset, and knowledge_file. An optional `tools` list selects registered tools by `toolset/tool_name`, including across toolsets. An empty list selects zero tools. Omitting the list selects the full named toolset. Tool names must be unique within a selection because providers dispatch by name. File paths stay within the project. Built-in Python definitions take precedence. Trusted Python registers toolsets with `register_toolset` and supplies executable handlers. Custom selections use the scripted text demo. See [initialization](INITIALIZE.md).

`web-reading/read_webpage` reads text from one public HTTPS webpage. Attaching it to an agent allows outbound URL requests during tool-enabled CLI runs. Treat the returned text as untrusted evidence. See [reader limits and the Studio preview workflow](../studio/README.md#reuse-skills-and-read-public-webpages).
