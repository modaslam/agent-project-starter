# ADR 0002: Optional, local Agent Studio

Status: extended in Phase 3 (2026-11-27).

Keep the UI in the starter under studio/, with distinct optional Python and Node dependency locks and a dedicated verification command. The runtime and CLI must not import Studio. Start with a single trusted local workspace; avoid a hosted or multi-tenant assumption. FastAPI handles typed contracts and derives OpenAPI. React/TypeScript/Vite provide a separate application with route boundaries, server-state caching, shared UI tokens, and a generated client. No additional database is required; future session and metric views should use existing runtime abstractions.

The Phase 1 boundary was read-only local inspection. Phase 2 adds local project scaffold creation and scoped configuration/instructions editing. Agency and evaluation execution should remain explicit and bounded. UI milestones:

Phase 3 adds scoped, write-only management of the two supported provider credentials in project-root `.env`, with exported environment precedence, optimistic revision checks and restrictive atomic writes. No API key retrieval, model discovery, authentication test or live prompt call is introduced.

1. Implemented: agent creation and controlled configuration editing via shared initializer/validation functions, with revision checks, no arbitrary paths and no secret file editing. React Hook Form provides reusable typed form state; the generated OpenAPI contract remains authoritative at the HTTP boundary.
2. Prompt playground using the existing run loop, explicit request approval for live providers, bounded job lifecycle, cancellation semantics, safe trace projection and usage review.
3. Acceptance and judge review using the existing evaluation contracts and generated evidence; no implicit live calls or automatic release approval.
4. Session/memory and monitoring views using storage and telemetry abstractions, with scoped access and deletion review.

Phase 2 assumes a single trusted local developer and repository. Browser mutations require exact same-origin (or fixed local Vite proxy origin) and a process-scoped random token; the token is retrieved over the same local origin, not persisted in browser storage. It is a browser request guard, not OS-user or multi-user authentication. Only create and single-file configuration/instructions saves are authorized with optimistic revisions; no external tools or model actions are authorized. Before adding paid actions, require explicit budget/paid-run confirmation, cancellation, appropriate authorization and safe error handling. Avoid arbitrary shell or network-command dispatch into the browser interface. Hosting outside localhost requires a separate security and deployment design.

Verified product references: [Vite guide](https://vite.dev/guide/), [FastAPI manual deployment guide](https://fastapi.tiangolo.com/deployment/manually/), [Node setup action](https://github.com/actions/setup-node/releases/tag/v7.1.0). Version selections are recorded directly in lock inputs and tested together rather than relying on floating latest packages.
