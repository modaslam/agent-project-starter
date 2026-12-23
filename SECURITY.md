# Security policy

## Supported scope

Security fixes target the current default branch. Tagged snapshots and derived projects are not maintained separately unless a maintainer explicitly establishes a support policy. This starter contains repository tooling and instructions, not a deployed agent security boundary.

## Report a vulnerability

Use this repository's GitHub **Security → Advisories → Report a vulnerability** route. Include the affected commit, a minimal synthetic reproduction, impact, and affected configuration. Do not include live credentials or personal data.

If that option is not shown, open an issue titled “Request private security contact” with no exploit details or sensitive attachments. Wait for a private channel before sharing details. There is no guaranteed response time.

## Repository-owner setup

In your own repository, enable GitHub private vulnerability reporting and monitor its notifications. Configure branch protections and review the available secret-scanning/push-protection settings for your repository. See [GitHub readiness](docs/GITHUB.md).

## Trust boundaries

Review third-party skills, scripts, dependencies, MCP servers, and CI changes before running them. Tool permissions and authorization must be enforced by the harness/runtime. Logs and retrieved documents are untrusted data. Never run live-service tests against the fictional fixtures or publish unsanitized transcripts.
