# Verification status

Last updated: 2026-12-23. This page lists what has been tested and what has not.

| Area | Status |
| --- | --- |
| Remote CI | Passed on `main` on 2026-12-20: [Check starter](https://github.com/modaslam/agent-project-starter/actions/runs/50631815893) (15 OS and Python combinations), [Code quality](https://github.com/modaslam/agent-project-starter/actions/runs/50631815962) and [Studio quality](https://github.com/modaslam/agent-project-starter/actions/runs/50631816083) (6 OS and Python combinations) |
| Local checks | Passed on 2026-12-23 on Windows with Python 3.15: 195 core tests (6 skipped), 112 Studio backend tests (2 skipped), 90 frontend tests, lint, formatting, type checks and production build |
| Live providers | Text requests to OpenAI, Claude and Ollama passed in Studio; see [release verification](#studio-release-verification). Live tool calls, session continuation, model discovery and judging are not tested |
| Codex discovery | Not tested. An attempt on 2026-11-13 with `codex-cli 0.167.0-alpha.4` stopped before discovery because Codex could not write to its state directory |
| Claude Code discovery | Not tested |
| Behavioral scenarios | Not run; every criterion in the [report template](../evals/report-template.json) is `not-run` |

Tests skipped on one platform cover features it lacks, such as symlinks or case-sensitive filenames. Automated tests use fixtures and mocked provider responses, so they do not measure model quality or prove production safety. To test Codex or Claude Code, follow [native testing](NATIVE_TESTING.md).

## Studio release verification

Owner: project maintainer. Reviewed 2026-11-30. Source: Windows release smoke tests for commit `bbd1142` and GitHub Actions job annotations. Status: local transfer and provider smoke tests passed; remote CI passed later, on a newer commit. Review when the release candidate changes.

| Check | Observed result |
| --- | --- |
| Bundle transfer | Seven entries moved between separate on-disk Studio workspaces over HTTP. Verified preserved settings, notes and layout, fresh IDs, and repeat-import protection. |
| OpenAI | Studio rejected the unapproved request. One approved streaming request to `gpt-4.1-mini` completed and saved usage (76 input, 2 output tokens). |
| Claude | Studio rejected the unapproved request. One approved streaming request to `claude-haiku-4-5-20251001` completed and saved usage (74 input, 4 output tokens). |
| Ollama | Saved-agent Playground run with `qwen2.5:0.5b` completed in local-only mode and saved usage (100 input, 2 output tokens). The first attempt timed out at 30 seconds. The retry used a 60-second timeout and 24-token output cap in the disposable workspace. |
| Remote CI | Passed on 2026-12-17 for `e260af0`, which is newer than the candidate tested above: [Check starter](https://github.com/modaslam/agent-project-starter/actions/runs/50127895932), [Code quality](https://github.com/modaslam/agent-project-starter/actions/runs/50127895946) and [Studio quality](https://github.com/modaslam/agent-project-starter/actions/runs/50127896031). Runs on 2026-11-30 were rejected by GitHub billing settings before any tests started. |

Reuse the smoke evidence above for this candidate unless relevant code or provider setup changes.

### Build and verify the local release candidate

See the [Studio release guide](RELEASE.md) for current setup, packaging, and publication commands. The steps below record how the first candidate was assembled manually.

The Windows release candidate was built from clean commit `9c412f5` on 2026-11-30. The local outputs are `artifacts/agent-studio-0.8.0-rc-9c412f5.zip` and its companion `.sha256` file. Remote CI remains the publication gate.

1. From a clean checkout of the intended commit, install the locked frontend dependencies with `npm ci --prefix studio/frontend` on Node 24, with `OPENUI_TELEMETRY_DISABLED=1` set. Run `npm run build --prefix studio/frontend`. The type check and Vite build produce `studio/frontend/dist/`.
2. Use `git archive --format=zip HEAD` to capture tracked source, setup docs, and lockfiles. Add the built `studio/frontend/dist/` at its repository-relative path and a `RELEASE_CANDIDATE.md` with the commit, verification status, and launch steps. Put the files under one release-named top-level folder in the final ZIP.
3. Check archive integrity and confirm that the ZIP contains the built frontend and excludes live `.env` files, `.agent-state/`, virtual environments, and `node_modules/`. Generate a SHA-256 checksum for the final ZIP.
4. Extract to a fresh folder. From the extracted root, create a Python virtual environment and install dependencies with `python -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt` using that environment. Start Studio with `python -m studio.backend`. The included frontend can be served directly.
5. Confirm Studio serves `/api/v1/health`, the HTML shell and a bundled JavaScript asset, and `/api/v1/workspace`.

The candidate passed archive integrity, the fresh hash-locked dependency install, and the launch and HTTP checks in step 5 on Windows with Python 3.15.2. The build reused the workspace’s existing locked frontend installation.
