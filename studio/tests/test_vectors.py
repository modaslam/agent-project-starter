"""Offline vector index and corpus-context retrieval regression tests."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio.backend import knowledge, vectors
from studio.backend.management import ManagementError
from studio.backend.models import (
    KnowledgeEdit,
    KnowledgeIndexChange,
    KnowledgeRemove,
    KnowledgeRetrieval,
)


class VectorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.name = "text-assistant"
        env = patch.dict("os.environ", {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def add(self, title: str, text: str, name: str | None = None):
        agent = name or self.name
        current = knowledge.collection(self.root, agent)
        return knowledge.update(
            self.root,
            agent,
            KnowledgeEdit(
                revision=current.revision,
                title=title,
                source="Synthetic test note",
                text=text,
            ),
        )

    def change(self, action):
        current = knowledge.collection(self.root, self.name)
        return vectors.change(
            self.root, self.name, KnowledgeIndexChange(revision=current.revision, action=action)
        )

    def test_persisted_vector_search_can_find_related_corpus_terms(self):
        self.add("Policy", "Refund payment reimbursement receipt")
        self.add("Accounting", "Reimbursement receipt payment ledger")
        self.add("Garden", "Plant flowers garden sunshine")
        self.assertEqual(vectors.status(self.root, self.name).status, "missing")
        self.assertFalse((self.root / ".agent-state/studio-vectors").exists())
        with (
            patch("runtime.providers.get", side_effect=AssertionError("network")),
            patch("runtime.providers.post", side_effect=AssertionError("network")),
        ):
            index = self.change("rebuild")
            self.assertEqual(index.status, "ready")
            self.assertEqual(index.dimensions, 256)
            self.assertEqual(index.chunk_count, 3)
            self.assertEqual(vectors.status(self.root, self.name), index)
            semantic = vectors.search(
                self.root, self.name, KnowledgeRetrieval(query="refund", mode="semantic")
            )
            hybrid = vectors.search(
                self.root, self.name, KnowledgeRetrieval(query="refund", mode="hybrid")
            )
        self.assertEqual([hit.title for hit in semantic.hits], ["Policy", "Accounting"])
        self.assertEqual(semantic.hits[1].matched_terms, 0)
        self.assertEqual(hybrid.hits[0].title, "Policy")
        self.assertEqual(
            [hit.title for hit in knowledge.search(self.root, self.name, "refund").hits], ["Policy"]
        )
        self.assertEqual(
            vectors.search(
                self.root, self.name, KnowledgeRetrieval(query="unknownword", mode="semantic")
            ).hits,
            [],
        )
        self.assertTrue(all(0 <= hit.score <= 1 for hit in hybrid.hits))
        with vectors.store(self.root, self.name) as db:
            assert db is not None
            row = db.get(vectors.KEY)
            assert row is not None
            self.assertNotIn("Refund payment reimbursement receipt", str(row[1]))

    def test_stale_revision_never_returns_removed_document_and_clear_preserves_notes(self):
        current = self.add("Old", "refund receipt")
        ready = self.change("rebuild")
        knowledge.update(
            self.root,
            self.name,
            KnowledgeRemove(revision=current.revision, id=current.documents[0].id),
        )
        self.assertEqual(vectors.status(self.root, self.name).status, "stale")
        with self.assertRaises(ManagementError):
            vectors.search(self.root, self.name, KnowledgeRetrieval(query="refund", mode="hybrid"))
        with self.assertRaises(ManagementError):
            vectors.change(
                self.root,
                self.name,
                KnowledgeIndexChange(revision=ready.revision, action="rebuild"),
            )
        self.add("New", "garden notes")
        self.assertEqual(self.change("rebuild").document_count, 1)
        self.assertEqual(self.change("clear").status, "missing")
        self.assertEqual(knowledge.collection(self.root, self.name).documents[0].title, "New")

    def test_agent_isolation_and_invalid_index_rebuild(self):
        self.add("Private", "private example")
        self.add("Other", "other example", "diagnostics")
        self.change("rebuild")
        self.assertEqual(vectors.status(self.root, "diagnostics").status, "missing")
        with self.assertRaises(ManagementError):
            vectors.search(
                self.root, "diagnostics", KnowledgeRetrieval(query="private", mode="semantic")
            )
        with vectors.store(self.root, self.name) as db:
            assert db is not None
            row = db.get(vectors.KEY)
            assert row is not None
            db.put(vectors.KEY, {"invalid": True}, row[0], vectors.TTL)
        self.assertEqual(vectors.status(self.root, self.name).status, "invalid")
        self.assertEqual(self.change("rebuild").status, "ready")

    def test_chunk_windows_are_bounded_and_deterministic(self):
        self.add("Long", "water " * 2000)
        one = self.change("rebuild")
        self.assertEqual(one.chunk_count, 15)
        with vectors.store(self.root, self.name) as db:
            snapshot = vectors.snapshot(db)
        assert snapshot is not None
        self.assertEqual(snapshot.chunks[0].offset, 0)
        self.assertEqual(snapshot.chunks[1].offset, 800)
        self.assertEqual(len(snapshot.chunks[0].vector), 256)
        self.change("rebuild")
        with vectors.store(self.root, self.name) as db:
            second = vectors.snapshot(db)
        assert second is not None
        self.assertEqual(snapshot.chunks, second.chunks)
