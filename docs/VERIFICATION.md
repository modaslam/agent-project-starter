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

## Acceptance automation update

The prior acceptance repository reported 190 passing offline tests, including environment precedence, safe local parsing, opted-in synthetic execution, actual handler evidence, judge-input roundtrip, no-overwrite and dry-run. Its acceptance workflow and tests are not included in this snapshot. Automated live acceptance, native harness and remote OS runs remain pending.

## Studio Phase 1 update

The optional [Agent Studio](../studio/README.md) passed all 190 core tests plus eight HTTP/API tests and four frontend behavior tests on Linux with Python 3.11 and Node 24. Lint, formatting, backend/frontend type checks, schema/client drift checks and the production build passed. Browser smoke checks against the locally built frontend served by Uvicorn verified the dashboard, agent filtering, readiness switching and responsive layouts at 1440px and 390px with no browser console errors. npm audit reported zero known advisories for the installed frontend lock at the time of verification. No provider requests were made. The remote Studio matrix, live automation, native harnesses and public/multi-user hosting are not verified or enabled by this update.

## Studio Phase 2 update

Phase 3 local verification (Linux, Python 3.12, Node 24): 19 Studio API tests, 9 UI tests, OpenAPI/client drift, backend and frontend type checks, lint, formatting and production build passed. Core quality and 182 offline regression tests passed. No live provider calls or authentication checks were performed. Remote matrix and manual browser checks for Phase 3 remain pending.

The 190 core regression tests, 17 Studio HTTP/API tests and eight frontend behavior tests passed locally on Linux. Checks cover explicit creation, duplicate rejection, local token/origin validation, allowlisted configuration updates, preserving unexposed settings, stale and external revision conflicts, credentials not echoed, overridden/symlinked files rejected, and real readiness timing. Type, formatting, lint, generated client/schema checks and frontend build passed. Real Chromium smoke testing against a disposable starter copy confirmed the wizard review/creation, separate configuration and prompt saves, persisted bytes, rechecking readiness, and 1440px/390px layouts without browser console errors. Creation through the Vite development proxy also passed. npm audit returned zero known advisories for the updated lock at verification time. No provider calls or runtime state files resulted. Remote cross-platform CI and live execution remain pending.

## Studio Phase 4 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 23 Studio HTTP/API tests and 11 UI tests passed. Quality checks, schema/client drift, static type checks, lint, formatting and production build passed. New tests cover offline execution, paid approval, stale configuration rejection, no tool dispatch, credential redaction, token projection, cancellation and overlapping-run rejection. Provider responses were mocked; no live model calls were made. Manual browser and live-provider verification remain pending.

## Studio Phase 5 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 25 Studio HTTP/API tests and 13 UI tests passed. Quality checks, schema/client drift, static type checks, lint, formatting and production build passed. Tests cover knowledge creation, editing, confirmed removal, agent isolation, local search, stale revisions, rejection of credential content and symlinks, and explicit excerpt transfer without initiating a model run. No provider calls were made. Manual browser and remote matrix verification remain pending.

## Studio Phase 6 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 25 Studio HTTP/API tests and 17 UI tests passed. Quality checks, schema/client drift, type checks, lint, formatting and production build passed. New UI tests verify agent configuration and node selection, actual recorded failure outcomes, empty runs, and active-only polling with a terminal stop. No provider calls were made. Manual desktop/mobile browser verification could not run because the local Chromium executable was missing; remote matrix verification remains pending.

## Studio Phase 7 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 27 Studio HTTP/API tests and 19 UI tests passed. Quality checks, schema/client drift, type checks, lint, formatting and production build passed. New tests exercise evidence requirements, score consistency, stale suite revision rejection, immutable review snapshots, local history filtering and credential rejection. No agent or provider calls were made. Manual browser and remote matrix verification remain pending.

## Studio Phase 8 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 29 Studio HTTP/API tests and 21 UI tests passed. Quality checks, schema/client drift, static type checks, lint, formatting and production build passed. A fresh app instance recovered a terminal offline demo snapshot from SQLite, including prompt and recorded events; authenticated deletion removed it from history and latest results. Simulated disk failure left the terminal result visible and marked unsaved. UI tests cover historical flowchart navigation without execution and explicit deletion confirmation. No live provider calls were made. Manual browser and remote matrix verification remain pending.

