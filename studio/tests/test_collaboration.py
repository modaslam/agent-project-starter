"""Offline contribution recovery and scope invariants."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from runtime.definitions import ROOT
from studio.backend.collaboration import Collaborations
from studio.backend.management import ManagementError
from studio.backend.models import CollaborationAssignment, CollaborationCreate, CollaborationRun
from studio.backend.playground import Playground


class CollaborationTests(unittest.TestCase):
    def test_interrupted_attempt_is_persisted_and_cannot_be_replayed(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {}, clear=True):
            root = Path(folder).resolve()
            instructions = root / "runtime/agents/text.md"
            instructions.parent.mkdir(parents=True)
            instructions.write_text(
                (ROOT / "runtime/agents/text.md").read_text(encoding="utf-8"), encoding="utf-8"
            )
            playground = Playground(root)
            collaborations = Collaborations(root, playground)
            session = collaborations.create(
                CollaborationCreate(
                    title="Writing",
                    objective="Improve a paragraph",
                    assignments=[
                        CollaborationAssignment(
                            agent="text-assistant", role="Author", responsibility="Draft"
                        ),
                        CollaborationAssignment(
                            agent="text-assistant", role="Reviewer", responsibility="Review"
                        ),
                    ],
                )
            )
            plan = playground.plan("text-assistant")
            request = CollaborationRun(
                revision=session.revision,
                plan_revision=plan.revision,
                member=0,
                prompt="Write a paragraph",
                approve_paid=False,
            )
            with patch("studio.backend.collaboration.text_turn", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    collaborations.contribute(session.id, request)
            restarted = Collaborations(root, Playground(root))
            latest = restarted.get(session.id)
            record = latest.members[0].record
            assert record is not None
            self.assertEqual(record.run.outcome, "INTERRUPTED")
            self.assertIsNone(latest.members[1].record)
            request.revision = latest.revision
            request.plan_revision = restarted.playground.plan("text-assistant").revision
            with patch("studio.backend.collaboration.text_turn") as execute:
                with self.assertRaises(ManagementError):
                    restarted.contribute(session.id, request)
                execute.assert_not_called()
