# Knowledge maintenance

Status: starter policy
Owner: project maintainer (assign on adoption)
Source: ADR 0001
Last reviewed: 2026-11-13
Review trigger: project adoption or knowledge workflow change

Give each factual source a title, owner, provenance/source link, last review date, status, and review trigger or expiry. Separate verified facts, assumptions, and examples. Review time-sensitive facts against current authoritative sources before acting.

Use concise summaries with links to contracts/code rather than duplicated documentation. Store credentials in secret management, private scratch in ignored work/local, and durable reviewed decisions in docs/decisions. Do not commit raw personal data or full logs merely to give an agent memory.

Session notes are not established knowledge. Promote only a verified, reusable finding after removing sensitive data and recording provenance. A conflicting fact requires verification; a newer timestamp alone does not establish authority.

Begin with text search and the index. If retrieval becomes necessary, version the corpus/index, enforce document-level access controls before retrieval, retain provenance and deletion/expiry handling, and evaluate retrieval recall and answer grounding. Embeddings do not create permission boundaries.
