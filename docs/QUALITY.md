# Quality gates and test policy

Use the project virtual environment and install the hash-locked development tools:

```sh
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python scripts/quality.py
.venv/bin/python scripts/project.py check
```

Windows: replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`. Quality checks require Node.js on PATH for Pyright; the model runtime itself has no Node dependency. The script checks for Node before invoking tools so an absent installation does not silently trigger a Node download through the Pyright Python wrapper.

## Separate responsibilities

| Gate | Checks | Modifies files? |
| --- | --- | --- |
| Ruff lint | Invalid/unused imports and baseline Python errors; import ordering | No |
| Ruff format --check | Consistent source formatting | No |
| Pyright | Basic static checking across runtime, scripts, and tests | No |
| project.py check | Context validation, adapter drift, and offline regression tests | No intended source changes |

Ruff configuration lives in pyproject.toml. Pyright uses pyrightconfig.json with scripts/ on the import path and Python 3.11 as the minimum language target. Basic checking is enforced without blanket suppressions of optional values or unknown attributes. Explicit Any is used at JSON/configuration boundaries; it is not a claim that strict typing is complete. Derived projects should extend the included paths when adding application directories.

Tests intentionally adjust sys.path before imports; Ruff's E402 exception is limited to tests and the direct-script project CLI. Generated dependencies, state, artifacts, and private work/local are excluded from lint/format traversal. The type-checker includes runtime/scripts/tests.

To apply formatting deliberately:

```sh
.venv/bin/python -m ruff check --fix .
.venv/bin/python -m ruff format .
```

Review the diff and rerun both gates. Formatting-only source changes are included in this update; do not replace locally customized files without reviewing them.

## CI

The existing OS/Python test matrix remains unchanged. A separate Code quality workflow adds a Linux quality job, with SHA-pinned Actions and a hash-locked tool installation. Its check name is “Lint, format, and types”. Add it to repository rulesets/required checks only after it has run successfully. Installing configuration files cannot change GitHub repository settings.

## Development dependencies

requirements-dev.in records exact direct/transitive pins; requirements-dev.txt records the corresponding published distribution hashes. Tools are PyYAML, its type stubs, Ruff, and the Pyright Python wrapper plus nodeenv/typing-extensions. These are development-only; runtime model adapters still use standard-library HTTPS.

Regenerate all hashes with `python scripts/lock_dependencies.py`. For an explicit update use `--package NAME --version VERSION`; the older `--version VERSION` command continues to target PyYAML. This contacts public PyPI. Review dependency requirements when versions change: this helper validates explicit pins/hashes but is not a general dependency resolver. A clean pip install with --require-hashes must succeed before committing.

## What can wait

Offline regression tests accompany behavioral changes now. Live GPT/Claude smoke tests and native harness evaluations remain opt-in future verification: they need provider access, can consume paid quota, and must not run by default for community PRs. No live calls were made for this update. Lint/type/test success does not establish live API compatibility, model quality, or deployment readiness.
