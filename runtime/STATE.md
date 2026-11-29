# Configurable sessions, checkpoints, and explicit memory

The default is `store: none` and `enable_memory: false`. Existing demo/API commands still work without persistence or scope IDs. Use Python 3.11–3.15; no new dependency is required.

## Configuration precedence

Built-in defaults → optional JSON `--config PATH` → `AGENT_*` environment variables → explicit CLI flags. Unknown JSON/CLI configuration keys and invalid types are rejected. Boolean environment values are `true` or `false`; `AGENT_MEMORY_IDS` is a JSON array. API credentials remain exclusively in their provider environment variables.

Start from [config.example.json](config.example.json). It contains example identifiers, not secrets or a configured production identity. All configuration fields can be set in JSON, by their uppercase AGENT_ name, or by the corresponding CLI option. For example: `max_rounds`, `AGENT_MAX_ROUNDS`, `--max-rounds`. JSON `memory_ids` maps to repeatable CLI `--memory-id`. Use `--no-enable-memory`, `--no-resume`, or `--no-recover-read-only` to override a true setting.

| Option | Default | Purpose |
| --- | --- | --- |
| agent_definition | diagnostics | Explicitly registered application definition |
| provider / model | demo / unset | Provider and explicit API model ID |
| instructions_file | unset | Selected definition’s default; explicit path overrides it |
| max_output_tokens / request_timeout | 2048 / 30 seconds | Per-request output cap and best-effort socket timeout |
| service / skill | payment-api / unset | Demo fixture service and explicit selected skill |
| store | none | none, memory, or sqlite |
| database | .agent-state/state.sqlite3 | Configurable SQLite file location |
| project / user / agent / session | unset | Explicit scope identifiers required for stored session runs |
| ttl_seconds | 86400 | Sliding session retention on checkpoint (must exceed deadline + 60); fact lifetime from last explicit save |
| max_rounds / max_calls | 3 / 8 | Per-turn limits, preserved when resuming a checkpoint |
| deadline | 90 seconds | Cumulative active execution budget for the current turn |
| max_context_bytes | 262144 | Approximate byte guard on native history and pending tool results |
| enable_memory | false | Permit explicit fact operations/retrieval |
| recover_read_only | false | Permit replay of an uncertain built-in read-only tool |
| resume | false | Resume the saved task; do not supply a new prompt |
| action | run | run, inspect, delete, purge, remember, forget, or memories |
| fact_id / fact / source | unset | Explicit fact-management inputs |
| memory_ids | empty | Explicit facts to include in a new task |

Relative database/config paths are resolved from the command's working directory. Run from the repository root for predictable defaults. Scope identifiers must be nonempty strings of at most 256 characters.

## Start and continue a persistent conversation

macOS/Linux:

```sh
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite "Investigate payment-api."
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite "What evidence supports that?"
```

