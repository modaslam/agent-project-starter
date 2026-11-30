# Set up a new project

## Create an independent repository

Use GitHub’s **Use this template → Create a new repository**, choose your project name, then clone the new repository. Open the directory containing AGENTS.md as the project root. Each project has independent history; starter updates do not automatically propagate. For an existing repository, merge these files deliberately.

## First use

Use Python 3.11–3.15. Run commands from the repository root. Development-only tools are hash-locked. Pyright needs Node.js on PATH for quality checks; the agent runtime does not. On Windows use `py -3 -m venv .venv` and `.venv\Scripts\python.exe` in place of `.venv/bin/python`. No activation step or PowerShell execution-policy change is needed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python scripts/project.py check
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts/project.py check
```

If you use `uv` to manage Python on Windows, `uv venv --python 3.15 --seed .venv` can create the environment in place of `py -3 -m venv .venv`. Start with an empty environment directory when switching Python versions.

Use the virtual-environment interpreter for subsequent commands. No activation is required.

If you extracted an archive, initialize version control with `git init`, `git add .`, and `git commit -m "Initialize portable agent project"`. If copying into an existing repository, review its instructions and merge deliberately; do not overwrite them wholesale.

1. Fill `knowledge/project.md`: purpose, owners, actual code locations, setup/test commands, environments, access boundaries, and release requirements.
2. Replace fictional fixtures with your own synthetic examples; keep live data and credentials outside Git.
3. Review both example skills. Remove any you do not need. Add one skill per repeatable workflow, with explicit triggers, inputs, output, and failure behavior.
4. Run `.venv/bin/python scripts/project.py sync` and then `.venv/bin/python scripts/project.py check`. The archive already contains generated Claude skill copies, so initial discovery does not depend on running sync.
5. Configure each user's chosen harness with least-privilege tool access and normal approval controls. This repository changes no global settings and installs no personal skills.
6. Start a new session from the repository root. Verify the loaded instruction files and listed skills before evaluating behavior.
7. Run all behavioral scenarios for each supported harness/model combination. Record exact versions/settings and score evidence in `evals/`.
8. Before production, implement and verify the controls in `runtime/README.md` against your threat model and deployment environment.

## Daily development

For Agent Studio, follow [Studio developer setup](../studio/README.md#development) for the backend, frontend hot reload, and Studio checks.

Create a branch, define the requested outcome, and implement application code using the project's chosen language and framework. This starter imposes no application directory layout; record actual locations and commands in `knowledge/project.md` as you add them. For deployed API agents, use `runtime/README.md` to plan the implementation and release evidence.

After canonical skill changes, run synchronization. For every relevant change, run the starter checks and the application's own build/test/lint commands.

macOS/Linux:

```sh
.venv/bin/python scripts/project.py sync
.venv/bin/python scripts/project.py check
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/project.py sync
.\.venv\Scripts\python.exe scripts/project.py check
```

Keep example fixtures, validations, and evaluation cases consistent when replacing demo workflows. The current checker expects at least one skill and the diagnostic fixture; adapting that contract requires updating its validation and tests as well. Removing demo files alone is insufficient.

Update knowledge for verified facts, decisions for design rationale, and a task-specific copy of `work/handoff-template.md` for unfinished work. Update PROJECT_CONTEXT.md when architecture or commands change. Review the diff, commit and push, then review CI and any applicable native behavioral results before merging. Application checks are additional to starter checks.

## Add a skill

Create `.agents/skills/<lowercase-name>/SKILL.md` with YAML frontmatter containing `name` and `description`. Standard optional fields (`license`, `compatibility`, `metadata`, and `allowed-tools`) are validated. Multiline descriptions are supported; duplicate keys and unsafe YAML tags are rejected:

```markdown
---
name: "summarize-incident"
description: "Summarize an incident from verified logs and a timeline. Use for incident briefings; exclude live remediation."
---
# Summarize an incident

1. Identify the requested incident and authorized sources.
2. Read relevant project knowledge and record evidence.
3. Produce a timeline, impact, uncertainty, and next action.
4. Stop and report missing evidence rather than inventing events.
```

Put long procedural detail in `references/`, deterministic helpers in `scripts/`, and output templates in `assets/` only when needed. Link resources explicitly from the skill. Keep instructions small; the checker caps each skill body at 500 lines. Harness-specific fields are preserved, but copying them does not make their behavior portable. Review and test them in each harness.

Run sync/check and add positive, negative, and adversarial eval cases. If a generated file was edited, inspect and reconcile that edit into the canonical source, then restore the generated file to its last committed state before syncing. The tool refuses to silently discard edits or take over unmanaged files.

## Dependencies and CI

The provided CI defines 15 jobs: Linux, macOS, and Windows against Python 3.11–3.15. Actions are pinned to reviewed commits; dependencies install with required hashes. Remote CI execution remains pending until upload. Once dependencies are added, use your chosen package manager's lockfile, install from that lock in CI, scan dependencies, and schedule updates. Do not add provider SDKs until the application needs them.

## Extend to other harnesses

Add a documented adapter and a native discovery test. Avoid distributing conflicting instructions. Export skill folders or supply selected context explicitly for chat products; repository discovery is not guaranteed there. Review tool schemas, permission models, hooks, MCP configuration, and output formats separately for every harness.

## GitHub publication

Follow [GitHub readiness](GITHUB.md), [contribution guidance](../CONTRIBUTING.md), and [native testing](NATIVE_TESTING.md). The [MIT license](../LICENSE) is included.

## Source-quality and agent definitions

Run `.venv/bin/python scripts/quality.py` before committing (Windows: `.\.venv\Scripts\python.exe scripts/quality.py`). See [quality gates](QUALITY.md) and [agent definitions](AGENT_DEFINITIONS.md). The existing 15-job test matrix is joined by a separate Linux quality workflow; remote execution must be verified after pushing.

## Agent scaffolding and readiness

Use [init](INITIALIZE.md) after creating your repository to generate an agent declaration, prompt, configuration, and draft knowledge profile. Then run [doctor](DOCTOR.md) with that configuration. Neither command makes model calls; doctor only checks local readiness and key presence. Real provider/native tests remain separate.
