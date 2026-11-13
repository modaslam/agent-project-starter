# Build a deployed API agent

This starter implements context maintenance only. A model API does not discover AGENTS.md or SKILL.md by itself. A deployed agent needs an application layer; keep that layer independent of provider adapters.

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
