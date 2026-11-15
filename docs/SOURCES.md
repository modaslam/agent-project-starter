# Sources and scope

Reviewed 2026-11-13. These primary sources define loading conventions; the repository layout around knowledge, work, and evaluation is this starter's engineering design.

- Agent Skills specification: https://agentskills.io/specification — SKILL.md format, name/description, optional resources, progressive disclosure.
- OpenAI skills: https://developers.openai.com/codex/skills/ (currently redirects to https://learn.chatgpt.com/docs/build-skills) — repository `.agents/skills` discovery and selective loading.
- OpenAI instructions: https://developers.openai.com/codex/guides/agents-md/ (currently redirects to https://learn.chatgpt.com/docs/agent-configuration/agents-md) — AGENTS.md and scope.
- Claude Code skills: https://code.claude.com/docs/en/skills — `.claude/skills`, product-specific fields, and platform differences.
- Claude Code memory: https://code.claude.com/docs/en/memory — CLAUDE.md imports, direct AGENTS.md support in some versions, and compatibility fallback.

Recheck these sources when upgrading harnesses. The compatibility record must distinguish reviewed documentation from tests actually executed. No particular SDK, orchestrator, vector database, or multi-agent architecture is necessary for this foundation.

GitHub readiness sources reviewed for this update:

- MIT license text: https://choosealicense.com/licenses/mit/
- GitHub private reporting: https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository
- Setup Python v6.3.0: https://github.com/actions/setup-python/releases/tag/v6.3.0
- Checkout v6.0.2: https://github.com/actions/checkout/releases/tag/v6.0.2
- PyYAML 6.0.3: https://github.com/yaml/pyyaml/releases/tag/6.0.3 and published distribution hashes at https://pypi.org/pypi/PyYAML/6.0.3/json

Individual-agent adapter references reviewed 2026-11-13:

- OpenAI Responses function calling: https://developers.openai.com/api/docs/guides/function-calling
- Claude Messages client tools: https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools

Adapters use direct HTTPS JSON and are validated with offline transport mocks. Live API compatibility is not established by documentation review.

Polishing references reviewed 2026-11-15: https://docs.astral.sh/ruff/configuration/ ; https://github.com/microsoft/pyright ; https://developers.openai.com/api/docs/guides/error-codes ; https://platform.claude.com/docs/en/api/errors .
