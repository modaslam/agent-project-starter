# Initialize a project-specific agent

First create/clone your own repository from this template and complete the Python setup. Initialization creates an agent inside that repository; it does not create a GitHub repository, change Git remotes/history, or rewrite shared code.

macOS/Linux:

```sh
.venv/bin/python -m runtime init research-agent --purpose "Research supplied sources and produce a grounded summary."
.venv/bin/python -m runtime doctor --config runtime/agents/research-agent/config.json
.venv/bin/python -m runtime --config runtime/agents/research-agent/config.json "Describe the task."
```

Windows: replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`. The default no-tool demo is scripted and proves setup only; it does not research, interpret the prompt, or call a model. Choose a real provider/model and configure its API key explicitly for inference.

## Preview and options

```sh
.venv/bin/python -m runtime init research-agent --dry-run
.venv/bin/python -m runtime init research-agent --project my-project --user local-user --agent research-agent --session first --provider claude --model YOUR_MODEL_ID --purpose "Summarize reviewed evidence."
```

The model argument is an identifier, never an API key. An API configuration can be generated before credentials are available; doctor will report the missing key/model. No request is made during initialization.

Options include --root (existing starter root), --purpose, --project, --user, --agent, --session, --provider, --model, --store, --database, --toolset, --config-template, and --dry-run. Use --config-template PATH to supply other supported settings such as retention, context/output caps, logging, and metrics. Templates are validated with runtime settings; unknown fields, including credential fields, are rejected. Explicit initializer flags override the template. AGENT_* variables are ignored during generation so private shell settings are not accidentally copied. Normal runtime/doctor configuration still uses its documented environment precedence.

New scaffolds default to demo, no tools, no persistence, no memory, and no telemetry. A template can explicitly opt into other runtime features. Without a template, state/log/metric paths are scoped under .agent-state/NAME/. The initializer resets transient action/resume/fact inputs and selected memory IDs rather than copying them from another task. It does not copy API credentials from environment variables.

## Generated files

For research-agent:

| Path | Purpose |
| --- | --- |
| runtime/agents/research-agent/definition.json | Data-only declaration: name/version, registered toolset, prompt, and knowledge-profile path |
| runtime/agents/research-agent/instructions.md | Application instructions based on the supplied purpose |
| runtime/agents/research-agent/config.json | Editable, credential-free runtime settings and scope IDs |
| runtime/agents/research-agent/README.md | Local usage and extension notes |
| knowledge/projects/research-agent.md | Draft project profile with provenance fields |

Review generated content before committing, especially user-supplied purpose/owner values. Complete acceptance criteria, authorized sources/actions, application tests, and data policy. Link the reviewed profile from knowledge/index.md. Shared README, AGENTS.md, PROJECT_CONTEXT.md, root project profile, knowledge index, and Python registry files are not automatically rewritten or overwritten.

The knowledge-profile path helps developers and doctor locate the profile. It is not automatically sent to the API model. Curate relevant facts into the application instructions or provide them through an explicitly implemented retrieval tool; adding a Markdown file alone does not create retrieval or memory.

## Declaration discovery and tools

The runtime looks up explicit Python registrations first. Otherwise it reads the selected name's definition.json from the known runtime/agents/NAME/ directory. Only validated data fields and registered toolset names are accepted; module imports, commands, hooks, and arbitrary plugin paths are not supported in declarations.

Toolsets none and diagnostics are provided. none uses an empty registry and a no-model setup demo. diagnostics opts into the existing fictional read-only tool. Add real tools in trusted Python and explicitly call register_toolset in runtime/definitions.py (or from an imported trusted module). Then select that toolset name in the declaration. For more involved agents, the existing AgentDefinition Python registration remains supported. See [agent definitions](AGENT_DEFINITIONS.md).

Names use lowercase letters/numbers separated by single hyphens, at most 64 characters; Windows reserved names are rejected. Existing scaffold folders, generated files, and profile targets are never overwritten. There is no force option. Repeated initialization fails safely; edit the existing scaffold or choose another name.

The writer exclusively creates new files and attempts to remove its own partial files/directories on ordinary failures. This is best-effort rollback, not a filesystem transaction or crash/power-loss guarantee. Do not initialize and edit the same targets concurrently; inspect partial scaffolds after a hard interruption.

## CLI command placement

init and doctor must come immediately after `python -m runtime`. Putting a setup word in the runtime prompt position after options is rejected before execution. For a literal prompt consisting only of either word, use `python -m runtime -- doctor` (or `-- init`).
