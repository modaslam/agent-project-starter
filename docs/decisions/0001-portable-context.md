# ADR 0001: Share procedures, adapt loading

Status: accepted for the starter
Date: 2026-11-13
Owner: starter maintainer

## Context

Team members choose different harnesses and models. Copying independently maintained instructions creates drift. Depending on symlinks complicates Windows checkout and archive distribution.

## Decision

Use root AGENTS.md as shared instructions, with a CLAUDE.md import. Author project skills in .agents/skills and generate byte-identical .claude/skills copies. Commit generated copies and a content manifest; CI verifies them. Use the common Agent Skills name/description subset. Keep knowledge and handoffs in ordinary reviewed text files.

## Consequences

Two physical skill copies exist, with one editable source. A Python tool is needed after edits. Native harness behaviors still require testing. Permissions stay in the harness; deployed API agents require a separate runtime. Start with file search and an index; add retrieval infrastructure only when corpus size, freshness, and measured retrieval failures justify it.
