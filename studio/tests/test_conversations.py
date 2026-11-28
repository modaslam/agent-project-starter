import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio.backend.conversations import Conversations
from studio.backend.history import History
from studio.backend.management import ManagementError
from studio.backend.models import (
    ConversationChange,
    ConversationCreate,
    ConversationSend,
    PlaygroundRun,
)
from studio.backend.playground import Playground


class ConversationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.history = History(self.root)
        self.notebooks = Conversations(self.root, self.history)
        env = patch.dict("os.environ", {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def save(self, ident, agent="text-assistant"):
        self.history.save(
            PlaygroundRun(
                run_id=ident,
                agent=agent,
                provider="demo",
                model=None,
                status="COMPLETED",
                history_saved=True,
                response="Fixture answer",
                events=[],
            ),
            "Fixture prompt",
        )

    def test_archive_restore_delete_and_history_independence(self):
        self.save("a" * 32)
        thread = self.notebooks.create(
            ConversationCreate(agent="text-assistant", title="Notes", run_id="a" * 32)
        )
        self.history.delete("a" * 32)
        restarted = Conversations(self.root, History(self.root))
        self.assertEqual(restarted.get(thread.id).runs[0].prompt, "Fixture prompt")
        archived = restarted.change(
            thread.id, ConversationChange(action="archive", revision=thread.revision)
        )
        assert archived is not None
        self.assertTrue(archived.archived)
        with self.assertRaises(ManagementError):
            restarted.change(
                thread.id,
                ConversationChange(action="rename", revision=archived.revision, title="Other"),
            )
        restored = restarted.change(
            thread.id, ConversationChange(action="restore", revision=archived.revision)
        )
        assert restored is not None
        with self.assertRaises(ManagementError):
            restarted.change(
                thread.id,
                ConversationChange(
                    action="delete", revision=restored.revision, confirmation="wrong"
                ),
            )
        self.assertIsNone(
            restarted.change(
                thread.id,
                ConversationChange(
                    action="delete", revision=restored.revision, confirmation="Notes"
                ),
            )
        )
        self.assertEqual(restarted.list().threads, [])

    def test_append_agent_isolation_dedup_and_stale_revision(self):
        self.save("a" * 32)
        self.save("b" * 32, "diagnostics")
        thread = self.notebooks.create(ConversationCreate(agent="text-assistant", title="Notes"))
        with self.assertRaises(ManagementError):
            self.notebooks.change(
                thread.id,
                ConversationChange(action="append", revision=thread.revision, run_id="b" * 32),
            )
        updated = self.notebooks.change(
            thread.id,
            ConversationChange(action="append", revision=thread.revision, run_id="a" * 32),
        )
        assert updated is not None
        self.assertEqual(updated.run_count, 1)
        with self.assertRaises(ManagementError):
            self.notebooks.change(
                thread.id,
                ConversationChange(action="rename", revision=thread.revision, title="Old"),
            )
        with self.assertRaises(ManagementError):
            self.notebooks.change(
                thread.id,
                ConversationChange(action="append", revision=updated.revision, run_id="a" * 32),
            )
        self.assertEqual(self.notebooks.get(thread.id), updated)

    def test_interrupted_turn_remains_visible_but_is_not_replayed(self):
        from runtime.definitions import ROOT

        instructions = self.root / "runtime/agents/text.md"
        instructions.parent.mkdir(parents=True)
        instructions.write_text(
            (ROOT / "runtime/agents/text.md").read_text(encoding="utf-8"), encoding="utf-8"
        )
        playground = Playground(self.root)
        thread = self.notebooks.create(ConversationCreate(agent="text-assistant", title="Chat"))
        plan = playground.plan(thread.agent)
        request = ConversationSend(
            revision=thread.revision,
            plan_revision=plan.revision,
            prompt="Lost question",
            approve_paid=False,
        )
        with patch("studio.backend.conversations.text_turn", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.notebooks.send(thread.id, request, playground)
        restarted = Conversations(self.root, History(self.root))
        latest = restarted.get(thread.id)
        self.assertEqual(latest.runs[0].run.outcome, "INTERRUPTED")
        self.assertEqual(latest.runs[0].prompt, "Lost question")
        playground = Playground(self.root)
        plan = playground.plan(thread.agent)
        request = ConversationSend(
            revision=latest.revision,
            plan_revision=plan.revision,
            prompt="New question",
            approve_paid=False,
        )
        with patch(
            "studio.backend.conversations.text_turn", return_value=("COMPLETED", "Answer", {})
        ) as execute:
            finished = restarted.send(thread.id, request, playground)
        self.assertEqual(execute.call_args.args[1], [{"role": "user", "content": "New question"}])
        self.assertEqual(finished.run_count, 2)
        self.assertEqual(finished.runs[1].run.response, "Answer")
