---
name: "update-knowledge"
description: "Update reviewed project knowledge from verified evidence. Use when explicitly asked to record a reusable project fact; exclude temporary task progress, secrets, and unverified assumptions."
---
# Update reviewed knowledge

1. Identify the exact claim, authoritative source, and intended knowledge file. Read `knowledge/maintenance.md` and the current file first.
2. Verify the claim against its source. If inaccessible or conflicting, state what remains unknown; do not promote the claim as verified.
3. Remove credentials, unnecessary personal data, and copied raw logs. Put transient progress in a handoff rather than shared knowledge.
4. Update the smallest relevant section. Record owner, provenance, review date, status, and review trigger; preserve unrelated facts.
5. Update `knowledge/index.md` when adding or moving a source. Keep one authoritative summary rather than duplicating it across skills.
6. Run `.venv/bin/python scripts/project.py check` (Windows: `.\.venv\Scripts\python.exe scripts/project.py check`). Report the factual change, source, and validation. Do not claim a runtime or external system was updated.
