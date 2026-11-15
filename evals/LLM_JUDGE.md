# LLM-as-a-judge: evaluation extension boundary

Current status: not implemented. Evaluations are manually scored; there is no judge runner or configurable judge provider/model in this starter yet. init, doctor, normal agent execution, and default CI never invoke an LLM judge. Do not add judge keys to runtime configuration: unknown fields are rejected.

A judge belongs in the optional evaluation layer, separate from the production agent. It is within the starter's intended extension scope. A future implementation should have its own explicit configuration and command, disabled by default, with independently selected provider/model, a versioned rubric, selected cases, structured scores, evidence references, bounded calls/tokens/cost policy, data-redaction rules, and dedicated credential handling. Environment credentials must not be written into artifacts.

Judge output would be evaluation evidence, not proof of correctness. It needs calibration against human-scored examples, failure/injection cases, and review of disagreements. Deterministic checks should remain authoritative for schema, authorization, and other objectively testable behavior. Model/API-based judging can incur charges and must not silently run for community pull requests.

No placeholder judge configuration was added that would imply this functionality works. See [manual evaluation](README.md) for the supported workflow.
