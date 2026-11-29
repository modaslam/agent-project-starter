"""Private, bounded corpus-context vector retrieval using the existing SQLite store."""

import hashlib
import math
import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Iterator

from pydantic import BaseModel, ConfigDict, Field, field_validator

from runtime.definitions import project_file
from runtime.environment import environment
from runtime.storage import SQLiteStore

from . import knowledge
from .management import ManagementError, reject_credentials
from .models import (
    ChunkingSettings,
    KnowledgeChunkPreview,
    KnowledgeCollection,
    KnowledgeIndex,
    KnowledgeIndexChange,
    KnowledgeIndexPreview,
    KnowledgeRetrieval,
    RetrievalHit,
    RetrievalPreferences,
    RetrievalPreferencesEdit,
    RetrievalResults,
    RetrievalSettings,
)

DIMENSIONS = 256
ALGORITHM = "corpus-context-v1"
MAX_CHUNKS = knowledge.MAX_DOCUMENTS * 30
KEY = "index"
PREFERENCES_KEY = "retrieval-preferences"
TTL = 253402300799.0
STOP = frozenset(
    "a an and are as at be by for from has have how i in is it of on or that the this to was were what when where which who will with you your".split()
)


class Chunk(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    offset: int = Field(ge=0, le=12000)
    vector: list[Annotated[float, Field(ge=-1.001, le=1.001)]] = Field(
        min_length=DIMENSIONS, max_length=DIMENSIONS
    )


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    algorithm: str = Field(max_length=64)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    indexed_at: str = Field(max_length=40)
    document_count: int = Field(ge=0, le=knowledge.MAX_DOCUMENTS)
    chunks: list[Chunk] = Field(max_length=MAX_CHUNKS)
    chunking: ChunkingSettings = Field(default_factory=ChunkingSettings)

    @field_validator("indexed_at")
    @classmethod
    def valid_time(cls, value: str) -> str:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            raise ValueError("Invalid index timestamp")
        return parsed.isoformat()


def words(text: str) -> set[str]:
    return knowledge.terms(text) - STOP


def windows(
    collection: KnowledgeCollection, chunking: ChunkingSettings | None = None
) -> list[tuple[str, int, str]]:
    settings = chunking or ChunkingSettings()
    return [
        (doc.id, offset, text)
        for doc in collection.documents
        for offset, text in knowledge.document_windows(doc.text, settings)
    ]


def normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def preview_token(source_revision: str, settings: ChunkingSettings) -> str:
    return hashlib.sha256(
        f"{ALGORITHM}:{source_revision}:{settings.size}:{settings.overlap}".encode()
    ).hexdigest()


def preview(
    root: Path, name: str, chunking: ChunkingSettings | None = None
) -> KnowledgeIndexPreview:
    collection = knowledge.collection(root, name)
    settings = chunking or keyword_settings(root, name)[1]
    documents = {doc.id: doc for doc in collection.documents}
    return KnowledgeIndexPreview(
        revision=collection.revision,
        chunking=settings,
        preview_token=preview_token(collection.revision, settings),
        chunks=[
            KnowledgeChunkPreview(
                id=ident,
                title=documents[ident].title,
                source=documents[ident].source,
                offset=offset,
                text=text,
            )
            for ident, offset, text in windows(collection, settings)
        ],
    )


def weights(corpus: list[set[str]]) -> dict[str, float]:
    counts = Counter(word for terms in corpus for word in terms)
    return {word: 1 + math.log((len(corpus) + 1) / (count + 1)) for word, count in counts.items()}


def embed(terms: set[str], idf: dict[str, float]) -> list[float]:
    vector = [0.0] * DIMENSIONS
    for term in sorted(terms & idf.keys()):
        digest = hashlib.blake2b(term.encode(), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "big") % DIMENSIONS
        vector[bucket] += idf[term] * (1 if digest[4] & 1 else -1)
    return normalize(vector)


@contextmanager
def store(root: Path, name: str, create: bool = False) -> Iterator[SQLiteStore | None]:
    knowledge.location(root, name)  # Authoritative active-agent/name check.
    path = project_file(root, f".agent-state/studio-vectors/{name}.sqlite3")
    if not path.exists() and not create:
        yield None
        return
    if path.exists() and not path.is_file():
        raise ManagementError("Invalid local vector index file", 409)
    db = SQLiteStore(path)
    try:
        yield db
    finally:
        db.close()


def snapshot(db: SQLiteStore | None) -> Snapshot | None:
    row = db.get(KEY) if db else None
    return Snapshot.model_validate(row[1]) if row else None


def preferences(db: SQLiteStore | None) -> RetrievalPreferences:
    row = db.get(PREFERENCES_KEY) if db else None
    return RetrievalPreferences(
        revision=row[0] if row else None,
        settings=RetrievalSettings.model_validate(row[1]) if row else RetrievalSettings(),
    )


def stored_chunking(db: SQLiteStore | None) -> ChunkingSettings:
    row = db.get(KEY) if db else None
    return (
        ChunkingSettings.model_validate(row[1].get("chunking", {})) if row else ChunkingSettings()
    )


def keyword_settings(root: Path, name: str) -> tuple[RetrievalPreferences, ChunkingSettings]:
    """Keep keyword search available when the vector database cannot be read."""
    try:
        with store(root, name) as db:
            retrieval = preferences(db)
            try:
                return retrieval, stored_chunking(db)
            except (ValueError, AttributeError, sqlite3.Error):
                return retrieval, ChunkingSettings()
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        return preferences(None), ChunkingSettings()


def save_preferences(root: Path, name: str, edit: RetrievalPreferencesEdit) -> RetrievalPreferences:
    with store(root, name, create=True) as db:
        assert db is not None
        if preferences(db).revision != edit.revision:
            raise ManagementError("Retrieval settings changed; refresh before saving", 409)
        revision = db.put(
            PREFERENCES_KEY, edit.settings.model_dump(mode="json"), edit.revision or 0, TTL
        )
        return RetrievalPreferences(revision=revision, settings=edit.settings)


def describe(
    collection: KnowledgeCollection,
    index: Snapshot | None,
    settings: RetrievalPreferences,
    invalid: bool = False,
) -> KnowledgeIndex:
    return KnowledgeIndex(
        status="invalid"
        if invalid
        else "missing"
        if index is None
        else "ready"
        if index.algorithm == ALGORITHM and index.revision == collection.revision
        else "stale",
        revision=collection.revision,
        indexed_revision=index.revision if index else None,
        indexed_at=index.indexed_at if index else None,
        document_count=index.document_count if index else 0,
        chunk_count=len(index.chunks) if index else 0,
        dimensions=DIMENSIONS,
        algorithm=ALGORITHM,
        collections=sorted(
            knowledge.collection_names(collection.documents).values(), key=str.casefold
        ),
        retrieval_preferences=settings,
        chunking=index.chunking if index else ChunkingSettings(),
    )


def status(root: Path, name: str) -> KnowledgeIndex:
    collection = knowledge.collection(root, name)
    with store(root, name) as db:
        settings = preferences(db)
        try:
            return describe(collection, snapshot(db), settings)
        except ValueError:
            return describe(collection, None, settings, invalid=True)


def change(root: Path, name: str, request: KnowledgeIndexChange) -> KnowledgeIndex:
    collection = knowledge.collection(root, name)
    if request.revision != collection.revision:
        raise ManagementError("Knowledge changed; refresh before changing the index", 409)
    index = None
    if request.action == "rebuild":
        chunking = request.chunking or keyword_settings(root, name)[1]
        if (
            request.chunking is not None or request.preview_token is not None
        ) and request.preview_token != preview_token(collection.revision, chunking):
            raise ManagementError("Preview the selected chunking settings before rebuilding", 409)
        chunks = windows(collection, chunking)
        corpus = [words(text) for _, _, text in chunks]
        idf = weights(corpus)
        index = Snapshot(
            algorithm=ALGORITHM,
            revision=collection.revision,
            indexed_at=datetime.now(timezone.utc).isoformat(),
            document_count=len(collection.documents),
            chunking=chunking,
            chunks=[
                Chunk(id=ident, offset=offset, vector=embed(terms, idf))
                for (ident, offset, _), terms in zip(chunks, corpus, strict=True)
            ],
        )
    with store(root, name, create=index is not None) as db:
        settings = preferences(db)
        if db:
            row = db.get(KEY)
            if knowledge.collection(root, name).revision != collection.revision:
                raise ManagementError("Knowledge changed while indexing; retry", 409)
            if index:
                db.put(KEY, index.model_dump(mode="json"), row[0] if row else 0, TTL)
            elif row:
                db.delete(KEY, row[0])
    return describe(collection, index, settings)


def search(root: Path, name: str, request: KnowledgeRetrieval) -> RetrievalResults:
    reject_credentials("\n".join((request.query, request.collection_name or "")), environment(root))
    collection = knowledge.collection(root, name)
    with store(root, name) as db:
        index = snapshot(db)
        settings = preferences(db).settings
    if not index or index.revision != collection.revision or index.algorithm != ALGORITHM:
        raise ManagementError("Build or rebuild the local vector index before searching", 409)
    chunks = windows(collection, index.chunking)
    if [(chunk.id, chunk.offset) for chunk in index.chunks] != [
        (ident, offset) for ident, offset, _ in chunks
    ]:
        raise ManagementError("Vector index does not match its source documents; rebuild it", 409)
    corpus = [words(text) for _, _, text in chunks]
    idf = weights(corpus)
    docs = {
        doc.id: doc
        for doc in collection.documents
        if knowledge.matches_collection(doc, request.collection_name)
    }
    scoped_terms = [
        terms for (ident, _, _), terms in zip(chunks, corpus, strict=True) if ident in docs
    ]
    wanted = words(request.query).intersection(set().union(*scoped_terms))
    if not wanted:
        return RetrievalResults(hits=[])
    # Distributional query expansion: related terms are learned from the local
    # chunks containing query words. No external vocabulary or model is used.
    context: Counter[str] = Counter()
    for terms in scoped_terms:
        overlap = len(wanted & terms)
        if overlap:
            context.update({term: overlap for term in terms - wanted})
    related = {
        term for term, _ in sorted(context.items(), key=lambda item: (-item[1], item[0]))[:64]
    }
    direct = embed(wanted, idf)
    expanded = embed(related, idf)
    query = normalize([0.65 * a + 0.35 * b for a, b in zip(direct, expanded, strict=True)])
    best: dict[str, RetrievalHit] = {}
    weight = (
        request.semantic_weight if request.semantic_weight is not None else settings.semantic_weight
    )
    for chunk, (_, _, excerpt), terms in zip(index.chunks, chunks, corpus, strict=True):
        if chunk.id not in docs or not terms & (wanted | related):
            continue
        similarity = max(
            0.0, min(1.0, sum(a * b for a, b in zip(query, chunk.vector, strict=True)))
        )
        matched = len(wanted & terms)
        score = (
            similarity
            if request.mode == "semantic"
            else (weight / 100) * similarity + ((100 - weight) / 100) * matched / len(wanted)
        )
        if score <= 0.05:
            continue
        doc = docs[chunk.id]
        hit = RetrievalHit(
            id=doc.id,
            title=doc.title,
            source=doc.source,
            excerpt=excerpt,
            matched_terms=matched,
            collection_name=doc.collection_name,
            similarity=similarity,
            score=score,
            offset=chunk.offset,
        )
        previous = best.get(doc.id)
        if previous is None or hit.score > previous.score:
            best[doc.id] = hit
    return RetrievalResults(
        hits=sorted(best.values(), key=lambda hit: (-hit.score, hit.title.casefold(), hit.id))[
            : request.limit or settings.limit
        ]
    )
