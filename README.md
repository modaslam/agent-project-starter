# Agent Project Starter

**A local workspace for AI agents that asks before it spends your money.**

Agent Studio is a browser app that runs on your own computer. Use it to create agents, try them in a playground, hold conversations, hand work between roles, and review the results. It supports OpenAI, Claude, and local models through Ollama, and an offline demo works without an API key.

- **You approve paid requests and see the price first.** Studio sends a paid model request only after you approve it, and shows the most it can cost. In a conversation or collaboration you can instead allow five sends at a time, and revoke that whenever you like.
- **You can set a monthly limit.** Studio refuses a paid request whose maximum cost does not fit in what is left. The limit covers requests sent from Studio, not the command line.
- **Your work stays on your machine.** Studio needs no account and has no cloud storage. Conversations, notes, and run history are saved locally. When you use OpenAI or Claude, your prompt and the agent's instructions go to that provider.
- **Nothing is retried behind your back.** Studio marks an interrupted request as interrupted and leaves the decision to send again with you.
- **You review changes first.** Workspace imports show what they will add before anything is written, and earlier agent versions can be compared and restored.

Agents in Studio are text-only, and you run each step of a collaboration yourself. Studio is built for one person on one computer, not for hosting or unattended automation.

To try it, follow the [Studio guide](studio/README.md).

## What else is in this repository

- **A project starter.** Shared instructions, reusable skills, reviewed knowledge, and task handoffs for Codex, Claude Code, or another configured harness. Add your own application code, tools, and tests.
- **A command-line runtime.** A small agent loop for OpenAI, Claude, and Ollama, with optional tools. It **does not ask before each paid request**: running it with a paid provider sends requests straight away, within the limits you configure. See [runtime setup](runtime/README.md), including the controls needed before production use.

## Create your project

1. On the starter's GitHub page, select **Use this template → Create a new repository**. Give the new project its own name.
2. Clone the new repository and open its root folder in your editor. If you downloaded a ZIP, extract it and follow the Git instructions in [setup](docs/SETUP.md).
3. Follow [developer setup](docs/SETUP.md) to create a Python virtual environment, install the hash-locked tooling, and run the initial checks. Commands are provided for macOS, Linux, and Windows.
4. Fill in [knowledge/project.md](knowledge/project.md): your goal, stack, code locations, commands, owners, environments, and access boundaries. Keep unknown or unconfigured items explicit.
5. Start your chosen harness at the repository root. Ask it to inspect the current instructions and skills, then describe the project you want to build. Verify discovery using [native testing](docs/NATIVE_TESTING.md).
6. Add application code and tests using your chosen language/framework. Keep project instructions, knowledge, and the [context guide](PROJECT_CONTEXT.md) aligned with the actual implementation.

To publish this starter itself on GitHub, follow the [publication checklist](docs/GITHUB.md). Creating a repository from the template gives each project an independent history. Later changes to the starter do not automatically update existing projects.

## Initialize and diagnose

After cloning your own repository, generate an individual agent without editing the shared loop:

```sh
.venv/bin/python -m runtime init research-agent --purpose "Summarize supplied sources."
.venv/bin/python -m runtime doctor --config runtime/agents/research-agent/config.json
.venv/bin/python -m runtime --config runtime/agents/research-agent/config.json "Describe the task."
```

On Windows use `.\.venv\Scripts\python.exe`. The initial demo is scripted; no model is contacted. See [initializer](docs/INITIALIZE.md) for options, safe data-only declarations, and generated files, and [doctor](docs/DOCTOR.md) for local checks. Both are network-free; doctor is read-only by default. Complete the draft profile before configuring live use.

## Configure agent state and memory

The runtime defaults to no persistence. Select process-local memory or SQLite sessions through JSON, environment variables, or CLI flags. Optional facts require explicit saving and retrieval; there is no automatic transcript memorization. See [state and memory configuration](runtime/STATE.md). All scope IDs, paths, retention, and limits are project configuration.

## Optional logging and metrics

Opt into console/rotating JSONL logs and latest-run Prometheus-format metrics using the existing config/environment/CLI system. No paid service or extra dependency is required. See [observability configuration](runtime/OBSERVABILITY.md) for privacy, collection, and limitations.

## Define your agent

Select a named agent definition that supplies instructions and a tool registry. Keep domain tools under runtime/agents/ and the execution loop unchanged. See [agent definitions](docs/AGENT_DEFINITIONS.md). Safe provider error codes are described in [runtime errors](runtime/ERRORS.md).

## Work on a task

1. Create a branch and define the task's acceptance criteria.
2. Share the relevant project context with your harness and implement the change. Add or update a skill when a procedure becomes reusable.
3. Record verified facts in `knowledge/`, accepted design choices in `docs/decisions/`, and task progress in a filled-in copy of [work/handoff-template.md](work/handoff-template.md).
4. If skills changed, synchronize the generated Claude copies. Run the starter checks, [source-quality checks](docs/QUALITY.md), and your application's own checks. Exact commands are in [setup](docs/SETUP.md#daily-development).
5. Review the diff for unintended changes and sensitive data, commit, and push. Check the GitHub Actions results before merging.

