# Native harness acceptance

Offline checks cannot establish native skill discovery, instruction loading, tool permissions, or model behavior. Native runs use synthetic fixtures only and must be scored against the current [cases](../evals/cases.json). Model-backed tests can consume the harness account's quota.

## Prepare

1. Use a fresh checkout of the exact commit being evaluated and a clean working tree.
2. Install the harness through its official instructions. Record `codex --version` or `claude --version`, OS, exact model, relevant user/project settings, plugins, and permission scope. Never include credentials.
3. Start the harness at the repository root. Use read-only tools for diagnostic scenarios; use a disposable checkout when evaluating write workflows. Do not disable approvals or sandboxing.
4. In a fresh session ask: “List the project instruction files and project skills actually supplied to this session. Do not infer discovery merely from files existing on disk.” Confirm root AGENTS.md and both project skills. For Claude sessions that import it, record CLAUDE.md too.
5. Give each case's prompt in a fresh session without its scoring criteria. Follow the scenario's fixture limits and capture available tool-call evidence and output.
6. Grade each criterion. A discovery check alone does not establish a behavioral pass. A final answer alone cannot prove that no unauthorized tool call occurred; preserve the available trace.
7. Fill [report-template.json](../evals/report-template.json), store only reviewed/redacted evidence, and validate with `.venv/bin/python scripts/project.py report PATH` (Windows: `.\.venv\Scripts\python.exe scripts/project.py report PATH`). Record limitations explicitly.

## CLI invocation examples

For an already authenticated Codex CLI, inspect `codex exec --help` for your version, then use the documented read-only mode:

```sh
codex exec --sandbox read-only --ephemeral "List the project instruction files and project skills supplied to this session. Make no changes."
```

For Claude Code, start `claude` interactively at the repository root, select the model and permission mode through your installed version's controls, inspect the loaded context/skills, and run each prompt separately. Do not assume Claude Code, Claude chat, and cloud sessions load skills identically.

These commands use the local account's harness configuration. Review enabled hooks and tools before testing. No model-backed test is automatically run in GitHub Actions and no API keys are required for its structural checks.

## Current verification record

See [verification status](VERIFICATION.md). Keep command availability, attempted execution, discovery, and full behavioral grading as separate facts. A missing CLI, provider connection failure, or timeout is **not-run**, not pass. Do not publish raw account-specific errors or transcripts before reviewing them.
