# Agent Studio (optional)

Studio is a local developer UI for the repository's existing Python agent runtime. It is intentionally part of this template so it can evolve alongside the CLI without duplicating configuration and orchestration logic. The core repository has no Studio dependency and works without Node or FastAPI at runtime.

See the [Studio release guide](../docs/RELEASE.md) to build a ZIP, verify the extracted app, and publish a versioned release.

## Phase 24 — Import and export

Open **Workspace → Import & export** to download a portable JSON bundle up to 2 MiB. Select project agents, knowledge documents by agent, local skills, roles, teams, or saved Collaboration workflows. Teams include their role definitions. Agent bundles contain the editable settings and canonical instructions. Workflow bundles carry assignments, handoffs and diagram layout. Knowledge bundles carry document text, source labels and collections. Skill bundles carry the name and Markdown of selected Studio-authored skills. Treat downloaded bundles as private plaintext.

Choose a bundle in the destination workspace. Review the contents and preview the proposed additions. Give conflicting entries a fresh destination name or map an agent dependency to an existing destination agent. Matching roles are reused, and identical knowledge documents are skipped. **Preview changes** validates updated choices. **Import reviewed bundle** applies the latest preview to the local workspace. Imported workflows appear as new Collaboration sessions ready for manual use.

Studio generates fresh local IDs and agent paths and applies only the assets in the reviewed bundle. An interruption after confirmation can be continued from **Resume import**. Studio checks each pending destination against the approved state before continuing and names any file that changed. **Discard import** clears the pending import instead; entries it had already added stay in the workspace. The local import journal lives in `.agent-state/studio-bundles.sqlite3`.

An imported skill appears in the destination **Skills** library as an editable local copy. Identical local skills are skipped. If a project skill or a different local skill already uses the name, choose a new destination name and preview again. Each agent carries any skill text already copied into its instructions. Select the skill separately to reuse it with other agents in the destination. Existing bundles without a skills section still import.

## Phase 23 — Agent versioning

Open a project agent’s editor and expand **Version history**. The first changed save records the previous settings and the saved result. Later saves record changed versions automatically. The history includes the editable configuration and the agent’s own instructions when available.

Choose a saved version and compare it with current files or another version. The preview lists changed settings and shows instruction additions and removals. To roll back, compare with **Current saved files**, choose **Restore this version**, then confirm. A restore creates a new version and preserves the earlier entries. If files or history changed after the comparison, review a fresh preview before restoring.

Studio retains up to 40 snapshots per agent in the gitignored plaintext `.agent-state/studio-versions/` directory. History stays with archived agents and is preserved on deletion. If Studio is interrupted during a save, reopen the editor to finish the recorded write. Studio pauses agent requests while a write is pending. If files were also edited outside Studio, the editor reports the conflict and leaves those edits in place.

## Phase 22 — Cost and performance analytics

Open **Analyze → Analytics** to compare model usage and end-to-end run duration. Filter by period, source, model, agent, or outcome. The model table shows run counts, median and p95 duration, reported token totals, and cost coverage. The chart shows the latest 14 days with matching activity in UTC.

**Model pricing** shows the bundled rates’ review date and links to each provider’s official pricing page. Studio matches bundled standard input and output rates to exact model IDs. Enter custom rates in USD per million tokens for additional models or to override a bundled rate. **Use bundled rate** removes an override. Current rates apply to all matching retained runs. A paid run contributes to the estimate when both token counts and a price are available. Demo and Ollama contribute zero provider charges. Estimates exclude local compute, provider discounts, and charges outside the reported input and output token counts.

The dashboard reads retained Playground runs and archives, Conversations, Collaboration contributions, and saved automated evaluations. Studio records usage and end-to-end time for new automated reviews when available. Standalone Ollama tests retain only model, outcome, timing, and reported token counts for up to 90 days and 500 tests. These test metrics and the pricing table are stored in `.agent-state/studio-analytics.sqlite3`. The analytics API returns only execution metadata, and loading it makes no provider requests.

### Maximum cost and monthly limit

Every approval for an OpenAI or Claude request states the most that request can cost, for example "It will cost at most $0.0435". Studio calculates it from the saved price, the size of everything it sends, and the output token limit. Text is counted as one token per byte, which is more than a provider will count, so the real cost is usually much lower. The price is part of the reviewed run plan: if it changes, Playground, Conversations and Collaboration ask for approval again. **Approve 5 paid sends** shows the maximum for all five together.

Set **Monthly spending limit** in Analytics to make Studio refuse a paid request when its maximum cost does not fit in what is left of the month (UTC). The server checks this before it sends anything, for Playground, Conversations, Collaboration and automated evaluations. Studio counts the maximum while a request runs and then replaces it with the cost of the reported tokens. If a request times out, is cancelled, or ends without reported usage, the maximum stays counted, because the provider may still charge for it. Requests that the provider rejects are not counted.

A model without a saved price shows no maximum, and Studio refuses it while a limit is set. Add its price under **Model pricing** first. Monthly totals stay in `.agent-state/studio-analytics.sqlite3` when you delete run history. They cover only requests sent by this copy of Studio, not the command line or other apps, and they depend on the saved prices being current. Keep a spending limit in your provider account as well.

Bundled rates live in `studio/backend/resources/model-rates.json`, which the server and the browser app both read.

## Phase 21 — Local model playground

