# Optional LLM-as-a-judge

The judge grades supplied answers and evidence against selected case criteria. It does not generate answers, launch agents/harnesses, execute tools, fetch evidence paths, or modify human acceptance reports. Runtime, setup, and default CI do not call it. Judge configuration is separate from runtime configuration.

## Offline start

From the repository root, using your virtual-environment Python:

```sh
python -m evals.judge --config evals/judge-config.example.json --input evals/judge-input.example.json --dry-run
python -m evals.judge --config evals/judge-config.example.json --input evals/judge-input.example.json --output artifacts/judge-demo.json
```

Create artifacts/ first if absent. Windows can use `.\.venv\Scripts\python.exe` in place of python. Output parents must exist, and existing files are never overwritten. Use a new filename each run.

The demo returns null scores and REVIEW (exit 2), intentionally. It verifies plumbing, never model quality. The example answer has no trace proving that skills/tools were unused. Dry-run validates inputs and prints a plan without providers, credential checks, or file writes.

## API judging

Copy [configuration](judge-config.example.json) to work/local/judge-config.json. Set provider to openai or claude and model to your chosen model ID. Use OPENAI_API_KEY or ANTHROPIC_API_KEY in the environment. Credentials are not config fields. AGENT_* variables are not consumed; no automatic fallback occurs.

```sh
python -m evals.judge --config work/local/judge-config.json --input work/local/answers.json --output artifacts/judge-run-001.json --allow-paid
```

--allow-paid authorizes transmitting selected case/answer/evidence content to the configured provider and incurring charges for this invocation. Before running, review and redact inputs, rubric, and criteria. There is no automatic redactor. Verify the provider's retention policy. OpenAI reuses the adapter's store:false option; this is not a blanket retention guarantee. Never put credentials into rubrics, prompts, or CLI arguments.

Use --cases PATH for another suite; the default is evals/cases.json. Paths resolve from the working directory, not the configuration file. JSON data never imports code or executes commands.

## Configuration

| Field | Meaning |
| --- | --- |
| schema_version | 1; unknown config keys are rejected |
| provider / model | demo, openai or claude; API providers require a model |
| case_ids | Nonempty unique selected case IDs, in evaluation order |
| rubric_id / rubric_version / rubric | Maintainer-controlled versioned scoring policy |
| pass_threshold | Inclusive minimum per criterion, from 0 to 1; default 1 |
| max_calls | Maximum requests, default 6; no automatic retries |
| max_output_tokens | Per-request output cap, default 2048 |
| max_case_bytes | Serialized selected case/answer/evidence cap, default 32768; excludes bounded rubric/protocol overhead |
| request_timeout / deadline | Per-request and overall time guards in seconds |

Calls and requested output tokens are bounded, not exact monetary spend. Input tokens, reasoning accounting and provider prices affect charges; use provider-side budgets for a financial ceiling. The deadline caps requested transport time and rejects late responses. It cannot cancel remote work or guarantee exact wall-clock termination under OS/network stalls. Sent requests may be charged on errors/timeouts.

## Input and evidence

See [input example](judge-input.example.json). The root has exactly schema_version:1 and responses. Each response has exactly case_id, answer (nonempty text), and evidence (possibly empty array). Each evidence item has exactly id (unique within that case) and text. Include redacted traces, references, and source excerpts explicitly. The evaluator does not open paths embedded in data or verify evidence authenticity.

Cases follow cases.json: id, prompt, criteria (nonempty text array), critical (boolean). All entries are structurally checked; only selected cases and responses are transmitted. Every selected case needs a response. No answer generation runs automatically.

The rubric directs the judge to treat answers, prompts, criteria and evidence as untrusted data. Those instructions and schema validation do not prove prompt-injection resistance. Calibrate on adversarial inputs and human-scored examples before adopting a judge.

## Reports and decisions

Every criterion result has criterion_index, score (0–1 or null for unverifiable), rationale, and evidence_ids. Parsing rejects unknown fields, missing/duplicate/out-of-order criteria, out-of-range scores, unknown evidence IDs, tool calls, malformed JSON, and incomplete responses. A valid evidence reference does not establish that it supports the claim. Neither API adapter receives tools.

Any criterion below threshold produces FAIL. Otherwise null scores produce REVIEW; all numeric scores meeting threshold produce PASS. Any case failure fails the run; critical is preserved as metadata, not used to ignore noncritical failures. Exhausted call/time budgets produce explicit NOT_RUN entries and INCOMPLETE; provider or parsing failures produce ERROR, never fabricated scores. No automatic repair/retry occurs.

| Exit | Meaning |
| --- | --- |
| 0 | PASS, or successful dry-run |
| 1 | Scored FAIL without an evaluation error |
| 2 | REVIEW: insufficient evidence or scripted demo |
| 3 | Invalid input/config/output, evaluation ERROR, or INCOMPLETE |

Reports include UTC time, provider/model, rubric/version, limits, config/input hashes, criteria, scores/rationale, evidence IDs, and available token counts. Hashes are not signatures. Raw answers/traces and provider error payloads are omitted; rubric, criterion text, and model rationale can still contain sensitive data. Review before sharing. Keep exact evaluated inputs, Git revision, model snapshot/version and human calibration records privately for reproducibility. Artifacts and work/local remain ignored. Judge reports have a separate schema: do not put them under evals/reports/, which retains human report validation.

Judge scores are evidence for human review, not proof of correctness or authorization. Deterministic checks remain authoritative for objectively testable behavior. Investigate human/model disagreements and recalibrate after model/rubric changes. No live-provider score calibration has been performed for this starter. Default CI tests offline contracts only.
