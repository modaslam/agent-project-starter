# Agent Studio (optional)

Studio is a local developer UI for the repository's existing Python agent runtime. It is intentionally part of this template so it can evolve alongside the CLI without duplicating configuration and orchestration logic. The core repository has no Studio dependency and works without Node or FastAPI at runtime.

## Phase 1 capabilities

- Workspace overview with counts derived from real registered agent definitions and effective settings.
- Searchable agent catalog (built-in and project-generated definitions); provider/model and tool count are read-only metadata.
- Doctor dashboard with selectable agent, optional developer checks, refresh and detailed statuses. It calls the same `runtime.doctor.diagnose()` service as the CLI with write probes disabled.
- Local-only HTTP API, generated TypeScript client, shared UI tokens, responsive navigation, type checking, API/UI tests and a dedicated CI workflow.

Phase 1 does not include agent creation/editing, running prompts, live evaluation, stored-session editing, or log browsing through the UI. Existing CLI workflows remain available. No model or tool is called by Studio.

## Start locally

Use Python 3.11–3.14 and **Node.js 24** (Studio only). First create/activate the project Python virtual environment as in [setup](../docs/SETUP.md). From the repository root:

```sh
python -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt
npm ci --prefix studio/frontend
npm run build --prefix studio/frontend
python -m studio.backend
```

Open [Agent Studio](http://127.0.0.1:8765/) in a browser. Stop the server with Ctrl+C. No provider credential is required to open the UI. Doctor will report whether the selected provider credential is present. Credentials belong in the project-root `.env` or exported environment; see [environment setup](../docs/ENVIRONMENT.md). Never put keys into the frontend or its public build assets.

The backend binds to `127.0.0.1` only; `--port PORT` selects an alternative local port for the built version. No public deployment or multi-user authentication has been designed. Do not expose it through a reverse proxy, tunnel, public interface, or shared host. The app assumes a trusted local repository and developer. A future mutating API must introduce authentication, authorization, origin/CSRF protection, revision checks, and explicit execution approvals before exposing controls. Loopback binding and read-only endpoints do not replace those protections.

## Development

Run `python -m studio.backend` in one terminal and `npm run dev --prefix studio/frontend` in another. Open [Vite development UI](http://127.0.0.1:5173/). Vite proxies `/api` to the backend at `127.0.0.1:8765`. Both listeners are loopback-only; built assets are served by FastAPI at the same origin for regular use. There is no configured CORS and no SDK or secret access from JavaScript. The browser receives a restricted metadata projection, not raw environment/configuration files, instructions, keys, provider history, or absolute output paths. Treat agent names and model identifiers as shareable metadata; do not use secrets in names or configuration labels.

Project declarations are discovered only under `runtime/agents/NAME/definition.json` and through the trusted Python registry. A project config is loaded from its sibling config.json if present; built-in definitions use runtime defaults. Studio specifies the selected definition explicitly, and other normal environment overrides apply. Invalid declarations or configs are shown as needing attention; doctor checks credential presence rather than authentication or model access.

## Stack and boundaries

| Area | Tool |
| --- | --- |
| API | FastAPI, Pydantic, Uvicorn |
| Client | React, TypeScript, Vite, React Router |
| Server state | TanStack Query |
| HTTP contract | FastAPI OpenAPI → openapi-typescript → openapi-fetch |
| UI | CSS design tokens and Lucide icons; no remote fonts or CDN |
| Verification | Python unittest, Pyright, Ruff; Vitest, Testing Library, Biome, TypeScript and Vite build |

The dependency sets are isolated: `requirements.in` plus hash-locked `requirements.txt` for Studio Python, `package.json` and `package-lock.json` for the frontend (install with npm ci). TypeScript 5.9 is pinned because the chosen OpenAPI client generator requires the TypeScript 5 peer range; avoid forcing unsupported versions. Node 24 is an explicit tested baseline, independent of other repos. Dependencies are open source; this phase makes no billable requests.

Architecture:

```text
studio/
  backend/       # service adapters and versioned HTTP models/routes
  frontend/      # React app, generated API types and UI tests
  tests/         # HTTP-level backend tests
  check.py       # Studio-only offline verification
```

## Verification and schema changes

```sh
python scripts/quality.py
python scripts/project.py check
python -m studio.check
```

The final command checks the API schema and generated client for drift, runs backend and frontend tests, type-checks both stacks, and builds the frontend. It does not start a live server or call models. The [Studio CI workflow](../.github/workflows/studio.yml) covers separate Linux/macOS/Windows jobs; remote results must be checked after pushing.

When modifying the API contract, regenerate its snapshot and types:

```sh
python -m studio.backend.schema --output studio/frontend/openapi.json
npm run api:generate --prefix studio/frontend
python -m studio.check
```

Commit the schema and generated types together. Format frontend edits with `npm run format --prefix studio/frontend`. To update Python dependencies deliberately, edit requirements.in and regenerate with `uv pip compile studio/requirements.in --universal --python-version 3.11 --generate-hashes --output-file studio/requirements.txt`; rerun the checks. `uv` is only needed for regenerating the lock, not installation or runtime. Use npm install for deliberate dependency updates and commit the lockfile. Never commit node_modules, dist, virtual environments, `.env`, or generated runtime state.

See [architecture decision](../docs/decisions/0002-agent-studio.md) for the plan for subsequent phases.
