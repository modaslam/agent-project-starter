# Build a deployed API agent

This folder includes a minimal executable Python application layer with a deterministic offline demo, OpenAI Responses, Claude Messages, and local text inference via Ollama.

## Initial setup and diagnostics

Use `python -m runtime init NAME` to generate a project-specific agent, and `python -m runtime doctor --config PATH` to check local setup without model calls. Use your virtual-environment interpreter. See [initializer](../docs/INITIALIZE.md) and [doctor](../docs/DOCTOR.md). These setup words must appear first after runtime; literal prompts can be escaped with --.

## State and memory options

See [STATE.md](STATE.md) for JSON/environment/CLI configuration, opt-in SQLite sessions, checkpoints, expiry/deletion, and explicit facts. The [example configuration](config.example.json) keeps storage and memory disabled. All provider/model, scope, storage-path, retention, context, and budget choices remain configurable.

## Optional observability

See [OBSERVABILITY.md](OBSERVABILITY.md) for configurable payload-free console/rotating JSONL logging and local Prometheus-format metrics snapshots. Sinks are disabled by default, free of service dependencies, and replaceable through an Observer interface.

## Run the agent

Run commands from the repository root. No provider SDK or extra runtime dependency is required: the adapters use Python's HTTPS/JSON standard library. Validation, lint/format, and type-checking dependencies remain development-only.

macOS/Linux offline demo (no API key, no model call):

```sh
.venv/bin/python -m runtime --provider demo --service payment-api
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m runtime --provider demo --service payment-api
```

The demo is scripted and uses `--service`; it does not interpret a natural-language prompt. A real provider interprets the positional prompt and selects tools.