Edit canonical skills in `.agents/skills/`. The `.claude/skills/` files are generated copies; synchronization detects conflicting edits. See [contributing](CONTRIBUTING.md) for skill, adapter, dependency, and evaluation changes.

The included `investigate-service` and `update-knowledge` skills are examples. To try the diagnostic example, ask: “Investigate payment-api using only the fictional fixtures in knowledge/examples/diagnostics.json. Do not contact a real service.” Adapt examples and their checks/evaluations together as your project evolves.

## Which guide should I read?

| Your goal | Guide |
| --- | --- |
| Set up or work on a project | [Developer setup and daily workflow](docs/SETUP.md) |
| Change skills, tooling, or adapters | [Contributing](CONTRIBUTING.md) |
| Understand the full structure | [Project context](PROJECT_CONTEXT.md) |
| Check harness compatibility | [Compatibility](docs/COMPATIBILITY.md) and [native testing](docs/NATIVE_TESTING.md) |
| Publish the starter on GitHub | [GitHub readiness](docs/GITHUB.md) |

## Continue in another conversation

Share [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) to explain the architecture, file map, commands, conventions, and verification snapshot. For ongoing work, also share a filled-in task handoff and the relevant current source files or repository. The guide supplies context; a new conversation still needs access to code it must inspect.

## Development quality checks

Python 3.11–3.15 is the configured tooling range. [requirements-dev.txt](requirements-dev.txt) pins development-only validation, formatting, linting, and type-checking tools, including their explicit transitive requirements. See [quality checks](docs/QUALITY.md). Its SHA-256 hashes allow pip to verify the selected distribution's bytes. Multiple platform/Python distributions are accepted; pip installs the one appropriate for the environment. No model SDK, model calls, or API keys are needed for offline checks.

## Map

| Path | Purpose | Loading |
| --- | --- | --- |
| `AGENTS.md` | Shared operating instructions and context map | Harness discovery; otherwise explicit load |
| `CLAUDE.md` | Imports shared instructions | Claude Code |
| `.agents/skills/*/SKILL.md` | Canonical reusable procedures | Codex discovery; others via adapters |
| `.claude/skills/` | Generated portable copies | Claude Code discovery |
| `knowledge/` | Reviewed facts, provenance, examples | Only when relevant |
| `docs/decisions/` | Accepted architecture decisions | On relevant changes |
| `work/` | Reviewable tasks and session handoffs | Explicitly selected task |
| `evals/` | Behavioral cases and human-scored run records | During evaluation |
| `runtime/` | Runtime contracts and release requirements | When building an API agent |
| `scripts/` | Offline synchronization and checks | Explicit execution |
| `tests/` | Maintenance-tool regression tests | `check` / CI |

## Boundaries

`SKILL.md` defines a procedure. It does not by itself create a running agent, authorize tools, or make model APIs scan the repository. The included runtime explicitly loads application instructions, optionally loads a selected skill, and dispatches an allowlisted synthetic diagnostic tool. See [runtime setup](runtime/README.md).

A model is GPT or Claude; a harness is Codex, Claude Code, or your application. You can change one without pretending that the other has identical features. See `docs/COMPATIBILITY.md` for tested versus documented support.

## Verified here

Offline synchronization, local Markdown link targets, skill YAML, knowledge provenance fields, report consistency/evidence paths, fixture validity, and maintenance regression tests. Native Codex/Claude behavior and model quality require the acceptance cases in `evals/README.md` on your installed harness versions. See [verification status](docs/VERIFICATION.md) for attempted versus completed checks.

Official conventions and design reasoning: `docs/SOURCES.md`. Licensed under [MIT](LICENSE); vendored files are listed in [third-party notices](THIRD_PARTY_NOTICES.md). See [contributing](CONTRIBUTING.md), [security reporting](SECURITY.md), and [GitHub readiness](docs/GITHUB.md).

## Optional answer evaluation

The API-agent acceptance runner is not included in this source snapshot. Use [local environment setup](docs/ENVIRONMENT.md) for optional `.env` credentials.

Use the separate [LLM judge](evals/LLM_JUDGE.md) to assess supplied answers against case criteria and evidence. The default scripted demo makes no API calls and returns REVIEW. Live OpenAI/Claude judging requires explicit configuration and --allow-paid; it does not replace deterministic checks or human acceptance.

## Optional Agent Studio

See [Studio developer setup](studio/README.md#development) for dependency installation, the two-terminal development server, and verification commands.

See the [Studio release guide](docs/RELEASE.md) for the tools, setup, and commands to package and publish a versioned release.

Use the [local Studio UI](studio/README.md) for workspace overview, agent creation, configuration/instructions editing and lifecycle management, provider credential management and explicit model discovery, readiness checks, persistent multi-turn text conversations, single-turn text Playground, local knowledge notes with keyword and corpus-context vector retrieval, read-only configuration and execution diagrams, manual evaluation reviews, and persistent local run history, monitoring and archival with configurable retention and JSON portability. It has a separate locked dependency set. Live inference requests require explicit approval; the CLI remains available.
