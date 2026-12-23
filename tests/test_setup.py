"""Offline scaffold and local-diagnostics contracts; no model calls or credentials."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.config import settings
from runtime.definitions import get_definition
from runtime.doctor import diagnose
from runtime.initializer import SetupError, apply_initialization, plan_initialization

ROOT = Path(__file__).resolve().parents[1]


class InitializerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "runtime").mkdir()
        (self.root / "runtime/definitions.py").write_text("# starter marker", encoding="utf-8")
        (self.root / "knowledge").mkdir()
        (self.root / "knowledge/index.md").write_text("# map", encoding="utf-8")

    def test_plan_does_not_write(self):
        plan = plan_initialization("writer", root=self.root)
        self.assertEqual(len(plan), 5)
        self.assertFalse((self.root / "runtime/agents").exists())

    def test_create_safe_declaration_and_defaults(self):
        apply_initialization(
            plan_initialization("writer", root=self.root, purpose="Draft summaries.")
        )
        definition = get_definition("writer", self.root)
        self.assertEqual(definition.tools.schemas(), [])
        self.assertIsNotNone(definition.demo_factory)
        c = settings(self.root / "runtime/agents/writer/config.json", environ={})
        self.assertEqual(c["store"], "none")
        self.assertFalse(c["enable_memory"])
        self.assertEqual(c["project"], "writer")
        self.assertIn("Draft summaries.", (self.root / definition.instructions_file).read_text())

    def test_existing_scaffold_is_not_overwritten(self):
        apply_initialization(plan_initialization("writer", root=self.root))
        target = self.root / "runtime/agents/writer/instructions.md"
        target.write_text("human edit", encoding="utf-8")
        with self.assertRaises(SetupError):
            plan_initialization("writer", root=self.root)
        self.assertEqual(target.read_text(), "human edit")

    def test_existing_profile_is_not_overwritten(self):
        (self.root / "knowledge/projects").mkdir()
        (self.root / "knowledge/projects/writer.md").write_text("existing", encoding="utf-8")
        with self.assertRaises(SetupError):
            plan_initialization("writer", root=self.root)
        self.assertFalse((self.root / "runtime/agents").exists())

    def test_builtin_name_is_reserved(self):
        with self.assertRaises(SetupError):
            plan_initialization("diagnostics", root=self.root)

    def test_nonportable_names_rejected(self):
        for name in ("../escape", "CON", "con", "my_agent", "MyAgent", "a--b", "a/b"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                plan_initialization(name, root=self.root)

    def test_template_has_no_private_action_data(self):
        template = self.root / "template.json"
        template.write_text(
            json.dumps(
                {
                    "provider": "claude",
                    "model": "configured-model",
                    "fact": "PRIVATE",
                    "source": "PRIVATE",
                    "action": "remember",
                    "store": "memory",
                    "enable_memory": True,
                }
            ),
            encoding="utf-8",
        )
        plan = plan_initialization(
            "writer",
            root=self.root,
            config_template=str(template),
            overrides={"provider": "demo", "store": "none"},
        )
        config = json.loads(plan[self.root / "runtime/agents/writer/config.json"])
        self.assertIsNone(config["fact"])
        self.assertIsNone(config["source"])
        self.assertEqual(config["action"], "run")
        self.assertEqual(config["provider"], "demo")

    def test_rollback_removes_new_files_on_io_failure(self):
        from runtime import initializer

        plan = plan_initialization("writer", root=self.root)
        original = initializer._write_new
        count = 0

        def fail_second(path, data, created):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError("simulated failure")
            original(path, data, created)

        with (
            patch("runtime.initializer._write_new", side_effect=fail_second),
            self.assertRaises(OSError),
        ):
            apply_initialization(plan)
        self.assertFalse((self.root / "runtime/agents/writer").exists())
        self.assertEqual((self.root / "knowledge/index.md").read_text(), "# map")

    def test_injected_manifest_cannot_load_code(self):
        apply_initialization(plan_initialization("writer", root=self.root))
        path = self.root / "runtime/agents/writer/definition.json"
        data = json.loads(path.read_text())
        data["module"] = "arbitrary.module"
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            get_definition("writer", self.root)

    def test_manifest_cannot_reference_outside_project(self):
        apply_initialization(plan_initialization("writer", root=self.root))
        path = self.root / "runtime/agents/writer/definition.json"
        data = json.loads(path.read_text())
        data["instructions_file"] = "../secret"
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            get_definition("writer", self.root)


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def config(self, **values):
        return settings(overrides=values, environ={})

    def codes(self, report):
        return {row["code"] for row in report["checks"]}

    def test_python_version_support_boundaries(self):
        for version, code in (
            ((3, 10), "PYTHON_UNSUPPORTED"),
            ((3, 11), "PYTHON_SUPPORTED"),
            ((3, 15), "PYTHON_SUPPORTED"),
            ((3, 16), "PYTHON_UNSUPPORTED"),
        ):
            with self.subTest(version=version), patch("runtime.doctor.sys.version_info", version):
                self.assertIn(code, self.codes(diagnose(self.config(), environ={})))

    def test_default_doctor_never_opens_provider_or_storage(self):
        with (
            patch("runtime.providers.post", side_effect=AssertionError("network")),
            patch("runtime.storage.SQLiteStore.__init__", side_effect=AssertionError("database")),
        ):
            report = diagnose(
                self.config(
                    store="sqlite",
                    database=str(self.root / "state.db"),
                    project="p",
                    user="u",
                    agent="a",
                    session="s",
                ),
                environ={},
            )
        self.assertEqual(report["status"], "READY")
        self.assertFalse(report["network_checked"])
        self.assertFalse((self.root / "state.db").exists())

    def test_key_presence_does_not_print_key_or_model(self):
        with patch(
            "runtime.providers.OpenAIProvider.__init__",
            side_effect=AssertionError("client construction"),
        ):
            report = diagnose(
                self.config(provider="openai", model="PRIVATE_MODEL"),
                environ={"OPENAI_API_KEY": "PRIVATE_KEY"},
            )
        text = json.dumps(report)
        self.assertEqual(report["status"], "READY")
        self.assertNotIn("PRIVATE_KEY", text)
        self.assertNotIn("PRIVATE_MODEL", text)

    def test_missing_key_and_model_fail(self):
        report = diagnose(self.config(provider="claude"), environ={})
        self.assertEqual(report["status"], "NOT_READY")
        self.assertIn("API_KEY_MISSING", self.codes(report))
        self.assertIn("MODEL_MISSING", self.codes(report))

    def test_output_path_collision_fails(self):
        path = str(self.root / "shared")
        c = self.config(log_backend="jsonl", log_file=path)
        c["metrics_backend"] = "prometheus_textfile"
        c["metrics_file"] = path
        report = diagnose(c, environ={})
        self.assertIn("OUTPUT_PATH_COLLISION", self.codes(report))
        self.assertFalse((self.root / "shared").exists())

    def test_default_does_not_create_missing_directories(self):
        path = self.root / "new/logs/agent.jsonl"
        report = diagnose(self.config(log_backend="jsonl", log_file=str(path)), environ={})
        self.assertEqual(report["status"], "READY")
        self.assertFalse((self.root / "new").exists())

    def test_explicit_probe_cleans_up(self):
        path = self.root / "new/agent.prom"
        report = diagnose(
            self.config(metrics_backend="prometheus_textfile", metrics_file=str(path)),
            environ={},
            probe_writes=True,
        )
        self.assertEqual(report["status"], "READY")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_database_is_not_opened_for_writing(self):
        path = self.root / "state.db"
        path.write_bytes(b"not a database")
        report = diagnose(
            self.config(
                store="sqlite", database=str(path), project="p", user="u", agent="a", session="s"
            ),
            environ={},
        )
        self.assertIn("DATABASE_INVALID", self.codes(report))
        self.assertEqual(path.read_bytes(), b"not a database")

    def test_storage_scope_and_ttl_are_checked(self):
        report = diagnose(self.config(store="memory", ttl_seconds=10), environ={})
        self.assertIn("SCOPE_MISSING", self.codes(report))
        self.assertIn("SESSION_TTL_TOO_SHORT", self.codes(report))

    def test_missing_definition_fails(self):
        report = diagnose(self.config(agent_definition="does-not-exist"), environ={})
        self.assertEqual(report["status"], "NOT_READY")

    def test_environment_overrides_are_not_echoed(self):
        report = diagnose(self.config(), environ={"AGENT_MODEL": "PRIVATE"})
        self.assertIn("ENVIRONMENT_OVERRIDES", self.codes(report))
        self.assertNotIn("PRIVATE", json.dumps(report))


class SetupCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        shutil.copytree(
            ROOT,
            self.root,
            ignore=shutil.ignore_patterns(
                ".git",
                ".venv",
                "venv",
                "__pycache__",
                ".agent-state",
                ".ruff_cache",
                "node_modules",
                "artifacts",
                ".env",
                ".env.*",
                "local",
            ),
        )
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("AGENT_")}

    def call(self, *arguments):
        return subprocess.run(
            [sys.executable, "-m", "runtime", *arguments],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )

    def test_generated_agent_runs_in_fresh_process(self):
        created = self.call("init", "writer", "--purpose", "Draft summaries.")
        self.assertEqual(created.returncode, 0, created.stderr + created.stdout)
        path = "runtime/agents/writer/config.json"
        doctor = self.call("doctor", "--config", path)
        self.assertEqual(doctor.returncode, 0, doctor.stdout)
        ran = self.call("--config", path, "Explain the task.")
        self.assertEqual(ran.returncode, 0, ran.stderr + ran.stdout)
        self.assertIn("No model", json.loads(ran.stdout)["text"])
        checked = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; from pathlib import Path; sys.path.insert(0,'scripts'); from project import validate; validate(Path.cwd())",
            ],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_invalid_config_is_reported_without_payload(self):
        path = self.root / "private.json"
        path.write_text('{"model":"PRIVATE_VALUE",BROKEN}', encoding="utf-8")
        result = self.call("doctor", "--config", str(path))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["status"], "NOT_READY")
        self.assertNotIn("PRIVATE_VALUE", result.stdout + result.stderr)

    def test_dry_run_makes_no_agent_files(self):
        result = self.call("init", "writer", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse((self.root / "runtime/agents/writer").exists())

    def test_setup_word_after_config_is_rejected_not_executed(self):
        result = self.call("--config", "runtime/config.example.json", "doctor")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Put init/doctor immediately after runtime", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_reserved_prompt_can_be_escaped(self):
        result = self.call("--", "doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Offline scripted demo", result.stdout)

    def test_model_run_without_a_prompt_is_rejected(self):
        self.env.pop("OPENAI_API_KEY", None)
        for provider in ("openai", "claude", "ollama"):
            with self.subTest(provider=provider):
                result = self.call("--provider", provider, "--model", "fixture")
                self.assertEqual(result.returncode, 2)
                self.assertIn("Enter a prompt", result.stderr)

    def test_doctor_missing_credentials_exits_one_without_values(self):
        self.env.pop("OPENAI_API_KEY", None)
        result = self.call("doctor", "--provider", "openai", "--model", "PRIVATE")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("PRIVATE", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
