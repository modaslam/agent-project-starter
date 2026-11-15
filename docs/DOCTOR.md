# Local readiness diagnostics

Doctor is a local setup check, not a provider integration test:

```sh
.venv/bin/python -m runtime doctor --config runtime/agents/research-agent/config.json
.venv/bin/python -m runtime doctor --config runtime/agents/research-agent/config.json --include-dev
```

Windows: use `.\.venv\Scripts\python.exe`. Put doctor immediately after runtime. It accepts the shared runtime configuration flags, with the same defaults → JSON → AGENT_* environment → CLI precedence. --root selects the root whose declarations/prompts are inspected; run from the project root for predictable relative configuration/output paths.

## Checks

| Surface | What doctor establishes |
| --- | --- |
| Python | Interpreter falls within the declared supported range |
| Agent/skill/prompt | Selected definition and trusted toolset resolve; context files are readable and within the configured byte guard |
| Knowledge | Profile exists; draft/template status is flagged for review |
| API key | The selected provider's environment variable is nonempty; its value is never displayed |
| Model | An identifier is configured; access/availability is not verified |
| Storage scope | Required project/user/agent/session labels are present; these remain namespaces, not authentication |
| Retention | Session TTL exceeds deadline + lease margin |
| Output paths | Advisory filesystem permissions, target type, and destination separation |
| SQLite | Existing file has the SQLite header; no schema or saved session is queried |
| --include-dev | Development distributions and a Node executable are present; no executable/version check is run |

Default doctor does not instantiate providers, invoke tools, open a SQLite connection, create databases/directories, initialize logging, or write metrics. It does not perform DNS/network checks, validate credentials/model access, or run an evaluator. Trusted Python registration modules are still imported normally; keep application import-time side effects out of those modules.

No credential values, model values, raw config payloads, exception strings, or absolute user paths are echoed in the JSON report. Pass/fail codes and fixed guidance explain what to inspect. AGENT_* overrides produce a warning without displaying values. Configuration parse/type failures produce a nonzero NOT_READY report without the payload.

## Optional write probe

```sh
.venv/bin/python -m runtime doctor --config runtime/agents/research-agent/config.json --probe-writes
```

This explicitly creates, writes, and removes a temporary file in each destination's nearest existing parent. It does not create missing output directories, append to logs, initialize a database, or overwrite metrics. Permission metadata alone is advisory; even a successful temporary-file probe cannot guarantee a later write or inspect every ACL/quota/race condition. Cleanup is best effort after abnormal OS failures/interruption.

The runtime configuration validator also rejects sharing the same resolved destination between active SQLite, file logging, and metric export, preventing accidental file clobbering before a normal run.

## Results and limits

READY (exit 0) means no local blocking issue was found; warnings may remain. NOT_READY or setup ERROR exits nonzero. Inspect each check's PASS/WARN/FAIL state. READY does not certify production readiness or successful API authentication. A scripted demo's READY status says nothing about GPT/Claude behavior.

Existing SQLite headers do not establish correct schema, active lease availability, saved-session compatibility, encrypted storage, or valid database contents. Relative paths follow the working directory. Separate live smoke tests remain necessary. For those, follow [native testing](NATIVE_TESTING.md) and the runtime documentation as appropriate.
