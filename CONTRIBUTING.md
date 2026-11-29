# Contributing

For first-time environment setup and daily application work, start with [the developer guide](docs/SETUP.md). This file covers contributions to the shared skills, context, adapters, and tooling.

Use Python 3.11–3.15. The commands below assume your virtual environment is activated; otherwise use its full interpreter path from the developer guide. Install the hash-locked tooling:

```sh
python -m pip install --require-hashes -r requirements-dev.txt
python scripts/project.py check
```

## Changes

1. Open a focused branch. Explain the problem and acceptance criteria in your PR.
2. Edit skills only in `.agents/skills/`. Keep procedural steps separate from knowledge. Use standard Agent Skills YAML; common optional fields are validated and harness extensions are preserved without translating their semantics.
3. Run `python scripts/project.py sync` after skill changes. Commit canonical skills, generated Claude copies, and the manifest together. Never edit generated copies to resolve a source issue.
4. Add meaningful regression tests for changed tooling. Add positive, negative, and adversarial behavioral cases when changing skills. Update the report template when cases change.
5. Give knowledge a status, owner, source, last review date, and review trigger. Use real Markdown links for local references you want checked. The checker verifies target paths, not URL reachability, anchor IDs, bare paths, or semantic factual accuracy.
6. Run `python scripts/project.py check`. If you ran native scenarios, record the exact tested commit/harness/model and redacted evidence. Do not mark unrun cases as passed.
7. Submit a PR describing behavior, validation, and limitations. Contributions are under the repository's MIT license; preserve existing attribution.

## New harness adapters

Document the native discovery path, instruction-loading behavior, permissions, supported metadata, and exact version tested. Keep shared skills canonical. Add deterministic generation/drift tests and native acceptance evidence before claiming verified support. Do not add global configuration changes or silently grant tools.

## Dependency updates

Development tools are explicitly pinned in requirements-dev.in and hash-locked in requirements-dev.txt. Review upstream changes and regenerate with `python scripts/lock_dependencies.py --package NAME --version VERSION`. See [quality gates](docs/QUALITY.md). This explicitly contacts PyPI. Review the version/hash diff and run a clean hash-locked installation and all CI checks. CI action commits are pinned; Dependabot proposes GitHub Actions and pip updates. Review changes rather than automatically merging them.

## Sensitive findings

Use the process in [SECURITY.md](SECURITY.md). Do not put real secrets, private logs, or sensitive exploit details in a public issue or PR.

Run `python scripts/quality.py` alongside the regression checks, using the virtual environment. Define new agents through the [agent extension contract](docs/AGENT_DEFINITIONS.md), with independent tool validation.