The example provider is a scripted demo, so it does not interpret the second question. With `--provider openai` or `--provider claude` and your key/model configured, the second invocation loads prior native history and appends the new user prompt. Use your own scope IDs in the configuration. Windows: replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`.

`memory` is the same storage contract but process-local; it is useful in embedded applications/tests and cannot continue across separate CLI invocations. SQLite survives process restarts. Changing database or scope intentionally selects different records.

## Checkpoint recovery

```sh
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --resume
```

The runner checkpoints before provider requests, before tool execution, and after each completed tool result. Completed tool results are preserved, so earlier calls in a batch are not rerun. Resuming a completed task simply returns its saved result. Starting a new turn requires a completed prior turn; otherwise use resume or a different session ID.

An operation marked `tool_running` has an uncertain outcome after interruption. Recovery stops with RECOVERY_REQUIRED by default. Only `--recover-read-only` permits replay of the built-in get_service_status tool with the default dispatcher. Custom tools and write tools are not automatically replayed. For those, implement idempotency keys, external reconciliation, and domain authorization before enabling recovery.

A provider request interrupted before a response checkpoint may be sent again on resume. This can incur duplicate model charges. Truncated, invalid, or budget-blocked turns have no safe generic continuation and require a new session. Deadline and call/round budgets do not reset on resume; they reset when starting a new user turn after completion. Offline waiting time does not consume the active budget, but retention continues to elapse. Elapsed time is recorded at checkpoints; work between a last durable snapshot and a hard crash can be unaccounted for. This is not a financial accounting boundary.

Session configuration fingerprints bind provider/model, prompt instructions, tools, limits, selected memory, and demo service. A changed configuration fails closed. A new user prompt and the explicit read-only recovery setting may differ. There is no automatic GPT ↔ Claude session migration, model upgrade, or schema migration.

## Inspect, delete, and expire sessions

```sh
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --action inspect
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --action delete
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --action purge
```

Inspect prints the scoped transcript/checkpoint and may expose sensitive user content; invoke deliberately. Delete uses revision checks and refuses an active run lease. Purge deletes expired session and memory records only within the selected project/user/agent scope. Expired records are hidden from normal reads immediately; their bytes can remain in SQLite/backups until maintenance. Logical deletion is not a secure erase guarantee.

Sessions are serialized by a lease lasting `deadline + 60` seconds, plus revision checks on every checkpoint. After a crash, wait for that lease to expire before resuming. A stale owner cannot save a checkpoint after its lease expires. Leases do not provide exactly-once external effects; a stalled external request can outlive the lease. Read-only local tools are the current supported example.

## Optional long-term facts

Memory is explicitly written by the caller; the model has no tool to modify it. No automatic transcript extraction, embeddings, vector database, or automatic retrieval is performed.

```sh
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --enable-memory --action remember --fact-id timezone --fact UTC --source "Explicit user preference"
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --enable-memory --action memories
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --enable-memory --memory-id timezone "Use my selected preference."
.venv/bin/python -m runtime --config runtime/config.example.json --store sqlite --enable-memory --action forget --fact-id timezone
```

Facts retain their source and expire according to ttl_seconds. Retrieval supplies selected facts as untrusted user-context evidence, never as system instructions. These memory records are shared only within their project/user/agent scope, across sessions in that scope. Remember/forget operations are revision-checked; concurrent updates may require an explicit retry.

Fact text and source on CLI arguments can appear in shell history/process inspection. Use the embedded store API or a protected local JSON configuration file when handling sensitive input; never store credentials. Configuration files may also contain personal data and must be excluded from Git if private. No content-redaction or semantic fact-verification guarantee is provided.

## Replaceable components and security limits

[storage.py](storage.py) defines a Store protocol, MemoryStore, and SQLiteStore. [sessions.py](sessions.py) owns namespace construction and provider-bound snapshots. [config.py](config.py) owns validation/precedence. Supply another Store implementation to run_session for a server database. Embedded callers can also supply an execute callback; only the exact built-in dispatcher qualifies for the read-only recovery exception. No backend is selected by importing arbitrary code from configuration.

Persistence includes transcripts and tool outputs but excludes credential-bearing provider objects. Native provider history is retained for same-provider continuation; it is not a portable shared conversation format. SQLite is plaintext and not a multi-tenant server. Newly created database files request owner-only permissions on POSIX; Windows security depends on the containing directory's ACLs. Protect the state directory, backups, and host. The default state directory is gitignored.

Project/user/agent names are caller-supplied namespaces, not authenticated identities. An application must derive them from trusted authentication and enforce authorization on all state/memory operations before exposing the runtime to users. Anyone who can access the SQLite file can read its contents. Do not share one local database across mutually untrusted users.

The context limit prevents another oversized request; it is not token-aware and excludes instructions/tool-schema overhead. It does not summarize or trim history. Start a new session when the limit is reached. Deadlines are best-effort controls, not hard cancellation. Monetary budgets, encryption, automatic redaction, external write idempotency, hosted authentication, and durable distributed execution remain application responsibilities.

## Independent observability configuration

Logging/metrics sinks are optional and do not change session bindings. See [OBSERVABILITY.md](OBSERVABILITY.md) for their additional configuration fields. They do not log raw scope IDs or stored transcripts.

Definition identity/version and replay policy are now part of session bindings. Use a new session ID for older records when the binding differs; no automatic migration is performed. See [agent definitions](../docs/AGENT_DEFINITIONS.md).
