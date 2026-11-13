# Compatibility contract

Conventions checked against official documentation on 2026-11-13. This is a documentation review, not a native integration test.

| Consumer | Instructions | Skills | Status |
| --- | --- | --- | --- |
| Codex CLI/IDE | Root `AGENTS.md` | Canonical `.agents/skills/` | Documented paths; smoke attempt blocked before initialization |
| Claude Code | `CLAUDE.md` imports `AGENTS.md` | Generated `.claude/skills/` | Documented paths/import; native smoke test pending |
| ChatGPT / Claude chat products | Explicit supplied project context, subject to product support | Product-specific import/upload | No automatic repository loading promised |
| OpenAI / Anthropic API application | Application assembles instructions | Application implements discovery/loading | Minimal adapters implemented; mock-tested only, live acceptance pending |
| Other harnesses | Explicitly configure an adapter | Confirm native discovery or inject selected skills | Unsupported until verified |

Some recent Claude Code versions can load AGENTS.md directly. Keeping the documented import also supports sessions where direct loading is unavailable. Start at repository root; nested instruction semantics and settings differ across harnesses.

Shared skill frontmatter uses only `name` and `description`. Claude-only `context`, hooks, tool names, argument interpolation, and Codex-specific metadata are intentionally absent. Add such features in separately documented adapters and test their behavior; copying files does not translate execution semantics.

The sync command uses regular copies for Windows portability. Canonical skills are the only editable source. The manifest detects content drift and prevents takeover of unmanaged destination files. Generated copies are checked into Git so users can launch a harness immediately after cloning.

Permissions, network access, credentials, model selection, approval policies, and MCP servers are configured by each harness/runtime. Markdown and `allowed-tools` hints are not a portable security boundary.

Native acceptance: record exact harness version, model identifier, OS, permission settings, discovered skill names, and scenario evidence. Confirm both positive routing and non-trigger behavior. Re-run after changing skills, tools, models, or harness versions. Do not assume a version-independent quality guarantee.

Observed command availability and attempted execution are recorded in [verification status](VERIFICATION.md). Follow [native testing](NATIVE_TESTING.md) to produce acceptance evidence.
