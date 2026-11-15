# Verification status

Recorded: 2026-11-13. This file records observed execution separately from configured coverage.

| Surface | Observed result |
| --- | --- |
| Local structural and regression checks | 61 tests passed on Linux / Python 3.12.14, including a fresh virtual environment with hash-locked PyYAML installation |
| GitHub Actions matrix | Configured for three OS families × four Python versions; remote execution pending first push |
| Codex executable | `codex-cli 0.167.0-alpha.4` available |
| Codex native discovery attempt | Started with read-only sandbox and ephemeral mode; initialization failed because the harness state location is read-only in this hosted environment. Exit code 1 before discovery; no model response or behavioral pass recorded |
| Claude Code executable | Not installed in this environment; native discovery and scenarios not run |
| Full cross-harness behavioral suite | Not run; the report template retains `not-run` for every criterion |

The Codex attempt used the current working copy with uncommitted readiness changes, not a claimed immutable tested release. No raw account-specific logs are included. A working CLI, compatible state directory, authorized provider connection, and the scenario suite in [native testing](NATIVE_TESTING.md) are required to replace these pending statuses with evidence.

Configured CI and local tests do not establish model quality, live-service safety, or runtime production readiness.

## Final package audit

Reviewed source, README/developer setup, shared instructions and skill commands, context guide, CI configuration, dependency hashes, knowledge/evaluation contracts, Git ignore rules, and archive contents. Final corrections align commands with the virtual environment, prune generated dependencies/private notes from documentation checks, reject nonportable skill resource names and case collisions, reject duplicate evaluation criteria and boolean schema versions, and retain required entry-point documentation checks.

Windows filename and case-collision regression fixtures are skipped on filesystems that cannot create them; symlink tests are skipped where the account cannot create symlinks. Configured cross-platform jobs still need GitHub execution. The audit does not change the recorded native harness limitations.

## Individual-agent runtime update

Added OpenAI Responses and Claude Messages HTTPS adapters, an explicit application prompt/optional skill loader, a bounded tool loop, and a scripted offline demo. 13 new tests exercise offline behavior and mocked provider wire contracts. Total: 61 tests pass on local Python 3.12.14. Live API calls were not run; provider account/model acceptance and production deployment remain pending.

## Configurable state update

Added validated JSON/environment/CLI settings; opt-in in-memory/SQLite stores, scope isolation, revision checks, TTL, leases, session continuation/checkpoints, explicit source-bearing memory facts, and inspection/deletion. Local tests exercise interrupted recovery, completed-tool replay prevention, SQLite reopen/concurrent ownership, and fact CLI lifecycle. Live provider state continuation and updated cross-platform CI remain pending.

State-update local validation: 103 tests pass, including separate-process SQLite session continuation and fact-management CLI operations. The macOS symlink-ancestor correction and its three regressions are included in the changes package as prerequisites. Updated remote OS jobs and live provider session continuation remain unverified.

## Optional observability update

113 local tests pass after adding opt-in standard-library console/rotating JSONL logs and Prometheus-format latest-run gauges. Tests cover field filtering, rotation, failure handling, and parseable CLI stdout. External monitoring/collector integration, live API usage accounting, and updated remote platform jobs remain pending.

## Polishing update (2026-11-15)

Added project-wide basic Pyright checking, Ruff lint/format gates, pinned development tools, an independent Code quality workflow, replaceable AgentDefinition/ToolRegistry interfaces, and safe provider-error classification. Offline tests include the new registry and HTTP/transport cases. Local quality checks report zero errors/warnings; 129 offline tests pass. Live APIs, provider migration, and updated remote workflows remain unverified.

## Initializer/doctor update

155 offline tests pass after adding no-overwrite scaffolding, safe declarative agents, shared CLI options, default read-only readiness checks, optional temporary write probes, and output-path collision prevention. End-to-end tests create and execute a generated agent in a fresh process without network calls and confirm credentials/config payloads are not echoed. Lint/format/basic type checks are verified locally. Updated remote OS jobs and live API acceptance remain pending. No LLM judge runner was implemented.

## Optional judge update

182 offline tests pass with lint, formatting, and basic type checks clean. Judge tests cover input/output validation, uncertain scores, evidence IDs, explicit API opt-in, no-tool adapters, safe errors, report no-overwrite, deadlines, and call limits. No live judge API was called; score calibration, injection resistance on real models, and updated remote OS jobs remain unverified. Earlier counts record prior checkpoints.
