# Local provider environment

The runtime reads project-root `.env` without executing shell code. Exported environment variables override file values, including empty values. Copy `.env.example` locally or use Studio → Providers to set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Demo needs no key. Select a model in the agent configuration separately.

Studio stores only the selected assignment in `.env`; unrelated assignments and comments are preserved. Keys are write-only in the UI. Removing a local key does not revoke it at the provider. Exported keys must be edited outside Studio and the server restarted to inherit changes. Credential presence does not prove validity or model access.

The file is plaintext, gitignored, and written with restrictive POSIX permissions when managed through Studio. Windows permissions are inherited from the local directory. Protect it and your backups; never share or commit it. This is a trusted single-developer local workflow, not a hosted secret vault. Keep Studio loopback-only. If `.env` is malformed, duplicated, oversized or symlinked, repair it locally before editing in Studio.
