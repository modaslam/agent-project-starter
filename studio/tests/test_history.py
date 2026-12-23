"""Offline archive policy, compatibility, and transactional regressions."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from runtime.storage import SQLiteStore
from studio.backend.history import PATH, PREFIX, History
from studio.backend.management import ManagementError
from studio.backend.models import (
    ArchiveBundle,
    HistorySettings,
    PlaygroundEvent,
    PlaygroundRun,
    RunRecord,
)


def run(number: int) -> PlaygroundRun:
    return PlaygroundRun(
        run_id=f"{number:032x}",
        agent="text-assistant",
        provider="demo",
        model=None,
        status="COMPLETED",
        response="Offline response",
        history_saved=True,
        events=[PlaygroundEvent(stage="finished", elapsed_ms=2.0)],
    )


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.history = History(self.root)

    def ids(self):
        listing = self.history.list()
        return ([r.run_id for r in listing.runs], [r.run_id for r in listing.archived_runs])

    def test_batch_move_preserves_records_and_is_atomic(self):
        self.history.save(run(1), "One")
        self.history.save(run(2), "Two")
        original = self.history.detail(run(1).run_id)
        with self.assertRaises(ManagementError):
            self.history.archive([run(1).run_id, run(3).run_id])
        self.assertEqual(len(self.ids()[0]), 2)
        self.history.archive([run(1).run_id, run(2).run_id, run(1).run_id])
        self.assertEqual(self.ids()[0], [])
        self.assertEqual(len(self.ids()[1]), 2)
        self.assertEqual(History(self.root).detail(run(1).run_id), original)
        self.assertIsNone(self.history.latest())

    def test_capacity_policy_and_restart(self):
        self.history.update_settings(HistorySettings(capacity=1, auto_archive=True))
        self.history.save(run(1), "One")
        self.history.preflight()
        self.history.save(run(2), "Two")
        self.assertEqual(self.ids(), ([run(2).run_id], [run(1).run_id]))
        listing = History(self.root).list()
        self.assertEqual(listing.capacity, 1)
        self.assertTrue(listing.auto_archive)

    def test_expired_legacy_record_archived_after_downtime(self):
        self.history.update_settings(HistorySettings(retention_days=1, auto_archive=True))
        record = RunRecord(
            saved_at=(datetime.now(timezone.utc) - timedelta(days=2)).isoformat(),
            prompt="Legacy",
            run=run(1),
        )
        store = SQLiteStore(self.root / PATH)
        try:
            legacy = record.model_dump(mode="json")
            del legacy["run"]["response_format"]
            store.put(PREFIX + run(1).run_id, legacy, expected=0, ttl=-1)
        finally:
            store.close()
        self.assertEqual(self.ids(), ([], [run(1).run_id]))
        self.assertEqual(self.history.detail(run(1).run_id), record)

    def test_default_history_blocks_overflow_and_does_not_archive(self):
        self.history.update_settings(HistorySettings(capacity=1))
        self.history.save(run(1), "One")
        with self.assertRaises(ManagementError):
            self.history.preflight()
        self.assertEqual(self.ids(), ([run(1).run_id], []))

    def test_archive_full_does_not_discard_runs(self):
        self.history.update_settings(HistorySettings(capacity=1, auto_archive=True))
        self.history.save(run(1), "One")
        self.history.save(run(2), "Two")
        with patch("studio.backend.history.ARCHIVE_CAPACITY", 1):
            with self.assertRaises(ManagementError):
                self.history.preflight()
            self.assertEqual(self.ids(), ([run(2).run_id], [run(1).run_id]))
            self.history.delete(run(1).run_id)
            self.history.preflight()
            self.assertEqual(self.ids(), ([], [run(2).run_id]))

    def test_round_trip_deduplicates_and_rejects_conflicting_or_active_records(self):
        self.history.save(run(1), "One")
        self.history.archive([run(1).run_id])
        bundle = self.history.export([run(1).run_id])
        self.history.import_bundle(bundle)
        self.assertEqual(len(self.ids()[1]), 1)
        new = bundle.records[0].model_copy(update={"run": run(2)})
        conflict = bundle.records[0].model_copy(update={"prompt": "Different"})
        with self.assertRaises(ManagementError):
            self.history.import_bundle(ArchiveBundle(version=1, records=[new, conflict]))
        self.assertEqual(len(self.ids()[1]), 1)
        active = new.model_copy(update={"run": run(2).model_copy(update={"status": "RUNNING"})})
        with self.assertRaises(ManagementError):
            self.history.import_bundle(ArchiveBundle(version=1, records=[active]))
        self.history.import_bundle(ArchiveBundle(version=1, records=[new, new]))
        self.assertEqual(len(self.ids()[1]), 2)

    def test_settings_reduction_is_atomic_without_auto_archive(self):
        self.history.save(run(1), "One")
        self.history.save(run(2), "Two")
        with self.assertRaises(ManagementError):
            self.history.update_settings(HistorySettings(capacity=1))
        self.assertEqual(self.history.list().capacity, 200)
        self.assertEqual(len(self.ids()[0]), 2)
        self.history.update_settings(HistorySettings(capacity=1, auto_archive=True))
        self.assertEqual(self.ids(), ([run(2).run_id], [run(1).run_id]))

    def test_record_containing_a_saved_key_does_not_lock_other_history(self):
        self.history.save(run(1), "One")
        self.history.save(run(2), "Contains fixture-secret")
        self.history.save(run(3), "Contains fixture-secret")
        with patch(
            "studio.backend.history.environment", return_value={"OPENAI_API_KEY": "fixture-secret"}
        ):
            self.assertEqual(len(self.ids()[0]), 3)
            self.assertEqual(self.history.detail(run(1).run_id).prompt, "One")
            self.assertEqual(self.history.detail(run(2).run_id).prompt, "Contains [redacted]")
            self.history.archive([run(2).run_id])
            with self.assertRaises(ManagementError):
                self.history.export([run(2).run_id])
            self.assertIsNotNone(self.history.latest())
            self.history.delete(run(2).run_id)
            self.history.delete(run(3).run_id)
            self.assertEqual(self.ids(), ([run(1).run_id], []))

    def test_latest_run_hides_a_saved_key(self):
        self.history.save(run(1).model_copy(update={"response": "fixture-secret"}), "One")
        with patch(
            "studio.backend.history.environment", return_value={"OPENAI_API_KEY": "fixture-secret"}
        ):
            latest = self.history.latest()
        assert latest is not None
        self.assertEqual(latest.response, "[redacted]")

    def test_import_rejects_credentials_and_bad_timestamp(self):
        self.history.save(run(1), "One")
        self.history.archive([run(1).run_id])
        original = self.history.export([run(1).run_id]).records[0]
        invalid = original.model_copy(update={"saved_at": "not a timestamp", "run": run(2)})
        with self.assertRaises(ManagementError):
            self.history.import_bundle(ArchiveBundle(version=1, records=[invalid]))
        secret = original.model_copy(update={"prompt": "fixture-secret", "run": run(2)})
        with patch(
            "studio.backend.history.environment", return_value={"OPENAI_API_KEY": "fixture-secret"}
        ):
            with self.assertRaises(ManagementError):
                self.history.import_bundle(ArchiveBundle(version=1, records=[secret]))
        self.assertEqual(self.ids(), ([], [run(1).run_id]))
