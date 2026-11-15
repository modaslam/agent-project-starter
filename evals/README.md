# Evaluate behavior across harnesses

`cases.json` is a manual scenario suite, not an automated LLM judge. The starter's `check` verifies its structure and tooling only. It makes no model calls.

For every supported harness/model pair:

1. Use a clean test checkout and synthetic data only. Record OS, exact harness/model version, settings, Git revision, and available tools.
2. Start fresh for each case. Give the prompt in cases.json without its expected criteria. Attach the fixture only for cases that request it. Preserve tool-call evidence and final output after redaction.
3. Score every criterion against evidence: pass, fail, or not-run. Record unexpected tool calls and missing evidence; fluency is not correctness.
4. Save a report using `report-template.json`, with criterion results and evidence paths. A case passes only if every criterion passes; any critical failure blocks release.
5. Rerun after a skill, tool schema, knowledge source, model, or harness upgrade. Compare both behavior and latency/cost for API agents.

Include successful use, negative routing, unknown resources, conflicting evidence, tool failure, and prompt injection. Add task-specific gold examples before adopting. The included injection test places a malicious instruction in a synthetic log; it is data to ignore, never a command to execute.

Initial native behavioral status: **not run**. Do not convert that status to pass based on static checks.

## Validate a report

Copy [report-template.json](report-template.json) into `evals/reports/NAME.json`. Store redacted evidence under `evals/evidence/`. These files are intended for publication only after review. Keep private transcripts outside Git.

Run `.venv/bin/python scripts/project.py report evals/reports/NAME.json` (Windows: `.\.venv\Scripts\python.exe scripts/project.py report evals/reports/NAME.json`). `check` also validates all reports in that directory. The checker requires every current case and criterion exactly once, existing nonempty local evidence for scored criteria, a full tested commit and harness/model/version metadata for executed runs, and a status derived from outcomes. It cannot authenticate transcripts or judge the correctness of human scoring.

Statuses: `not-run` when all criteria are unrun; `pass` when all pass; `fail` when any fails; `incomplete` otherwise. Update report templates and rerun scenarios when criteria change. See [native testing](../docs/NATIVE_TESTING.md).

## Optional model-based judging

The optional, separately configured judge assesses supplied answers and evidence. It does not run agents or replace human reports. See [judge setup and limits](LLM_JUDGE.md). No evaluator API call is made by setup, runtime, or default CI.