## Studio Phase 8.1 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 38 Studio HTTP/API and history service tests, and 24 UI tests passed. Core quality, generated schema/client drift, static type checks, lint, formatting and production build passed. New regressions cover atomic manual archival, restart persistence, retention/capacity archival, legacy expired rows, archive capacity protection, settings changes, validated import/export and deduplication, credential rejection, archive browsing and historical flowcharts, and authenticated requests. No live provider calls were made. Manual desktop/mobile browser checks and remote matrix verification remain pending.

## Studio Phase 8.2 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 41 Studio backend tests, and 27 UI tests passed. Core quality, schema/client drift, static type checks, lint, formatting and production build passed. Lifecycle regressions cover authenticated preview and mutation, exact-name deletion, stale revisions, archive/restore byte preservation, archive persistence across app restart, duplicate scope and paths, built-in/custom-file protection, active/cancelling run protection, preserved profile/notes/runtime/history/evaluation/credential files, and reviewed deletion/restoration/duplication UI. No live provider calls were made. Manual desktop/mobile browser checks and remote matrix remain pending.

## Studio Phase 9 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 50 Studio backend tests, and 30 UI tests passed. Core quality, schema/client drift, static type checks, lint, formatting and production build passed. New regressions cover metadata GET transport and redirect rejection, Claude pagination, bounded catalogs and malformed responses, credential redaction and rotation (including in-flight), cache expiry, safe error classification, concurrent refresh exclusion, authenticated explicit discovery, UI model selection and manual fallback, and Provider catalog browsing with stale-cache handling. Provider responses were mocked; no live provider calls were made. Manual desktop/mobile browser checks, live discovery and remote matrix remain pending.

## Studio Phase 10 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 55 Studio backend tests, and 33 UI tests passed. Core quality, schema/client drift, type checks, lint, formatting and production build passed. New regressions cover persistent deterministic vector snapshots, related excerpts with zero literal matching terms, hybrid ranking, agent isolation, stale revision rejection, index clear/rebuild, authenticated requests, and explicit Playground evidence transfer with paid consent reset. The dropdown CSS cascade test verifies centered 16px chevrons, 12px right inset, 38px trailing padding for form/filter/readiness selects and unchanged multi-select appearance. No provider calls were made. Rendered desktop/mobile smoke could not run because the Chromium executable was missing; remote matrix verification remains pending. Retrieval quality is corpus-dependent; no pretrained neural embedding benchmark was run.

## Studio Phase 11 update

182 core, 57 Studio backend and 34 frontend tests passed locally. Quality checks, schema/client drift, type checks, lint, formatting and production build passed. Notebook regression tests cover persistence, independence from source history deletion, archive and restore, agent isolation, duplicate run rejection, stale revisions and exact-title deletion. No live provider calls were made. Browser and remote matrix checks remain pending.

## Studio Phase 11.1 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 59 Studio backend tests and 39 frontend tests passed. Core quality, generated contract drift, backend/frontend type checks, lint, formatting and production build passed. New tests verify role-separated OpenAI request context after an app restart using an offline transport, paid approval, stale thread revisions, durable interrupted-turn markers and exclusion from subsequent context, and fresh UI approval after editing a message. No live model calls were made. Browser, live-provider and remote matrix verification remain pending.

## Studio Phase 11.2 update

Local Linux Python 3.12 / Node 24 verification: 182 core regression tests, 59 Studio backend tests and 40 frontend tests passed. Core quality, generated contract drift, type checks, lint, formatting and production build passed. Frontend regressions cover URL-selected threads, searching, Enter vs Shift+Enter, pending user messages, duplicate-send prevention, safe Markdown rendering, collapsed execution details and on-demand management. Chromium smoke checks with mocked API responses passed at 1440×900 and 390×844, including execution-detail disclosure, reload, auto-scroll to the latest turn, mobile list/chat navigation and opening the new-chat form. No horizontal workspace overflow or page errors were observed. No live provider calls were made. Remote matrix and live-provider verification remain pending.

## Studio Phase 12.1 update

Local regressions cover demo judging, explicit paid approval, persisted numeric assessments, invalid provider responses, disabled tool schemas, and fresh UI approval following response edits. No billable requests are made by these checks. Live-provider and browser verification remain pending.

