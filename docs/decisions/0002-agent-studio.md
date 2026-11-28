# ADR 0002: Optional, local Agent Studio

Status: extended in Phase 6 (2026-11-28).

Keep the UI in the starter under studio/, with distinct optional Python and Node dependency locks and a dedicated verification command. The runtime and CLI must not import Studio. Start with a single trusted local workspace; avoid a hosted or multi-tenant assumption. FastAPI handles typed contracts and derives OpenAPI. React/TypeScript/Vite provide a separate application with route boundaries, server-state caching, shared UI tokens, and a generated client. No additional database is required; future session and metric views should use existing runtime abstractions.

The Phase 1 boundary was read-only local inspection. Phase 2 adds local project scaffold creation and scoped configuration/instructions editing. Agency and evaluation execution should remain explicit and bounded. UI milestones:

Phase 3 adds scoped, write-only management of the two supported provider credentials in project-root `.env`, with exported environment precedence, optimistic revision checks and restrictive atomic writes. No API key retrieval, model discovery, authentication test or live prompt call is introduced.

1. Implemented: agent creation and controlled configuration editing via shared initializer/validation functions, with revision checks, no arbitrary paths and no secret file editing. React Hook Form provides reusable typed form state; the generated OpenAPI contract remains authoritative at the HTTP boundary.
2. Implemented in Phase 4: single-turn text Playground using the existing run loop, with zero tool rounds/calls, explicit approval for live providers, one in-flight slot, cooperative cancellation and an in-memory result/event projection. No durable prompt history or automatic retries. Runtime limits are capped; cancellation cannot guarantee remote interruption or refund.
3. Implemented in Phase 5: locally scoped plain-text references with provenance, bounded revision-checked persistence and deterministic lexical retrieval. Excerpts may be explicitly copied to the editable Playground prompt; they are untrusted evidence, never instructions or authorization. Local semantic embeddings remain a later optional extension.
4. Implemented in Phase 6: read-only agent configuration and execution diagrams using existing workspace metadata and recorded Playground events. Accessible HTML/CSS nodes and connectors suffice for these fixed layouts; no graph library or new backend contract is needed. Links open existing management pages. No graph execution, editor or fabricated events.
5. Phase 7: acceptance and judge review using existing evaluation contracts and evidence; no implicit live calls or automatic release approval.
6. Phase 8: session/memory and monitoring views using storage and telemetry abstractions, with scoped access and deletion review.

Studio assumes a single trusted local developer and repository. Browser mutations require exact same-origin (or fixed local Vite proxy origin) and a process-scoped random token; the token is retrieved over the same local origin, not persisted in browser storage. It is a browser request guard, not OS-user or multi-user authentication. Playground permits a single provider request only after explicit approval of current effective limits and destination. No external tool dispatch or arbitrary shell/network commands are authorized. Hosting outside localhost requires a separate security and deployment design.

Verified product references: [Vite guide](https://vite.dev/guide/), [FastAPI manual deployment guide](https://fastapi.tiangolo.com/deployment/manually/), [Node setup action](https://github.com/actions/setup-node/releases/tag/v7.1.0). Version selections are recorded directly in lock inputs and tested together rather than relying on floating latest packages.
