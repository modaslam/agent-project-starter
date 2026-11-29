"""Bounded local reference notes and deterministic offline lexical search."""

import json
import os
import re
import secrets
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from runtime.definitions import project_file
from runtime.environment import environment

from .management import ManagementError, atomic_replace, bounded, reject_credentials, revision
from .models import (
    ChunkingSettings,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeEdit,
    KnowledgeHit,
    KnowledgeRemove,
    KnowledgeResults,
)
from .service import agent_names

MAX_BYTES = 131072
MAX_DOCUMENTS = 24


def location(root: Path, name: str) -> Path:
    if name not in agent_names(root):
        raise ManagementError("Agent not found", 404)
    return project_file(root, f".agent-state/studio-knowledge/{name}.json")


def load(root: Path, name: str) -> tuple[Path, bytes | None, KnowledgeCollection]:
    path = location(root, name)
    raw = bounded(path, MAX_BYTES) if path.exists() else None
    records = json.loads(raw) if raw is not None else []
    if not isinstance(records, list) or len(records) > MAX_DOCUMENTS:
        raise ManagementError("Invalid local knowledge collection", 409)
    documents = [KnowledgeDocument.model_validate(item) for item in records]
    if len({doc.id for doc in documents}) != len(documents):
        raise ManagementError("Duplicate knowledge document IDs", 409)
    env = environment(root)
    for doc in documents:
        reject_credentials(
            "\n".join((doc.title, doc.source, doc.text, doc.collection_name or "")), env
        )
    return path, raw, KnowledgeCollection(revision=revision(raw or b""), documents=documents)


def collection(root: Path, name: str) -> KnowledgeCollection:
    return load(root, name)[2]


def collection_names(documents: list[KnowledgeDocument]) -> dict[str, str]:
    names: dict[str, str] = {}
    for document in documents:
        if document.collection_name:
            names.setdefault(document.collection_name.casefold(), document.collection_name)
    return names


def matches_collection(document: KnowledgeDocument, name: str | None) -> bool:
    return name is None or (document.collection_name or "").casefold() == name.casefold()


def serialized(docs: list[KnowledgeDocument]) -> bytes:
    content = (
        json.dumps(
            [doc.model_dump(exclude_none=True) for doc in docs], ensure_ascii=False, indent=2
        )
        + "\n"
    ).encode("utf-8")
    if len(content) > MAX_BYTES or len(docs) > MAX_DOCUMENTS:
        raise ManagementError(
            "Knowledge collection exceeds local capacity; remove or shorten a document", 409
        )
    return content


def persist(root: Path, path: Path, raw: bytes | None, docs: list[KnowledgeDocument]) -> None:
    content = serialized(docs)
    if raw is not None:
        atomic_replace(path, content, raw)
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    project_file(root, path.relative_to(root).as_posix())
    fd, temp_name = tempfile.mkstemp(prefix=".knowledge-", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.link(temp, path)  # Do not overwrite a concurrently created collection.
    finally:
        temp.unlink(missing_ok=True)


def update(root: Path, name: str, edit: KnowledgeEdit | KnowledgeRemove) -> KnowledgeCollection:
    path, raw, current = load(root, name)
    if edit.revision != current.revision:
        raise ManagementError("Knowledge changed; refresh before editing", 409)
    docs = list(current.documents)
    existing = next((i for i, doc in enumerate(docs) if doc.id == edit.id), None)
    if edit.id is not None and existing is None:
        raise ManagementError("Knowledge document not found", 404)
    if isinstance(edit, KnowledgeRemove):
        assert existing is not None
        docs.pop(existing)
    else:
        title, source, text = edit.title.strip(), edit.source.strip(), edit.text.strip()
        if not all((title, source, text)) or any("\0" in value for value in (title, source, text)):
            raise ManagementError("Enter a title, source and nonempty document text")
        group = edit.collection_name
        if existing is not None and "collection_name" not in edit.model_fields_set:
            group = docs[existing].collection_name
        if group:
            group = collection_names(docs).get(group.casefold(), group)
        reject_credentials("\n".join((title, source, text, group or "")), environment(root))
        doc = KnowledgeDocument(
            id=edit.id or secrets.token_hex(16),
            title=title,
            source=source,
            text=text,
            collection_name=group,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        if existing is None:
            docs.append(doc)
        else:
            docs[existing] = doc
    persist(root, path, raw, docs)
    return collection(root, name)


def terms(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.casefold()))


def document_windows(text: str, settings: ChunkingSettings):
    for offset in range(0, len(text), settings.size - settings.overlap):
        excerpt = text[offset : offset + settings.size]
        if excerpt.strip():
            yield offset, excerpt


def search(
    root: Path,
    name: str,
    query: str,
    collection_name: str | None = None,
    limit: int = 8,
    chunking: ChunkingSettings | None = None,
) -> KnowledgeResults:
    reject_credentials("\n".join((query, collection_name or "")), environment(root))
    wanted = terms(query)
    if not wanted:
        raise ManagementError("Enter a search term")
    hits = []
    settings = chunking or ChunkingSettings()
    for doc in collection(root, name).documents:
        if not matches_collection(doc, collection_name):
            continue
        best = None
        for _, excerpt in document_windows(doc.text, settings):
            score = len(wanted & terms(excerpt))
            if score and (best is None or score > best[0]):
                best = (score, excerpt)
        if best:
            hits.append(
                KnowledgeHit(
                    id=doc.id,
                    title=doc.title,
                    source=doc.source,
                    excerpt=best[1],
                    matched_terms=best[0],
                    collection_name=doc.collection_name,
                )
            )
    hits.sort(key=lambda hit: (-hit.matched_terms, hit.title.casefold(), hit.id))
    return KnowledgeResults(hits=hits[:limit])
