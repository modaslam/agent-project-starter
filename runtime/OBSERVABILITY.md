# Optional logging and monitoring

Logging and metrics are disabled by default. The included sinks use Python's standard library and this project's MIT-licensed code; no new dependency, account, network listener, or paid service is required. Prometheus is a separately deployable open-source monitoring system; this runner exports its text exposition format but does not install or run Prometheus.

## Configuration

Settings follow the existing precedence: defaults → JSON config → AGENT_* environment → CLI. The example config leaves all sinks off.

| Setting | Default | Options/purpose |
| --- | --- | --- |
| log_backend | none | none, console, jsonl, both |
| log_level | INFO | DEBUG, INFO, WARNING, ERROR, CRITICAL |
| log_file | .agent-state/logs/agent.jsonl | Configurable rotating JSONL path |
| log_max_bytes | 1048576 | Rotation threshold; positive bytes |
| log_backup_count | 3 | Number of retained rotated backups; positive integer |
| metrics_backend | none | none or prometheus_textfile |
| metrics_file | .agent-state/metrics/agent.prom | Atomically replaced latest-invocation snapshot |

macOS/Linux:

```sh
.venv/bin/python -m runtime --log-backend both --metrics-backend prometheus_textfile
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m runtime --log-backend both --metrics-backend prometheus_textfile
```

Or set AGENT_LOG_BACKEND and AGENT_METRICS_BACKEND, or put these fields in your local JSON configuration. Relative paths are relative to the working directory. Keep log/state directories out of Git. The default .agent-state directory is already ignored.

## Events and privacy boundary

Run, model-request, and tool lifecycle events include UTC timestamp, a newly generated run correlation ID, coarse provider name, allowed terminal status, durations, and numeric input/output token usage when returned by the provider. Demo model events are simulated steps, not billable API requests. Levels filter log output only; metrics remain independent.

Logs exclude prompts, answers, tool names/arguments/results, exception text/bodies, credentials, model IDs, configuration payloads, and raw project/user/session identifiers. The implementation uses an event/field allowlist rather than attempting regex redaction of arbitrary text. This does not redact the CLI's actual answer or persisted session transcripts; those remain separate, potentially sensitive outputs.

Console logs use stderr so stdout remains parseable result JSON. Rotating files are UTF-8 JSONL. New files request owner-only POSIX permissions; Windows protection depends on folder ACLs. Existing file permissions and backups are the operator's responsibility. Rotation limits size/count, not age. Do not have multiple processes rotate the same log file: configure separate paths per worker or use console logging with an external collector.

No root logger or global logging configuration is changed. An Observer protocol allows embedded applications to supply another event sink; pass it to run or run_session. Custom adapters are responsible for their own privacy, licensing, failure policy, and testing. Telemetry is not included in stored session configuration fingerprints, so changing a sink does not prevent continuation.

## Metrics meaning and collection

The .prom file contains gauge families beginning agent_last_run_: model requests/failures, tool calls/failures, input/output tokens, invocation duration, finish timestamp, and success (1 or 0). Counts describe only work actually performed in the current invocation. Returning an already-completed checkpoint makes no new model/tool calls, so that invocation records zero calls. Unknown/unreported token usage contributes zero; there is no cost estimate.

These are latest-run snapshots, NOT monotonically increasing counters. Do not apply rate() as if they were counters. One file shared across concurrent invocations is last-writer-wins. Use distinct metrics paths for workers/agents if separate series are needed. No user/session/run-ID labels are exported, avoiding high-cardinality or private labels.

A Prometheus deployment needs a collector exposing this file over HTTP, such as a separately configured node_exporter textfile collector with read access to the containing directory. Configure the collector's permissions and host/container paths yourself. This feature does not open a metrics port, start containers, or configure a dashboard/alert destination. Protect access to the exported files and collector.

The finish timestamp permits stale-job detection; a hard kill can leave an older snapshot. Setting thresholds, scrape intervals, dashboard views, and alerts is deployment-specific. For request-level cumulative metrics, distributed traces, or a long-lived service, implement a suitable Observer/metrics adapter rather than treating a last-run snapshot as a complete monitoring system.

## Failures and coverage

Sinks fail open: one generic stderr warning is emitted per observer if a sink fails, and agent execution continues. No raw sink exception or path is logged. Closing the observer exports a snapshot and records ABORTED if no normal finish event occurred. A process crash/hard kill cannot guarantee a final event or metrics update. Offline configuration/credential failures before observer initialization and standalone memory-management operations are not currently instrumented.

129 local tests include privacy filtering, disabled-sink silence, rotation bounds, fail-open behavior, provider failure logging, metrics formatting/values, and CLI stdout separation. External collector integration, live token accounting, distributed observability, and updated remote OS runs are not verified here.

References: https://prometheus.io/docs/instrumenting/exposition_formats/ and https://docs.python.org/3/library/logging.handlers.html .

Provider failures may additionally log only an allowlisted error_code. Raw bodies/messages remain excluded; see [safe errors](ERRORS.md).
