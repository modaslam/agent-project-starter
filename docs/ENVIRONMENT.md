# Local provider environment

The project environment loader reads `.env` without executing shell code. By default, exported environment variables override file values, including empty values. Use Studio → Providers to set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Demo needs no key. Select a model in the agent configuration separately.

On **Providers**, you can save, replace, or remove the key Studio uses. When Studio inherits a system key, replacing it saves a project key and removing it disables the inherited key for Studio. **Use system key** restores the default priority. These project-level choices persist across Studio restarts and leave the operating system credential and other applications unaffected. Studio edits only the selected provider's assignments in `.env` and keeps keys write-only. Credential presence does not prove validity or model access.

The file is plaintext, gitignored, and written with restrictive POSIX permissions when managed through Studio. Windows permissions are inherited from the local directory. Protect it and your backups; never share or commit it. This is a trusted single-developer local workflow, not a hosted secret vault. Keep Studio loopback-only. If `.env` is malformed, duplicated, oversized or symlinked, repair it locally before editing in Studio.