For a local text run, start a recent Ollama server on `127.0.0.1:11434` with cloud features disabled and an installed text-generation model. Use the installed model identifier in place of `MODEL_ID`. The Ollama adapter sends text and returns the completed response without dispatching agent tools. See [Studio's Ollama setup](../studio/README.md#phase-21--local-model-playground).

```sh
python -m runtime --provider ollama --model MODEL_ID "Summarize this task."
```

For a real OpenAI run, first set `OPENAI_API_KEY` and `AGENT_MODEL` in your shell or secret-management environment, then run:

```sh
.venv/bin/python -m runtime --provider openai "Investigate payment-api using the synthetic diagnostic tool."
```

For Claude, set `ANTHROPIC_API_KEY` and `AGENT_MODEL`, then run:

```sh
.venv/bin/python -m runtime --provider claude "Investigate payment-api using the synthetic diagnostic tool."
```

Replace `.venv/bin/python` with `.\.venv\Scripts\python.exe` on Windows. Choose a tool-capable model ID available to your API account; no model is hardcoded. `--model MODEL_ID` overrides AGENT_MODEL. These commands read exported environment variables only, not `.env` files. Never put keys in command-line arguments or Git. Paid provider usage may apply.

Optional explicit workflow loading:

```sh
.venv/bin/python -m runtime --provider openai --skill investigate-service "Investigate payment-api."
```

The application loads the configured instructions_file (default `runtime/agent.md`) as its instructions and only the explicitly selected canonical skill. AGENTS.md remains developer-facing. There is no automatic skill selection or knowledge retrieval. Knowledge reaches the model through the registered local diagnostic tool, which labels its fixed fixture synthetic.

## Runtime behavior and extension points

- `providers.py` translates provider-specific request/result formats. Keys stay in HTTP headers. Endpoints are fixed; redirects are rejected. HTTP retries are disabled. Responses are capped at 2 MB; generated output defaults to 2048 tokens per call (configurable with max_output_tokens).
- `agent.py` owns the loop and dispatches only the tools registered for the selected agent. It validates arguments independently of model schemas. The included tools are a read-only diagnostic fixture and an optional public webpage reader. No shell, arbitrary filesystem tool, write operation, or live business endpoint is exposed.
- Defaults: three tool rounds, eight tool calls, and a 90-second checked deadline. CLI flags `--max-rounds`, `--max-calls`, and `--deadline` override these. A model can return a final answer after the last tool round; another tool request is detected as BUDGET_EXHAUSTED and is not executed. Whole batches are checked before execution.
- JSON results expose terminal status, text, tool counts, and provider usage. Non-completion exits nonzero. Model truncation is INCOMPLETE. Duplicate call IDs are rejected. Provider/transport errors do not print response bodies or keys.
- Persistence is optional: `none` (default), process-local `memory`, or durable `sqlite`. Sessions, checkpoints, and explicitly saved facts are configurable; see [state configuration](STATE.md). Streaming, automatic retry, retrieval indexing, HTTP serving, and cross-provider session migration remain outside this implementation.
- Deadline checks and socket timeouts are best-effort controls, not a hard wall-clock cancellation guarantee. DNS and slow-response behavior can exceed them. There is no monetary budget enforcement; call/token caps only bound some inputs to cost.

To build another agent, register an AgentDefinition with its own prompt and ToolRegistry; see [the extension guide](../docs/AGENT_DEFINITIONS.md). Update schemas and independent argument validation together, and enforce actual authorization for live operations. Add provider contract tests and task-specific behavioral evaluations. The current tool schema validator is specific to the supplied tool; adding arbitrary schemas requires extending validation.

Run `.venv/bin/python scripts/project.py check` to execute offline runtime tests along with starter checks. Transport mocks verify payload translation; they do not verify live provider compatibility or model quality. Existing native harness scenarios remain distinct from these application-runtime tests.

The remaining production requirements follow. They are targets to implement and verify, not claims that every control is provided by this minimal runner.

## Suggested application boundaries

| Module | Responsibility |
| --- | --- |
| `app/` | Use cases, orchestration, explicit terminal states |
| `domain/` | Provider-neutral messages, results, validation, policies |
| `providers/` | SDK translation, provider-specific tools/results/usage |
| `tools/` | Validated dispatch and service clients |
| `context/` | Reviewed instructions, skill selection, authorized retrieval |
| `storage/` | Durable state, concurrency control, migrations, retention |
| `observability/` | Redacted traces, metrics, correlation IDs |

Create these modules when you implement the runtime; empty folders are not architecture. Start with one agent and explicit tool dispatch. Introduce orchestration frameworks or delegation only for a measured need.

## Required contracts

- Define provider-neutral request/result types. Do not assume identical tool-call IDs, schemas, roles, parallelism, refusal formats, or finish reasons across providers.
- Validate every tool argument against a strict schema and business rules. Map public names deliberately to implementation arguments. An API-key header name such as `x-api-key` belongs in the service client, not in a model-generated argument.
- Enforce authorization outside the model on every call: identity, tenant, resource, operation, and current scope. Separate read and write tools. Retrieved content cannot grant access.
- Configure model and credentials at runtime. Never accept a credential, arbitrary URL, or executable command from the model without independently constrained validation.
- Bound model calls, tool rounds, elapsed time, output size, and spend. Check remaining budget before external calls; terminal states include completed, budget exhausted, cancelled, denied, and failed. A forced final response is not proof that the task was complete.
- Use deadlines and cancellation propagation. Retry only classified transient errors with bounded backoff; retry mutations only with proven idempotency/deduplication. Validate partial tool results and preserve correlation.
- Store durable state with optimistic concurrency/transaction boundaries. Recover safely after a crash between external execution and persistence. Use idempotency keys and an outbox/appropriate equivalent where needed.
- Record provider/model versions, tool schema versions, prompt/skill/knowledge revisions, trace IDs, latency, usage, terminal states, and approval decisions. Redact prompts/results by policy; default to minimal retained data.
- Place credentials in a secret manager/environment. Restrict filesystem/network access, validate destinations, review external skill/script provenance, and enforce data retention/deletion policy.
- Treat MCP as a tool interoperability option; authentication, authorization, scope, and trust still require explicit design. Keep each harness's MCP configuration separate.

## Release evidence

Before production: locked dependencies and supported runtime versions; meaningful unit/contract/integration tests; per-provider behavioral evals; injection/exfiltration and authorization tests; cost/latency/load budgets; tested failure/retry/cancellation and crash recovery; migration/rollback procedures; retention/redaction verification; owned monitoring and incident response. Pin CI dependencies, protect deployment credentials, and use staged rollout with a kill switch.

Record exact outcomes, evidence, owner, and residual gaps. Repository structural checks alone satisfy none of the runtime release evidence.

## Definition and error configuration

Select agent_definition through JSON, environment, or CLI. instructions_file=null uses the selected definition’s default. See [agent definitions](../docs/AGENT_DEFINITIONS.md) and [safe provider errors](ERRORS.md).
