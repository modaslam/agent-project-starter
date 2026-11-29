# GitHub readiness

## Publish the source

Extract the archive. The folder containing AGENTS.md must be the Git repository root. Commit all intended source files, including .agents, .claude, and .github. Do not upload only the ZIP.

For a new empty GitHub repository, initialize locally, inspect staged files, commit, add your chosen remote, and push main. If GitHub already contains a README or other commits, clone it first and merge these files deliberately.

## Repository settings after upload

These are GitHub settings, not actions performed by this archive:

- Enable **Template repository** so others can create independent projects.
- Enable private vulnerability reporting and monitor reports; verify the reporting route in SECURITY.md works.
- Require the CI checks and review before merging to the default branch where repository settings permit it.
- Review available secret-scanning and push-protection controls.
- Enable Dependabot updates and review its PRs. No workflow needs a provider API key.
- Confirm the 15 OS/Python CI jobs pass before claiming cross-platform verification.

## Acceptance evidence

The matrix is Linux/macOS/Windows × Python 3.11/3.12/3.13/3.14/3.15. Configuring that matrix is not evidence that its jobs have run. Local validation covers only the execution environment used.

Follow [native testing](NATIVE_TESTING.md) for Codex and Claude Code. Publish exact versions and evaluated outcomes, not broad compatibility promises. Keep application-runtime production readiness separate from starter readiness.

MIT covers this starter's original code and documentation. Preserve its copyright and license notices when copying substantial portions; add your own notices for your contributions. Dependencies retain their own licenses.
