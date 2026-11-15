"""Durability, isolation, expiry, concurrency, and interrupted-loop regressions."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.agent import run
from runtime.config import settings
from runtime.providers import DemoProvider
from runtime.sessions import namespace, run_session
from runtime.storage import MemoryStore, SQLiteStore, StateError, Store

ROOT = Path(__file__).resolve().parents[1]


if TYPE_CHECKING:
    _StorageTestBase = unittest.TestCase
else:
    _StorageTestBase = object


class StorageContract(_StorageTestBase):
    store: Store

    def test_roundtrip_and_copy(self):
        version = self.store.put("key", {"a": 1}, 0, 60)
        row = self.store.get("key")
        assert row is not None
        row[1]["a"] = 99
        self.assertEqual(self.store.get("key"), (version, {"a": 1}))

    def test_stale_write_rejected(self):
        v = self.store.put("key", {}, 0, 60)
        self.store.put("key", {"new": True}, v, 60)
        with self.assertRaises(StateError):
            self.store.put("key", {}, v, 60)

    def test_expired_record_hidden(self):
        with patch("runtime.storage.time.time", return_value=100):
            self.store.put("key", {}, 0, 10)
        with patch("runtime.storage.time.time", return_value=111):
            self.assertIsNone(self.store.get("key"))

    def test_lease_is_exclusive(self):
        self.store.acquire("key", "first", 60)
        with self.assertRaises(StateError):
            self.store.acquire("key", "second", 60)
        self.store.release("key", "wrong")
        self.assertTrue(self.store.owns("key", "first"))
        self.store.release("key", "first")
        self.store.acquire("key", "second", 60)

    def test_expired_lease_recoverable(self):
        with patch("runtime.storage.time.time", return_value=100):
            self.store.acquire("key", "first", 10)
        with patch("runtime.storage.time.time", return_value=111):
            self.store.acquire("key", "second", 10)
            self.assertFalse(self.store.owns("key", "first"))

    def test_scope_isolation(self):
        a = namespace("p", "alice", "a", "session") + "same"
        b = namespace("p", "bob", "a", "session") + "same"
        self.store.put(a, {"private": 1}, 0, 60)
        self.assertIsNone(self.store.get(b))
        self.assertEqual(self.store.keys(namespace("p", "bob", "a", "session")), [])

    def test_delete_uses_revision(self):
        v = self.store.put("key", {}, 0, 60)
        with self.assertRaises(StateError):
            self.store.delete("key", 0)
        self.store.delete("key", v)
        self.assertIsNone(self.store.get("key"))

    def test_purge_does_not_delete_live_records(self):
        self.store.put("scope:live", {}, 0, 60)
        self.store.purge("scope:")
        self.assertIsNotNone(self.store.get("scope:live"))


class MemoryTests(StorageContract, unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()


class SQLiteTests(StorageContract, unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.store = SQLiteStore(self.path)
        self.addCleanup(lambda: self.store.close())

    def test_reopen_persists(self):
        v = self.store.put("key", {"persisted": True}, 0, 60)
        self.store.close()
        self.store = SQLiteStore(self.path)
        self.assertEqual(self.store.get("key"), (v, {"persisted": True}))

    def test_second_connection_observes_lease(self):
        other = SQLiteStore(self.path)
        self.addCleanup(other.close)
        self.store.acquire("key", "first", 60)
        with self.assertRaises(StateError):
            other.acquire("key", "second", 60)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.binding = {
            "provider": "demo",
            "model": None,
            "prompt": "first",
            "limits": {"recover_read_only": False},
        }

    def test_completed_session_accepts_new_prompt(self):
        run_session(DemoProvider("payment-api"), self.store, "s", self.binding)
        binding = {**self.binding, "prompt": "second"}
        result = run_session(DemoProvider("payment-api"), self.store, "s", binding)
        self.assertEqual(result["status"], "COMPLETED")
        row = self.store.get("s")
        assert row is not None
        self.assertEqual(row[1]["history"][-1]["content"], "second")

    def test_provider_change_rejected(self):
        run_session(DemoProvider("payment-api"), self.store, "s", self.binding)
        with self.assertRaises(StateError):
            run_session(
                DemoProvider("payment-api"), self.store, "s", {**self.binding, "provider": "claude"}
            )

    def test_resume_missing_rejected(self):
        with self.assertRaises(StateError):
            run_session(DemoProvider("payment-api"), self.store, "s", self.binding, resume=True)

    def test_resume_completed_does_not_execute_again(self):
        first = run_session(DemoProvider("payment-api"), self.store, "s", self.binding)
        second = run_session(
            DemoProvider("payment-api"), self.store, "s", self.binding, resume=True
        )
        self.assertEqual(first, second)

    def test_snapshots_never_include_provider_key(self):
        class CredentialProvider(DemoProvider):
            key = "private-test-credential"

        provider = CredentialProvider("payment-api")
        run_session(provider, self.store, "s", self.binding)
        self.assertNotIn("private-test-credential", json.dumps(self.store.get("s")))

    def test_checkpoint_resume_after_completed_tool(self):
        saved = []

        class Interrupted(BaseException):
            pass

        def checkpoint(state):
            saved.append(copy.deepcopy(state))
            if state["phase"] == "tools" and state["index"] == 1:
                raise Interrupted()

        with self.assertRaises(Interrupted):
            run(DemoProvider("payment-api"), checkpoint=checkpoint)

        def no_replay(*args):
            self.fail("Completed tool replayed")

        result = run(DemoProvider("payment-api"), state=saved[-1], execute=no_replay)
        self.assertEqual(result["status"], "COMPLETED")

    def test_uncertain_tool_stops_by_default(self):
        state = {
            "phase": "tool_running",
            "rounds": 1,
            "calls": 0,
            "seen": ["1"],
            "results": [],
            "usage": [],
            "pending": [
                {
                    "id": "1",
                    "name": "get_service_status",
                    "arguments": {"service_name": "payment-api"},
                }
            ],
            "index": 0,
            "elapsed": 0,
        }
        self.assertEqual(
            run(DemoProvider("payment-api"), state=copy.deepcopy(state))["status"],
            "RECOVERY_REQUIRED",
        )
        self.assertEqual(
            run(DemoProvider("payment-api"), state=state, recover_read_only=True)["status"],
            "COMPLETED",
        )

    def test_context_limit_stops_model_call(self):
        self.assertEqual(
            run(DemoProvider("payment-api"), max_context_bytes=1)["status"], "CONTEXT_LIMIT"
        )

    def test_session_ttl_must_outlast_lease(self):
        with self.assertRaises(StateError):
            run_session(DemoProvider("payment-api"), self.store, "s", self.binding, ttl=10)

    def test_native_history_continues_across_provider_instances(self):
        from runtime.agent import TOOLS
        from runtime.providers import OpenAIProvider

        captured = []

        def transport(url, headers, body, timeout):
            captured.append(copy.deepcopy(body))
            return {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "answer"}],
                    }
                ],
            }

        first = OpenAIProvider("fake", "test-model", "rules", "first", TOOLS, transport)
        run_session(first, self.store, "s", self.binding)
        second = OpenAIProvider("fake", "test-model", "rules", "second", TOOLS, transport)
        run_session(second, self.store, "s", {**self.binding, "prompt": "second"})
        self.assertEqual(captured[1]["input"][0]["content"], "first")
        self.assertEqual(captured[1]["input"][-1]["content"], "second")

    def test_recovery_permission_does_not_invalidate_binding(self):
        run_session(DemoProvider("payment-api"), self.store, "s", self.binding)
        row = self.store.get("s")
        assert row is not None
        version, payload = row
        payload["state"].update(
            phase="tool_running",
            rounds=1,
            calls=0,
            results=[],
            pending=[
                {
                    "id": "pending",
                    "name": "get_service_status",
                    "arguments": {"service_name": "payment-api"},
                }
            ],
            index=0,
        )
        self.store.put("s", payload, version, 86400)
        changed = {**self.binding, "limits": {"recover_read_only": True}}
        result = run_session(
            DemoProvider("payment-api"),
            self.store,
            "s",
            changed,
            resume=True,
            recover_read_only=True,
        )
        self.assertEqual(result["status"], "COMPLETED")

    def test_expired_session_does_not_resume(self):
        with patch("runtime.storage.time.time", return_value=100):
            run_session(DemoProvider("payment-api"), self.store, "s", self.binding)
        with patch("runtime.storage.time.time", return_value=100000):
            with self.assertRaises(StateError):
                run_session(DemoProvider("payment-api"), self.store, "s", self.binding, resume=True)


class ConfigTests(unittest.TestCase):
    def test_precedence(self):
        value = settings(overrides={"max_rounds": 5}, environ={"AGENT_MAX_ROUNDS": "4"})
        self.assertEqual(value["max_rounds"], 5)

    def test_persistence_default_off(self):
        value = settings(environ={})
        self.assertEqual(value["store"], "none")
        self.assertFalse(value["enable_memory"])

    def test_unknown_config_rejected(self):
        with self.assertRaises(ValueError):
            settings(overrides={"typo": 1}, environ={})

    def test_invalid_boolean_rejected(self):
        with self.assertRaises(ValueError):
            settings(environ={"AGENT_ENABLE_MEMORY": "yes"})

    def test_missing_backend_rejected(self):
        with self.assertRaises(ValueError):
            settings(overrides={"resume": True}, environ={})

    def test_file_environment_cli_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"max_rounds": 2, "store": "memory"}))
            self.assertEqual(settings(path, environ={})["max_rounds"], 2)
            self.assertEqual(settings(path, environ={"AGENT_MAX_ROUNDS": "4"})["max_rounds"], 4)
            self.assertEqual(
                settings(path, {"max_rounds": 5}, environ={"AGENT_MAX_ROUNDS": "4"})["max_rounds"],
                5,
            )

    def test_private_prompt_path_rejected(self):
        from runtime.agent import instructions

        with self.assertRaises(ValueError):
            instructions(source="../outside.md")

    def test_resume_cli_preserves_history_across_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [
                sys.executable,
                "-m",
                "runtime",
                "--store",
                "sqlite",
                "--database",
                str(Path(tmp) / "state.db"),
                "--project",
                "p",
                "--user",
                "u",
                "--agent",
                "a",
                "--session",
                "s",
            ]

            def invoke(*args):
                return subprocess.run(base + list(args), cwd=ROOT, text=True, capture_output=True)

            first = invoke("first")
            self.assertEqual(first.returncode, 0, first.stderr)
            resumed = invoke("--resume")
            self.assertEqual(json.loads(first.stdout), json.loads(resumed.stdout))
            second = invoke("second")
            self.assertEqual(second.returncode, 0, second.stderr)
            inspected = json.loads(invoke("--action", "inspect").stdout)
            self.assertEqual(inspected["history"][-1]["content"], "second")
            self.assertEqual(invoke("--action", "delete").returncode, 0)
            self.assertNotEqual(invoke("--resume").returncode, 0)

    def test_memory_cli_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [
                sys.executable,
                "-m",
                "runtime",
                "--store",
                "sqlite",
                "--database",
                str(Path(tmp) / "state.db"),
                "--project",
                "p",
                "--user",
                "u",
                "--agent",
                "a",
                "--enable-memory",
            ]

            def invoke(*args):
                return subprocess.run(base + list(args), cwd=ROOT, text=True, capture_output=True)

            saved = invoke(
                "--action",
                "remember",
                "--fact-id",
                "timezone",
                "--fact",
                "UTC",
                "--source",
                "explicit user statement",
            )
            self.assertEqual(saved.returncode, 0, saved.stderr)
            self.assertIn("UTC", invoke("--action", "memories").stdout)
            self.assertEqual(invoke("--action", "forget", "--fact-id", "timezone").returncode, 0)
            self.assertEqual(json.loads(invoke("--action", "memories").stdout), [])


if __name__ == "__main__":
    unittest.main()