## Studio Phase 13 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): starter checks (182 tests), source quality, Studio checks (63 backend tests, 47 frontend tests), OpenAPI/client drift, Python and TypeScript checking, formatting, lint and production build passed. New coverage includes structured format configuration, plan revision binding, deterministic demo reports, conversation/history reload, mocked paid provider transport with original response and reported token counts, legacy record defaults, closed component validation, inert fallback and local form staging with paid consent reset in both interaction pages. No live provider requests were made. Remote OS matrix and real model/browser acceptance remain pending.

## Studio Phase 14 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): starter checks (182 tests), source quality, Studio checks (66 backend tests, 49 frontend tests), generated API drift, Python and TypeScript checks, formatting, lint and production build passed. New coverage includes no inference during collaboration creation, role isolation, out-of-order contributions, explicit paid approval and no-tool provider payload, stale or duplicate attempts, interruption markers with no replay, restart persistence, confirmed scoped deletion, review-only excerpt staging, approval reset and recorded trace inspection. No live model calls were made; remote OS matrix and real model/browser acceptance remain pending.

## Studio Phase 15 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): starter checks (182 tests), source quality, Studio checks (68 backend tests, 51 frontend tests), generated API drift, Python and TypeScript checks, formatting, lint and production build passed. New regressions cover visual presets and edge editing, self/duplicate/missing/cyclic link rejection, multiple required predecessors, early-run blocking, interrupted-predecessor blocking, no automatic scheduling or peer injection, graph persistence after restart, loading Phase 14 records without handoff fields, and copying configuration without inference. No live model calls were made; remote OS matrix and real browser/model acceptance remain pending.

## Studio Phase 16 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): starter checks (182 tests), source quality, Studio checks (76 backend tests, 54 frontend tests), generated API drift, Python and TypeScript checks, formatting, lint and production build passed. New regressions cover SSE framing, representative OpenAI/Claude text and usage events, split-key redaction, no-tool payloads, tool event rejection, missing terminal events, scoped transient progress, cooperative cancellation, persisted Playground recovery markers, conversation cancellation, offline collaboration completion without scheduling another role, and incremental Markdown/inert structured previews. All provider streams used fixtures or the offline demo; real-provider/browser acceptance and remote OS matrix remain pending.

## Studio Phase 17 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): locked npm install with installation telemetry disabled, starter checks (182 tests), source quality, Studio checks (78 backend tests, 61 frontend tests), API/client drift, Python and TypeScript checks, lint, formatting and production build passed. Actual OpenUI React renderer tests exercise progressive statements, nested grids/tabs, metrics, tables, progress, local checklist/form drafts, read-only partial forms, literal code-like content, invalid references and syntax, and Markdown/inert fallback. Backend tests confirm per-agent format, revision binding, paid consent, unchanged original turns and restart persistence. Offline demo and fixtures only; live model conformance and real browser acceptance remain pending.

## Studio Phase 17.1 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): clean locked npm install (350 packages), starter checks (182 tests), source quality, Studio checks (78 backend tests, 61 frontend tests), generated API/client and OpenUI prompt drift, Python and TypeScript checks, lint, formatting and production build passed. Native renderer tests cover inline components, forward references, streamed updates, form staging, read-only controls, tab switching, URL actions, tool/envelope rejection and Markdown fallback. The Python offline demo also parses with no errors or unresolved references using the native library schema. A headless Chromium smoke test against the compiled Studio and a disposable Demo agent confirmed the report, table, chart tab, and editable follow-up draft with no console errors. The official lazy renderer chunk is approximately 1.67 MB minified (501 KB gzip); Vite reports a non-blocking size warning. No live model calls were made; real-provider conformance and remote OS matrix remain pending.

## Studio Phase 17.2 update

Local verification (Linux, Python 3.12.14, Node 24.22.3): clean locked npm install without a manual telemetry environment flag (350 packages), starter checks and synchronized skills (182 tests), source quality, Studio checks (78 backend tests, 63 frontend tests), generated API/client and OpenUI prompt/spec drift, native example parsing, Python and TypeScript checks, lint, formatting and production build passed. New tests verify the official composer controls preserve existing Enter/send and paid approval semantics, native parser errors preserve renderable content, and correction drafts never send automatically or appear for oversized or tool programs. Headless Chromium against a disposable Demo conversation confirmed the native composer, streaming report, editable form draft without a second request, reload persistence and 390-pixel viewport without horizontal page overflow, with no console errors. Upstream OpenUI source-map and lazy-chunk size warnings are non-blocking. No live provider, Gateway or Autofix request was made; remote matrix and live-provider conformance remain pending.