Start a recent Ollama server on `127.0.0.1:11434` with at least one text-generation model installed. Disable Ollama cloud features by setting `"disable_ollama_cloud": true` in the Ollama `server.json` in your home directory (`~/.ollama/server.json` or `%USERPROFILE%\.ollama\server.json` on Windows), or by setting `OLLAMA_NO_CLOUD=1` in the Ollama process environment. Restart Ollama after applying the setting. See the [Ollama cloud settings](https://docs.ollama.com/faq#how-do-i-disable-ollama-cloud-features).

In **Playground**, expand **Local model playground**, select **Discover local models**, pick a model and select **Check model**. Discovery and readiness read Ollama metadata. To generate a response, enter a prompt and select **Run local test**. Studio verifies the cloud setting and installed model again before sending one text-only request. The prompt and answer live in the browser view and are discarded when you leave the page. Studio uses the default loopback endpoint and supports installed Ollama models for standalone tests.

To use Ollama with a saved agent, select **Ollama (local)** under **Provider** when creating the agent or editing its configuration. Enter the model identifier or use **Discover local models** and choose an installed model. Save the configuration, then run the agent from **Playground**, **Conversations**, or **Collaboration**. Each run is explicit and uses the surface's usual local history. Ollama uses no API key or paid approval and returns its answer at the end of the request. Agent readiness checks the configuration locally. The server verifies Ollama and the model when you run.

## Phase 19 — Workflow layouts and inspection

In **Organizations** or a new **Collaboration** draft, drag a role in the diagram to position it. You can also choose a role under **Role to move** and use the directional buttons with the keyboard. **Reset layout** restores automatic placement. Handoff links and prerequisites are edited separately.

A saved team retains its custom positions. **Use team** copies the layout and handoffs into an editable Collaboration draft, and creating a collaboration saves that draft's layout with the session. **Reuse workflow configuration** copies the layout into a fresh draft. Existing sessions and teams load with automatic placement.

In a saved collaboration, select a role in the diagram or the role list to inspect its status, any blocking predecessors, and its saved contribution and execution trace. Agent readiness appears with the run plan. Sending a contribution still requires an explicit action and approval for paid requests.

## Phase 18 — Agent organizations

Open **Organizations** in the Workspace sidebar. In the **Role library**, save a name, registered agent and responsibility for each specialist. Build a **Team** with a shared objective, two to four distinct roles and optional directed handoffs. The workflow editor supports the existing collaboration presets. One role can serve on several teams.

Choose **Use team** to copy its current objective, roles and handoffs into an editable Collaboration draft. Review the draft and select **Create collaboration** to save a session. Each contribution still requires a separate action and explicit approval for a paid request. Role and team edits apply to future drafts. Saved collaborations retain their own assignments and results.

Studio stores up to 64 roles and 32 teams in `.agent-state/studio-organizations.sqlite3`. Changes require the current catalog revision. Deleting an entry requires its exact name or title, and roles in use must be removed from their teams first. If an agent becomes unavailable, reassign its saved role or replace the agent in the Collaboration draft.

## Phase 17 — OpenUI generative responses

Open **Agents → Edit → Response presentation** and select **OpenUI (progressive generative UI)**. Save the configuration, then send a new message or run a prompt. OpenUI is a third selectable presentation format alongside Markdown and structured JSON; it uses the selected agent's existing provider and model (including an already configured GPT model). No OpenUI account, Gateway, extra credential or inference request is required. Existing conversations can continue normally; their saved runs retain the presentation format recorded at execution time.

Phase 17.1 uses the official `openuiChatLibrary` from `@openuidev/react-ui@0.20.1` with the pinned `@openuidev/react-lang@1.2.0` renderer and its native streaming parser. The model can compose the complete official chat component library, including cards, charts, tables, tabs, accordions, forms, input controls and rich Markdown. Inline components, arbitrary reference names, native expressions and local bindings work without Studio's former hand-written grammar. Native components and their CSS are used directly.

System instructions come from the official library's `prompt()` API, with Studio's local-only rules and compact examples. They are generated offline into `studio/backend/resources/openui/prompt.txt`, so Python does not need a Node subprocess at runtime. After updating the library, run `npm run openui:generate --prefix studio/frontend`; `studio.check` rejects prompt drift. The larger prompt counts toward the existing context limit. The native parser progressively resolves incomplete references; missing or incomplete terminal roots fall back to original text, while plain answers use Markdown. Prior Phase 17 `Report(...)` responses remain stored but may fall back to original text. Native ToAssistant callbacks stage an editable draft with the visible message, form state and context, never dispatch inference. Input/action controls are disabled while streaming or when no draft callback exists; tabs remain local. No tool provider, Query/Mutation, Cloud envelopes or URL action dispatch is enabled. Browser CSP restricts external resources. Existing execution limits, approval, cancellation and persistence are unchanged.

The renderer is lazy-loaded only for OpenUI responses. Renderer observability is disabled, the pinned development inspector auto-mount is suppressed, and the OpenUI Lang Core installation telemetry script is explicitly denied by the npm install-script policy. CI and the documented install command also set `OPENUI_TELEMETRY_DISABLED=1` for compatibility. The package lock pins the new frontend dependency graph; no Python dependencies or database migrations are needed. See [OpenUI component guide](https://www.openui.com/docs/openui-lang/defining-components), [renderer guide](https://www.openui.com/docs/openui-lang/renderer) and [ADR 0002](../docs/decisions/0002-agent-studio.md).

### Phase 17.2 — Official tooling and chat controls

- The upstream [OpenUI skill](../.agents/skills/openui/SKILL.md) is installed for coding assistants and synchronized to Claude's skill directory. It is development guidance, not an instruction appended to every Studio model request. The pinned upstream revision is documented in the ADR; Studio's direct-provider and local-storage policies take precedence.
- The offline generator now uses `@openuidev/lang-core`'s `generateSystemPrompt` and serializes the official library spec to `studio/backend/resources/openui/library_spec.json`. It incorporates compatible upstream chat rules and two official examples (analytics and tables), validates the examples against the native parser, and checks both files for drift. Rules that promote fabricated data or external services are omitted. The prompt remains bounded so it fits the existing context limit, but its larger size leaves less room for previous turns.
- Conversations use the official OpenUI TextArea and IconButton for the composer. The complete Agent Interface was evaluated but is not mounted: it owns chat state, transport and storage, while Studio already owns those responsibilities, including per-turn provenance, archived threads, recovery, revision-bound consent and mixed response formats. The official custom-chat integration is the suitable architecture here.
- If a completed OpenUI response has parser errors, valid components can still render with a notice. Where an editable draft is available, **Prepare correction request** stages a bounded, quoted copy of the original response for manual correction. The user must review and explicitly send/run it through the existing provider and approval flow. The original result remains in history; invalid tool programs and cloud envelopes cannot be corrected through this control. Autofix was evaluated but not enabled because it requires an additional Thesys account/credential, transfers conversation content and may incur additional charges. No automatic repair, retry, cloud request or Gateway is introduced.

## Phase 16 — Streaming responses and execution controls

Playground, Conversations and Collaboration now request streaming by default in the browser. OpenAI Responses and Claude Messages use their official server-sent event streams; the offline Demo emits a short deterministic progression without inference. The browser polls bounded local snapshots roughly every 350 ms while waiting. Markdown appears incrementally. Structured JSON is displayed as inert text during generation and passed to the existing closed component validator only after the terminal response; interactive forms never run while partial. No OpenUI runtime or new package is required.

The existing plan revision, prompt/context limits, one-request paid approval, workspace locks and no-tool restrictions remain in force. The stream adapter uses fixed provider endpoints, rejects redirects and unexpected tool structures, caps received bytes and text, redacts configured credentials (including across delta boundaries), consumes reported usage, and treats a stream without a terminal event as interrupted. It never retries automatically or converts a failed stream into another paid request. Existing HTTP clients that omit the optional `stream` field retain the non-streaming behavior.

Use **Cancel run** in Playground or **Cancel request** in a pending Conversation or Collaboration contribution. Cancellation cooperatively stops consumption at the next provider event/read boundary, clears the partial preview and saves a cancelled terminal result. It cannot guarantee immediate socket interruption, termination of remote computation or a refund; a blocking read may wait for its configured socket timeout. Deadline checks are made between reads, not a guaranteed hard wall-clock interrupt. Navigating away does not initiate another request; an already accepted send may continue until it settles. Conversation and collaboration progress is process-local and displayed while the originating view waits; refreshing the page loads the saved result when the request settles.

Streaming Playground runs now save an interrupted marker before dispatch in the existing history database; Conversations and Collaboration reuse their established pre-dispatch markers. A completed/cancelled result replaces the marker atomically. On restart, surviving markers show INTERRUPTED and are not replayed; partial text is not persisted as a completed answer. Review the saved prompt and explicitly create a new run/message or collaboration session if needed. Failed or cancelled conversation turns do not enter later context, and a cancelled/failed collaboration predecessor does not unblock dependents. No migration, new provider credential storage, background scheduling or additional model requests are introduced.

Provider contracts: [OpenAI streaming Responses](https://developers.openai.com/api/docs/guides/streaming-responses) and [Claude streaming Messages](https://platform.claude.com/docs/en/build-with-claude/streaming). Offline tests verify representative event streams and local API/UI behavior; real provider and browser acceptance remain to be checked separately.

## Phase 15 — Visual workflow configuration

Open **Workflows → Design collaboration**, or create a session in **Collaboration**. Assign two to four roles and use the visual editor to configure dependencies. Presets provide a starting point: Independent (no handoffs), Sequential, Producer → reviewers (fan-out), and Contributors → reviewer (fan-in). Change the role names, agents and responsibilities, then add or remove directional handoffs using the labelled source and target controls. The graph updates immediately. Removing the last role also removes its incident handoffs.

Each directed handoff requires its predecessor to have a recorded completed contribution before the downstream role can run. The graph rejects duplicate edges, missing roles, self-links and cycles on both client and server. A saved session shows role status (Ready, Blocked, Complete or Attempted) and the configured graph. Independent roles may be completed in any order; a failed or interrupted predecessor blocks dependent roles, and creating a new session is the explicit recovery path.

The dependency configuration is stored with the collaboration session. It is fixed once saved, but **Reuse workflow configuration** creates a fresh editable draft with the same role assignments, shared objective and connections (no prior responses or approvals). A new session is created only on confirmation. If an agent is unavailable, replace it before saving. Older Phase 14 sessions remain readable with unrestricted reviewed handoffs; copying one starts with independent roles and lets you add desired connections.

Graph links represent required ordering and eligibility in the reviewed handoff picker, not automatic data transfer. A user must still select a completed predecessor, review an excerpt, add it to the prompt, and explicitly approve and send the contribution. The server never injects peer context or starts other roles. Existing limits, no-tool execution, revision checks, usage, traces and interrupted markers remain unchanged. No new dependencies or database migration are required.

## Phase 14 — Human-directed multi-agent collaboration

Open **Collaboration** in the Interact sidebar. Create a local session with a title, shared objective and two to four named specialist roles. Assign each role a registered agent and explicit responsibility; for example, an author, reviewer and editor. The same agent may fulfill distinct roles. Creating a session does not send any model request.

1. Select a role, review the proposed contribution prompt (objective and responsibility), provider, model and limits, and edit the exact text as needed. Click **Run this role**. Live providers require fresh approval of the selected prompt and provider plan; demo is offline.
2. Inspect the saved response, original prompt, provider/model, elapsed time, reported usage and expandable execution trace. Markdown and Phase 13 structured views are both supported; generated forms are read-only here.
3. Select another role. To share a completed peer contribution, choose it under **Reviewed handoff**, inspect or shorten the excerpt, and explicitly add it to the editable prompt. The excerpt is labelled untrusted reference and includes source role, agent and run identifier. Adding an excerpt invalidates prior paid consent. Only the reviewed final prompt is sent, with no automatic peer context or hidden agent conversation.

Roles may be completed in any order (independent contributions) or sequentially (e.g. producer → reviewer). A session allows one explicit attempt per role, at most four requests total, with the existing per-request context, timeout and output token caps. Actual provider calls remain serialized with existing Studio execution/edit locks. There is no parallel inference, automatic scheduling, autonomous delegation, tool execution, automatic retry or final synthesis. To repeat a failed role or run another review round, create a new session; an interrupted attempt remains recorded and is never replayed.

Sessions persist in the separate gitignored plaintext SQLite database `.agent-state/studio-collaboration.sqlite3`, using the existing SQLite record store and revision checks. Capacity is 32 sessions, with up to four members and 2 MiB per session. The server records an interrupted-attempt marker before dispatch and replaces it with the terminal record. Role configuration is fixed after creation; unsent prompt and handoff edits are local to the selected role view and not persisted. Reopen the same session via its URL after restart. Deletion requires the exact session title and revision, removes only this session and its contributions, and is not secure erasure. Existing Conversations, Playground History, credentials and agent configuration are unchanged. For live requests, review sensitive information before sending.

Use this feature for benign collaborative writing, planning, analysis and review. It does not add a general-purpose workflow executor. See [ADR 0002](../docs/decisions/0002-agent-studio.md) for the architectural boundary and Phase 15 roadmap.

## Phase 13 — Structured and interactive responses

Open a project agent through **Agents → Edit → Response presentation** and choose **Interactive structured response**. Save configuration, then use the agent in Conversations or Playground. Markdown remains the default; previously saved runs without a format are rendered as Markdown. The effective format is visible on the run plan and conversation header. Built-in agents can use the environment override `AGENT_RESPONSE_FORMAT=structured` (applies globally); project agents save `response_format` in their own config.json. This setting affects Studio presentation only, not CLI execution.

The model receives a bounded version-1 JSON presentation contract through the existing system instructions. It can return report sections, metric cards, tables, signed horizontal bar charts and local text/select forms. Studio validates the entire response against a closed component library before rendering. Unknown types, unexpected props, malformed or oversized data, invalid values and unsupported versions fall back to inert original text. No generated HTML, scripts, URLs, tool calls, external resources or arbitrary component props are executed. Markdown retains the existing raw-HTML and remote-image restrictions. Demo returns a deterministic synthetic report, so every supported component can be tried without credentials or inference.

Form values remain in browser component state (not persisted separately). **Add to prompt** appends them to the editable composer or Playground prompt. Review the resulting draft, then explicitly send or run it; a changed draft invalidates prior paid approval. Archived conversations and History are read-only; failed runs cannot stage form values. Never enter secrets in generated forms. Selecting or editing fields alone does not trigger any request.

The format is recorded with each run alongside the original text response, usage, timings and events. Current and older history, archives and conversation records use the existing SQLite stores without migration. Changing an agent's response format does not reinterpret previous runs. The same provider adapter and one-request/no-tools restrictions apply; structured generation has no automatic repair calls, retries or external gateway. The demo does not measure model quality.

OpenUI was evaluated using its [language overview](https://www.openui.com/docs/openui-lang/overview), [renderer API](https://www.openui.com/docs/openui-lang/renderer) and [backend integration guidance](https://www.openui.com/docs/build-agents/ui-generation). Its renderer can integrate with an existing React conversation UI and custom component library, but its streaming DSL and optional query/mutation runtime are not required for bounded terminal responses. Phase 13 uses existing React dependencies and a small local JSON validator instead. Revisit an isolated renderer adapter during Phase 16 if streaming benefits justify the new dependency. See [ADR 0002](../docs/decisions/0002-agent-studio.md).

## Phase 12 and earlier capabilities

### Phase 12.1 — Direct automated judging

In Evaluations, select a case and supply a redacted answer (or start from History using Evaluate saved run). Enter a subject, select a judge provider and model, and choose **Run automated judge**. Live providers require fresh approval of the case, answer and destination; the offline demo returns only unverified criteria. One request is bounded to 2,048 output tokens, a 30-second request timeout and a 60-second deadline. A successful assessment is saved alongside manual reviews with a provider/model label, numeric criterion scores, rationales and pass threshold. Missing evidence remains unverified, and invalid judge responses do not create a review. Manual scores and imported CLI reports remain independent. Judge output is advisory evidence, not release approval. No tools or agents are run.

- Inspect existing automated judge CLI JSON reports in Evaluations, with bounded local parsing and decision consistency checks. Start a human review directly from History using the saved run's response; scores remain unverified until reviewed.

To review a saved run, open History, select the run, and choose Evaluate saved run. Select the relevant case and check the original prompt and copied response before saving. A response beyond 12,000 characters is visibly truncated. To inspect automated results generated separately by the existing judge CLI, open Evaluations and select its version 1 JSON report (up to 2 MB). The viewer checks the supported report shape and recomputes displayed outcomes from criterion scores and threshold. It does not authenticate the report, verify evidence, persist the uploaded file or launch a judge. Human reviews remain separate.

- Local vector indexing and corpus-context semantic/hybrid retrieval over private per-agent notes. Manage and rebuild derived SQLite indexes, preview ranked excerpts in Knowledge and Playground, and explicitly add reviewed excerpts to the editable prompt. No external embedding model or network request is required.

- Provider model discovery for OpenAI and Claude: explicitly fetch a bounded catalog of available model identifiers with the configured server-side credential, browse the local cache on Providers, or choose an identifier in the creator/editor. Manual model entry remains available.

- Persistent Playground run history using the existing SQLite store adapter, with saved prompts, responses, timing, reported usage and recorded events. The History page filters by agent/provider/model/status, shows aggregate execution metrics and supports confirmed deletion and historical flowcharts.

- Evaluations page: browse the repository case suite, paste a redacted response, manually record criterion-level pass/fail/unverified decisions with evidence, and inspect immutable local review snapshots and status counts. No model or harness is executed.

- Workflows page: inspect a read-only agent configuration map or the latest Playground execution diagram. Select nodes to inspect metadata, event timing and outcomes; navigate to existing configuration pages from the inspector. The execution diagram shows recorded events only and polls only while a run is active.

- Knowledge page: create, edit, remove and search local plain-text/Markdown references scoped to an agent. Search ranks matching words and returns excerpts with provenance. Explicitly transfer a selected excerpt into the editable Playground prompt; no automatic retrieval or model calls are made.

- Playground: select an agent, review its effective model and execution limits, enter a prompt and run a single text-only request. View output, elapsed time, provider-reported token counts and execution timeline. Explicit approval is required for each potentially billable run.

- Providers page: view offline demo, OpenAI and Claude credential presence and source; add, replace or explicitly remove a local provider key. The API never returns keys. Credential management and readiness remain local; only explicit discovery contacts a provider for its catalog.
- Inherited keys have priority by default. Replace or remove an inherited key from **Providers** to override it for Studio, or select **Use system key** to restore the default priority. Studio persists the choice in the gitignored project-root `.env` without changing system settings.

- Workspace overview with counts derived from real registered agent definitions and effective settings.
- Searchable agent catalog (built-in and project-generated definitions); provider/model and tool count are read-only metadata.
- Doctor dashboard with selectable agent, optional developer checks, refresh and detailed statuses. It calls the same `runtime.doctor.diagnose()` service as the CLI with write probes disabled.
- Local-only HTTP API, generated TypeScript client, shared UI tokens, responsive navigation, type checking, API/UI tests and a dedicated CI workflow.
- Two-step **Create agent** wizard using the shared initializer. Review the name, purpose, registered toolset, provider and model before creating the five scaffold files.
- Project agent editor for provider/model, execution limits, storage, explicit memory, retention, recovery and observability settings. Separately save the agent's own Markdown instructions. Built-in definitions, toolsets, arbitrary paths, scope IDs and transient run actions remain CLI/code-managed.
- Readiness displays completed status, last checked time and elapsed duration, with a running state and optional developer tooling.

Studio's Playground does not execute tools, perform live evaluation, edit stored sessions or browse logs. Existing CLI workflows remain available. Saving agent creation or editing makes no API requests to model providers and creates no runtime state files. Optional model discovery is a separate explicit metadata action.

## Start locally

Use Python 3.11–3.15 and **Node.js 24.15+ within the 24.x series** (Studio only). First create/activate the project Python virtual environment as in [setup](../docs/SETUP.md). From the repository root:

```sh
python -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt
OPENUI_TELEMETRY_DISABLED=1 npm ci --prefix studio/frontend
npm run build --prefix studio/frontend
python -m studio.backend
```

Open [Agent Studio](http://127.0.0.1:8765/) in a browser. Stop the server with Ctrl+C. No provider credential is required to open the UI. Doctor will report whether the selected provider credential is present. Credentials belong in the project-root `.env` or exported environment; see [environment setup](../docs/ENVIRONMENT.md). Never put keys into the frontend or its public build assets.

The backend binds to `127.0.0.1` only; `--port PORT` selects an alternative local port for the built version. No public deployment or multi-user authentication has been designed. Do not expose it through a reverse proxy, tunnel, public interface, or shared host. The app assumes a trusted local repository and developer. Studio uses a random process-scoped token, strict browser origin/fetch-site and Host checks, JSON request bounds, no CORS, allowlisted operations, revision checks and single-file atomic replacement. This protects the local browser workflow against cross-origin requests; it does not authenticate an OS user or protect against malicious local processes/extensions or concurrent external edits at the filesystem level. Public hosting requires a separate authorization and deployment design.

## Development

### Install development dependencies

From the repository root, use Python 3.11–3.15 and Node.js 24.15 or later within the 24.x series. Create `.venv` once and reuse it in later sessions.

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt
$env:OPENUI_TELEMETRY_DISABLED = "1"
npm.cmd ci --prefix studio/frontend
```

macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt
OPENUI_TELEMETRY_DISABLED=1 npm ci --prefix studio/frontend
```

If you already have a project virtual environment, use its Python executable in the commands below.

### Run Studio in development mode

Open two terminals at the repository root. On Windows, run these in separate PowerShell tabs:

```powershell
.\.venv\Scripts\python.exe -m studio.backend
```

```powershell
npm.cmd run dev --prefix studio/frontend
```

On macOS or Linux, use `.venv/bin/python` and `npm` in the same commands. Open [the Vite development UI](http://127.0.0.1:5173/), using this exact address for writes to work. Vite reloads frontend changes as you edit. Restart the Python server after backend changes. You can use the Demo provider to develop without a provider key.

Vite proxies `/api` to the backend at `127.0.0.1:8765`. Both listeners are loopback-only. For the production build and packaging commands, see the [Studio release guide](../docs/RELEASE.md).

### Run checks before committing

```powershell
.\.venv\Scripts\python.exe scripts/project.py check
.\.venv\Scripts\python.exe scripts/quality.py
.\.venv\Scripts\python.exe -m studio.check
```

On macOS or Linux, use `.venv/bin/python`. These commands cover repository validation, source quality, and the offline Studio suite, including API schema and generated client checks, backend and frontend tests, and the production build.

Project declarations are discovered only under `runtime/agents/NAME/definition.json` and through the trusted Python registry. A project config is loaded from its sibling config.json if present; built-in definitions use runtime defaults. Studio specifies the selected definition explicitly, and other normal environment overrides apply. Invalid declarations or configs are shown as needing attention; doctor checks credential presence rather than authentication or model access.

## Create and edit an agent

Select a **Toolset** preset or enable **Customize tools** to choose individual registered tools across presets. Change the selection later in the agent editor’s **Tools** panel. Studio saves these selections in the agent declaration for CLI runs. Playground, Conversations and Collaboration run text-only. Workspace bundles carry tool selections, and configuration and instruction history tracks the editable settings and prompt.

1. Open Agents → Create agent. Supply a name, purpose, registered toolset (none is the default), provider and optional model identifier. Review and explicitly select Create agent. The shared initializer creates a declaration, config, prompt, README and draft knowledge profile; repeated or conflicting names cannot overwrite an existing agent.
2. Select Edit in the project agent row. Settings are the saved JSON values, without applying `.env` or exported overrides; override names are listed because they take precedence at runtime. Select storage before enabling memory. Retention must exceed the configured deadline by 60 seconds when storage is enabled. Studio validates fields, scope and runtime config before writing. Editor limits are bounded; larger or custom configurations should be managed locally.
3. Save configuration and instructions separately. Each save checks the current file revision and atomically replaces only its selected file. No extra fields, paths or built-in templates are overwritten. Custom/overridden instruction paths cannot be edited here. External changes are detected by revision check; if rejected, preserve your draft text and select Reload files to reopen the saved values. Avoid simultaneous editing in external editors and Studio; the check is optimistic, not a cross-process transaction. Unsaved changes are marked; leaving an editor within Studio discards unsaved edits.
4. Open Check readiness for the agent. The checks show a fresh completion timestamp and duration and report local readiness without API authentication or model calls. Review the generated draft knowledge profile separately.

Provider credentials remain in `.env` / exported variables. Open Providers to manage local keys. The agent editor blocks content containing a known configured provider credential; do not use it as a secret editor. Never copy a credential into the model identifier or instructions. Rename, tool handler code and arbitrary file editing remain outside Studio.

### Agent lifecycle (Phase 8.2)

Open Agents and select **Manage** on a project agent, or on an entry under Archived agents. Review the affected scaffold files and the preserved data before choosing an action.

- Archive moves the four canonical generated scaffold files as one directory into `.agent-state/studio-archived-agents/NAME/`. The agent disappears from active selection, readiness, Playground and CLI definition discovery. Restore moves the directory back without overwriting an existing agent. The archive is local and gitignored; check Git status before committing tracked scaffold removals and back up local archives separately.
- Duplicate copies the saved instructions, registered toolset and editable persisted settings to a new generated agent. The initializer generates a separate definition, project/user/agent/session scope, database/log/metrics paths and fresh draft knowledge profile. It does not copy local notes, runtime state, run history, evaluations, credentials, custom instruction/skill overrides, or transient action fields. Environment overrides continue to apply at runtime.
- Delete requires the exact case-sensitive agent name and current preview revision. It removes only the four listed scaffold files, after moving the directory out of the active catalog. It cannot be undone in Studio. If cleanup fails, remaining files are in `.agent-state/studio-deleted-agents/NAME/` for local inspection. Other references to removed files may break.

All actions preserve the tracked knowledge profile, local knowledge notes, runtime data, run history and archived runs, evaluation reviews, provider credentials and unrelated files. Preserved profiles reserve the original name; saved local data is not automatically deleted or reattached to a duplicate. Archived agents' notes become selectable again after restoration; deleted agents' retained notes remain on disk. Built-in agents, symlinks, custom/extra scaffold files, and agents with an active or cancelling Studio Playground run are protected. Stop separately launched CLI runs before managing an agent; Studio cannot detect other processes. File revisions prevent stale previews from authorizing changes within the supported single-server workspace. No provider calls are made.

## Discover provider models (Phase 9)

1. Open **Providers** and configure an OpenAI or Claude API key as described above.
2. Choose **Discover models** on the provider card. Studio sends an authenticated, metadata-only GET request to the provider's official models endpoint. No prompt, instructions, tools, or inference request are sent. The demo provider has no catalog and requires no network request.
3. Browse the returned model identifiers on Providers, or open Create agent / Edit configuration, select the provider, and choose an entry under Discovered models. The selected identifier fills the editable model field; save the agent normally. Manual entry remains available for aliases, fine-tuned models, missing keys, unavailable catalogs and unsupported models.
4. Use **Refresh models** explicitly when needed. The cache is process-local, shared across Studio pages, and marked stale after 15 minutes. Restarting the server clears it. Page loads, credential saving and readiness checks do not trigger provider requests. A credential replacement/removal invalidates the corresponding cache. Authentication or permission failures clear previous results; other failures retain the same-key cached catalog marked stale, with a classified message.

The backend uses [OpenAI's list models endpoint](https://developers.openai.com/api/reference/resources/models/methods/list) and [Claude's paginated models endpoint](https://platform.claude.com/docs/en/api/models/list), with the existing Claude API version and credential precedence. URLs and headers are fixed by provider, redirects are rejected, and responses are bounded to 2 MB per page, 10 Claude pages, and 1,000 displayed identifiers. Each request uses at most a 10-second socket timeout within a 20-second discovery budget; this is not a guaranteed hard wall-clock interruption. No automatic retries, raw provider errors, credential values, or provider metadata beyond validated model IDs are exposed. A listed model is not proof of compatibility with the runtime's text inference API, access to a specific feature, pricing or successful execution. Playground's separate paid-run approval remains required.

## Reuse skills and read public webpages

Open **Skills** to search and review the project's `.agents/skills/*/SKILL.md` procedures. To add your own, enter Markdown or use **Import Markdown** to preview a UTF-8 file or a direct public HTTPS URL to raw Markdown. Review the draft, name it, then choose **Save skill**. Studio-authored skills live in `.agent-state/studio-skills/` and can be edited in the library. Select them under **Local skills** in **Import & export** to transfer them.

To use a saved skill, select it and choose a project agent under **Apply to an agent**. **Prepare instructions** opens an editable copy of the agent's current instructions with the skill appended. Review it, then choose **Save agent instructions**. This uses the agent's normal instruction history and applies to Studio and CLI runs that use its saved instructions. Later edits to a library skill leave previously saved copies as they were. Review any tool requirements mentioned by the skill before configuring tools for that agent.

In **Playground → Read a webpage**, enter a direct public HTTPS URL and choose **Read page**. Review the extracted text, then choose **Add page text to prompt** to stage it as untrusted evidence. This clears any prior paid approval. The same reader is available as `read_webpage` in the `web-reading` preset or under **Customize tools** for CLI agents. Selecting it lets the CLI agent request URLs during a run, so only attach it to agents that should make outbound web requests.

The reader retrieves one HTML or plain-text response over HTTPS on port 443, using a validated public IPv4 address and TLS for the original hostname. Redirects, sign-in pages that require credentials, and JavaScript rendering are unsupported. Responses are capped at 512 KiB and displayed text at 12,000 characters. Skill imports accept direct raw Markdown or plain text. Fetching a URL contacts that website. Studio sends page text to a model only as part of a separately approved paid run or an explicit local run.

## Test an agent in Playground

1. Open Playground, choose an agent and review the effective provider, model and limits. To change model, edit the project agent configuration; environment overrides still win. The approved plan revision binds selected settings, instructions and credentials, so changed settings require review again.
2. Enter a prompt (up to 16,384 characters). Demo returns a scripted result without inference. For OpenAI or Claude, explicitly approve one potentially billable request. The selected agent's standard instructions and prompt are sent to that provider; do not submit private data you cannot share. Custom prompt paths and skill overrides are not supported here.
3. Run agent. The existing Python run loop performs at most one model request, with zero tool rounds and zero tool calls. Limits are further capped to 4,096 output tokens, 65,536 context bytes and a 60-second runtime deadline; the provider request uses the smaller configured timeout. The network timeout is a socket timeout, not a guaranteed wall-clock interruption of remote work. No retries, runtime session checkpoints, memory retrieval or telemetry files are enabled by the UI. Studio saves terminal snapshots separately.
4. Review the response, reported token counts and timeline. A missing usage value remains unknown rather than zero. Failure displays a classified outcome, not raw provider errors. Cancel requests discard the response once the in-flight operation returns; they cannot guarantee a provider stops or avoids charging. A second run remains blocked until the first finishes. Closing the page does not cancel the run; returning shows the latest status. Terminal results are stored locally according to History settings and survive server restarts. If a write fails, the current result is still visible but marked unsaved.

## Hide examples and manage paid approvals

Select **Hide built-in examples** in Agents to hide the examples from the library and agent pickers. **Show built-in examples** restores them. Studio saves the preference in this browser. Existing conversations and collaborations remain accessible, and a directly referenced built-in can still appear as the selected agent.

Conversations and Collaboration offer one-request approval by default. **Approve 5 paid sends** lets you spend up to five explicitly submitted attempts for the current agent configuration in the open conversation or collaboration. The allowance shows its remaining count and can be revoked. Switching to a different agent configuration requires its own approval. Attempts count when submitted, and allowances disappear when you leave or reload the view. Each send is still checked against the [monthly limit](#maximum-cost-and-monthly-limit).

## Manage local knowledge

### Set retrieval defaults

Open **Retrieval defaults** in Knowledge and save a search mode, a maximum of 1–8 excerpts, and a hybrid semantic weight from 0–100%. The initial defaults are keyword search, eight excerpts, and 70% semantic weight. If the vector index is unavailable, Studio uses keyword search.

Search controls in Knowledge and Playground let you override the agent's defaults for the current view. Settings affect search and ranking immediately and leave the existing index ready.

### Organize documents into collections

When saving or editing a document, use **Collection** to select an existing name or enter a new one. Collection names are scoped to the agent. Clearing the field removes the document's assignment. A name appears while at least one document uses it.

Use **Show collection** to browse a group in Knowledge, or **Search collection** to limit keyword, semantic, and hybrid results in Knowledge or Playground. **All documents** includes unassigned notes. Vector indexing remains agent-wide, and collection edits require a fresh chunk preview and rebuild before using semantic or hybrid search.

### Import and review chunks

Choose **Import file** to open a UTF-8 `.txt`, `.md`, or `.markdown` file in the document editor. Review the text, title, and source filename, then save it as a local note. Studio accepts up to 12,000 characters per document.

For a PDF with selectable text, choose a page and select **Review page**. Each saved page becomes a separate note with the original filename and page number in its source. The same source appears in chunk previews and retrieval. Studio extracts text locally and keeps the upload in memory for the preview. Limits are 2 MiB, 40 pages, and 120,000 extracted characters per PDF. Blank pages and pages over the note limit are skipped. Password-protected PDFs are rejected, and scanned pages require OCR before import.

Choose **Preview chunks** and expand entries to see exactly what Studio would index. Approve the build when satisfied. The approval applies to the previewed revision, so edits require a fresh preview. Retrieval results show the document title and source. Semantic and hybrid results also show the chunk's starting character.

Under **Chunking**, set a size of 400–2,000 characters and overlap of 0–400 characters. Consecutive chunks must start at least 400 characters apart. Preview and approve the rebuild to activate both values together. Older indexes use the defaults of 1,000 characters and 200 overlap. Clearing an index also restores these chunking defaults.

Choose Knowledge and select an agent. Add a title, source description and document text. Notes are stored as private plaintext JSON under `.agent-state/studio-knowledge/NAME.json`, which is gitignored; they are separate from the repository's tracked `knowledge/` profiles and runtime memory. The UI does not import arbitrary paths or fetch source URLs. Each collection supports at most 24 documents and 128 KiB serialized data, with 12,000 characters per document. Save/remove operations use optimistic file revisions and atomic replacement. Protect the local files and backups; removal is not secure erasure.

### Local vector retrieval (Phase 10)

1. Choose an agent and add reference notes as usual. Keyword search remains available without an index.
2. Select **Preview chunks** in Local vector index, then approve the build. The backend splits notes using the reviewed size and overlap, computes normalized 256-dimensional signed-hash vectors weighted by corpus inverse document frequency, and saves the settings, vectors, and offsets together in `.agent-state/studio-vectors/NAME.sqlite3`. Search resolves excerpts against the original notes.
3. Choose **Semantic (local corpus)** to rank by cosine similarity with corpus-derived query expansion, or **Hybrid** to combine vector similarity (70%) and keyword coverage (30%). Related terms are learned from co-occurrence in chunks containing query terms; this can match related notes without literal query overlap. It is a lightweight corpus-based method, not a pretrained neural embedding model. It cannot reliably infer synonyms that do not occur in the local corpus, and similarity is a ranking signal rather than a confidence probability. Keyword search continues to rank by distinct matching words. All modes return at most eight documents with the best matching excerpt and source.
4. After adding, editing or deleting notes, the source revision changes and the index is marked stale; semantic and hybrid searches reject stale indexes until **Rebuild index** is selected. **Clear index** removes derived records only after confirmation. Obsolete vectors can remain on disk until rebuild or clear, and SQLite remnants/backups may retain data. Indexes are local, plaintext-derived and gitignored; protect them like the notes. Archives and agent deletion preserve associated indexes by default.
5. Select **Use excerpt in Playground** to prefill an editable prompt with labeled reference evidence. Alternatively, use **Preview local knowledge** directly in Playground and select **Add excerpt to prompt**. Review the combined prompt; inserting an excerpt resets any paid-run approval. Searching and indexing never send notes or queries to a provider. No automatic context injection, model execution or model output writeback occurs.

## Visualize workflows

Open Workflows and choose **Agent configuration** or **Latest execution**. The first diagram is a map of registered agent metadata, effective provider/model, optional local references, and runtime settings. Connections describe configuration relationships; they are not executable edges or evidence of tool dispatch. Select a node to inspect its details and open existing management pages.

Latest execution displays the actual most recent Playground event sequence, elapsed time, reported usage and outcome. It uses the same run query and polling rule as Playground: poll while RUNNING or CANCELLING, stop at terminal status, and use Refresh run to retrieve changes. Missing events are not fabricated. Open a saved run from History to view its historical flowchart without polling or re-executing. It is read-only; clicking nodes never runs a model, invokes tools or edits a configuration. No graph editor, autonomous execution or new dependencies are introduced.

## Review evaluations

Open Evaluations and choose a case from `evals/cases.json`. The catalog is read-only in Studio; edit the tracked suite through your repository workflow. Enter the subject (agent/model/run reference), reviewer and redacted answer. Mark each criterion pass, fail or not run/unverified. Every pass or fail needs an inline evidence observation; unverified criteria have no evidence. The backend derives the overall status using the same outcome rule as the existing human report validator: any failure is fail, all pass is pass, all unrun is not-run, and mixed pass/unrun is incomplete. No automatic score or release approval is produced.

Save review creates a new local snapshot of the case, rubric, answer and decisions under `.agent-state/studio-evaluations/ID.json`. The directory is gitignored, and stored data is plaintext; redact before submitting and protect backups. The suite revision is checked before saving. Up to 64 reviews are available; each is bounded to 128 KiB. Saved records are read-only in Studio; archive/remove old records locally if needed. Select a saved review to inspect its original prompt, response and evidence, or filter by outcome. Subsequent suite edits do not alter existing review snapshots.

These are Studio review notes, separate from canonical `evals/reports/` acceptance reports (which require tested Git revision, exact harness metadata and evidence file paths). The judge CLI remains available. Studio also supports explicit automated assessment as described above; browsing and manual scoring never call a provider or import arbitrary evidence paths.

## Run history and monitoring

Studio saves terminal Playground results in `.agent-state/studio-runs.sqlite3` through the existing SQLite record store. The file is separate from CLI session storage, and the directory is already gitignored. It contains plaintext prompts, responses and metadata, but no provider credentials, provider state or instructions. Redact input before running and protect backups. Completed, failed and cancelled runs are saved only after their terminal outcome; an interrupted process cannot recover an unfinished request. No replay is attempted. The history persists across rebuilds and backend restarts. Pre-Phase-8 in-memory runs cannot be recovered after a restart.

History defaults to 200 records for 90 days, with automatic archival disabled. The UI shows filtered counts, average elapsed time and sums of reported input/output tokens, with coverage counts for missing usage. Select a stored item to inspect its prompt/response and historical flowchart, or explicitly confirm deletion. No new run is dispatched by history inspection. Storage failure before a run blocks it; a post-run failure leaves the current result visible but unsaved. Do not run multiple Studio servers against the same workspace.

### Archive and retention (Phase 8.1)

- History settings persist in the same database. Choose 1–3,650 retention days and 1–1,000 active history records. Saving applies the policy immediately; with automatic archival off, expired records are purged and a capacity decrease that would discard unexpired records is rejected. Settings cannot be changed during an active run.
- Archive a single run from its details, or select one or more matching runs and choose Archive selected. Moves are atomic: the original run ID, prompt, response, usage and timeline are preserved, and the record disappears from active history and latest Playground results.
- Enable automatic archival to preserve records when they reach the retention cutoff or when the oldest runs must make space for a new run. Policy is evaluated when browsing history/latest results, applying settings, and before starting or saving runs, including after a restart. There is no background scheduler. With automatic archival off, expired entries are hidden and purged at the next run preflight/save or settings change. Existing Phase 8 records remain readable without a migration command.
- Switch to Archives to browse and filter preserved runs, view metrics and historical flowcharts, or explicitly confirm permanent deletion. Archives have no retention expiry and are capped at 2,000 records. If full, automatic archival cannot discard runs: export and explicitly delete archived records before continuing.
- Select archived records and choose Export selected to download a versioned JSON bundle (`{"version":1,"records":[...]}`). Import that file via Archives to preserve its records locally; the server validates schema, terminal status, timestamps, known configured credentials and IDs. Identical records already present in history or archives are skipped; a conflicting ID rejects the entire import. The import/export limit is 1 MiB; export smaller batches if necessary. Nothing is automatically executed or sent to a provider.

Archives, settings and active history are plaintext in the same gitignored SQLite database; exports are explicit downloads and may contain private text. Keep export files outside the repository or in a gitignored location. Archived data is not encrypted or securely erased by deletion. Records imported from another workspace are user-supplied historical evidence, not verified execution receipts.

Evaluation reviews and notes keep their existing local stores. Playground history is not conversational memory; only turns explicitly stored in a conversation can be reused when sending a new message there.

## Multi-turn conversations (Phase 11.1)

### Conversation workspace (Phase 11.2)

Open Conversations and choose **New chat** to create a conversation, or search existing conversations by title or agent. Select Active or Archived to switch lists. The selected thread is encoded in the page URL so refreshing resumes it. On smaller screens, use the back arrow to return to the conversation list.

The message timeline scrolls independently from the composer. Enter sends, Shift+Enter inserts a newline, and the composer grows with the draft. A submitted message appears immediately with a waiting indicator; the persisted response replaces it when the request resolves. Failed requests are not retried automatically. Review the refreshed thread before resending; unaccepted drafts are restored. Live requests still require fresh per-message approval.

Agent responses support Markdown, tables and fenced code. Raw HTML is ignored, external images are shown as text placeholders (not fetched), and unsafe link destinations are not rendered as links. Expand **Execution details** below a response for timing, token usage, status and flowchart. The header's import and settings buttons expose saved-run imports, rename, archive, restore and exact-title deletion without cluttering the timeline. The Markdown dependencies are pinned in the frontend lockfile and loaded with the Conversations route. No API contract or data migration is required.

### Persistence and execution

Choose an agent and enter a title when creating a conversation. Import saved runs from active or archived history belonging to the same agent. Alternatively, open a run in History and select Save to new conversation. Threads contain independent copies of terminal run transcripts. Duplicate run IDs within a thread are rejected. Archived threads are read-only until restored. Delete requires the exact thread title and preserves original history.

Compose a message and select **Send message**. The selected agent's current instructions, completed user/assistant message pairs (including any explicitly added saved runs), and the new message are passed to the existing text-only provider adapter in role order. Failed, cancelled and interrupted turns remain visible but are excluded from context. Each live request needs fresh approval of the provider, model and completed conversation context; the demo is scripted and does not infer. No tools, automatic retries, hidden reasoning, provider session IDs or automatic knowledge retrieval are used. Playground remains isolated and single-turn.

Conversations persist in the unchanged gitignored plaintext database `.agent-state/studio-conversations.sqlite3`, independently of history retention and agent lifecycle. Existing notebooks are readable without migration. Reopen a thread after restarting Studio and send a follow-up. Limits are 64 threads, 32 turns and 1 MiB per thread; requests exceeding the current context budget or available storage are rejected before inference. Start a new conversation when a limit is reached. Direct chat turns are saved in the conversation, not duplicated into Playground History. Deletion is not secure erasure.

Sending a turn is a bounded synchronous operation. Studio allows one model request at a time across Playground, Conversations, Collaboration, local model tests and the evaluation judge, and rejects another until it finishes. The workspace locks are held while saving, not during inference, so other pages stay usable. Until the reply is saved, the active conversation or collaboration cannot be changed or deleted and its agent cannot be archived. The server saves an interrupted-turn marker before inference and replaces it with the terminal result on completion. If the process stops or storage fails after dispatch, the marker remains; refresh the conversation before choosing whether to send another message. No interrupted request is automatically replayed. Chat does not yet stream or support cancellation; Playground retains its existing cancellation behavior.

The sidebar groups Workspace, Interact, Analyze and System. Conversations appears before Playground in Interact. Each saved run displays reported token counts, elapsed time and an expandable execution diagram from its own saved events, even if its original history entry is gone. This is recorded execution telemetry, not the model's private reasoning.

## Stack and boundaries

| Area | Tool |
| --- | --- |
| API | FastAPI, Pydantic, Uvicorn |
| Client | React, TypeScript, Vite, React Router |
| Server state | TanStack Query |
| HTTP contract | FastAPI OpenAPI → openapi-typescript → openapi-fetch |
| UI | CSS design tokens, Lucide icons, React Hook Form; no remote fonts or CDN |
| Verification | Python unittest, Pyright, Ruff; Vitest, Testing Library, Biome, TypeScript and Vite build |

The dependency sets are isolated: `requirements.in` plus hash-locked `requirements.txt` for Studio Python, `package.json` and `package-lock.json` for the frontend (install with npm ci). TypeScript 5.9 is pinned because the chosen OpenAPI client generator requires the TypeScript 5 peer range; avoid forcing unsupported versions. Node 24 is an explicit tested baseline, independent of other repos. Dependencies are open source; offline verification makes no billable requests.

### Layout

```text
studio/
  backend/
    app.py               # application setup, request guards, and shared locks
    routes/              # feature routers for Organizations and Collaboration
    resources/openui/    # generated library spec and provider prompt
  frontend/src/
    api/                 # generated API types, transport, and server-state queries
    pages/               # route entry points and their integration tests
    features/workflows/  # shared workflow graph, editor, diagrams, and styles
    components/          # reusable UI shared across features
    testing/             # shared React test harness
  tests/                 # backend service and feature-specific HTTP tests
  check.py               # Studio-only offline verification
```

Pages compose features. When several pages need the same workflow rendering or form styles, keep them in `features/workflows/`. Keep route handlers in the corresponding router and domain behavior in the backend service. Router factories receive the app's browser token guard and locks. `tests/test_api.py` covers the shared HTTP boundary and route inventory, while `tests/api_test_case.py` supplies the offline fixture for feature suites.

## Verification and schema changes

```sh
python scripts/quality.py
python scripts/project.py check
python -m studio.check
```

The final command checks the API schema and generated client for drift, runs backend and frontend tests, type-checks both stacks, and builds the frontend. It does not start a live server or call models. The [Studio CI workflow](../.github/workflows/studio.yml) covers Python 3.15 on Linux, macOS and Windows alongside the existing older-version jobs; remote results must be checked after pushing.

When modifying the API contract, regenerate its snapshot and types:

```sh
python -m studio.backend.schema --output studio/frontend/openapi.json
npm run api:generate --prefix studio/frontend
python -m studio.check
```

Commit the schema and generated types together. Format frontend edits with `npm run format --prefix studio/frontend`. To update Python dependencies deliberately, edit requirements.in and regenerate with `uv pip compile studio/requirements.in --universal --python-version 3.11 --generate-hashes --output-file studio/requirements.txt`; rerun the checks. `uv` is only needed for regenerating the lock, not installation or runtime. Use npm install for deliberate dependency updates and commit the lockfile. Never commit node_modules, dist, virtual environments, `.env`, or generated runtime state.

See [architecture decision](../docs/decisions/0002-agent-studio.md) for the plan for subsequent phases.