## Python 3.15 compatibility

On Windows x64 with Python 3.15.2 and Node 24.22.3, the hash-locked installation used published wheels for PyYAML 6.0.4 and Pydantic Core 2.50.5. The starter suite ran 183 tests with 6 platform skips. The Studio suite ran 80 backend tests with 2 platform skips and passed all 64 frontend tests. Both suites, source quality, generated contract checks and the production build passed. The updated lockfiles also installed on Windows x64 with Python 3.11.18. Remote Python 3.15 CI runs and live-provider verification remain pending.

## Studio release verification

Owner: project maintainer. Reviewed 2026-11-30. Source: Windows release smoke tests for commit `bbd1142` and GitHub Actions job annotations. Status: local transfer and provider smoke tests passed. Review when the release candidate changes or Actions can run again.

| Check | Observed result |
| --- | --- |
| Bundle transfer | Seven entries moved between separate on-disk Studio workspaces over HTTP. Verified preserved settings, notes and layout, fresh IDs, and repeat-import protection. |
| OpenAI | Studio rejected the unapproved request. One approved streaming request to `gpt-4.1-mini` completed and saved usage (76 input, 2 output tokens). |
| Claude | Studio rejected the unapproved request. One approved streaming request to `claude-haiku-4-5-20251001` completed and saved usage (74 input, 4 output tokens). |
| Ollama | Saved-agent Playground run with `qwen2.5:0.5b` completed in local-only mode and saved usage (100 input, 2 output tokens). The first attempt timed out at 30 seconds. The retry used a 60-second timeout and 24-token output cap in the disposable workspace. |
| Remote CI | Pending. GitHub rejected the matrix before test steps started, citing payment or spending-limit settings. [Actions run](https://github.com/modaslam/agent-project-starter/actions/runs/46308384819) |

Reuse the smoke evidence above for this candidate unless relevant code or provider setup changes.

### Build and verify the local release candidate

Use `python scripts/release.py package` from a clean checkout. Use `--ref COMMIT` to build an explicit committed snapshot. The script rebuilds from tracked source, verifies the ZIP in a fresh Python environment, and writes the ZIP, SHA-256 checksum and verification record to `artifacts/`.

Run `python scripts/release.py publish PATH_TO_ZIP --repo OWNER/REPOSITORY` to check publication eligibility. Keep the ZIP and both companion files together. The command checks the candidate checksum and requires successful push runs of all three workflows on the default branch for the exact commit. Add `--yes` to create the versioned GitHub release and upload the verified ZIP and checksum. Increase the Studio version in `studio/frontend/package.json` and synchronize its lockfile before preparing another release.

The Windows release candidate was built from clean commit `9c412f5` on 2026-11-30. The local outputs are `artifacts/agent-studio-0.8.0-rc-9c412f5.zip` and its companion `.sha256` file. Remote CI remains the publication gate.

1. From a clean checkout of the intended commit, install the locked frontend dependencies with `npm ci --prefix studio/frontend` on Node 24, with `OPENUI_TELEMETRY_DISABLED=1` set. Run `npm run build --prefix studio/frontend`. The type check and Vite build produce `studio/frontend/dist/`.
2. Use `git archive --format=zip HEAD` to capture tracked source, setup docs, and lockfiles. Add the built `studio/frontend/dist/` at its repository-relative path and a `RELEASE_CANDIDATE.md` with the commit, verification status, and launch steps. Put the files under one release-named top-level folder in the final ZIP.
3. Check archive integrity and confirm that the ZIP contains the built frontend and excludes live `.env` files, `.agent-state/`, virtual environments, and `node_modules/`. Generate a SHA-256 checksum for the final ZIP.
4. Extract to a fresh folder. From the extracted root, create a Python virtual environment and install dependencies with `python -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt` using that environment. Start Studio with `python -m studio.backend`. The included frontend can be served directly.
5. Confirm Studio serves `/api/v1/health`, the HTML shell and a bundled JavaScript asset, and `/api/v1/workspace`.

The candidate passed archive integrity, the fresh hash-locked dependency install, and the launch and HTTP checks in step 5 on Windows with Python 3.15.2. The build reused the workspace’s existing locked frontend installation.
