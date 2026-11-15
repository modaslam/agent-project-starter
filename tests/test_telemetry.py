"""No network: privacy allowlist, fail-open sinks, metrics, and CLI separation."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.agent import run
from runtime.config import settings
from runtime.providers import DemoProvider, ProviderError
from runtime.telemetry import Telemetry

ROOT = Path(__file__).resolve().parents[1]


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def config(self, **values):
        return settings(
            overrides={
                "log_file": str(self.root / "agent.jsonl"),
                "metrics_file": str(self.root / "agent.prom"),
                **values,
            },
            environ={},
        )

    def test_disabled_backend_is_silent_even_on_errors(self):
        stream = io.StringIO()
        with contextlib.redirect_stderr(stream):
            telemetry = Telemetry(self.config())
            telemetry.emit("model_failed", status="ERROR")
            telemetry.close()
        self.assertEqual(stream.getvalue(), "")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_console_uses_stderr(self):
        stream = io.StringIO()
        with contextlib.redirect_stderr(stream):
            telemetry = Telemetry(self.config(log_backend="console"))
            telemetry.emit("run_started")
            telemetry.close()
        self.assertEqual(json.loads(stream.getvalue().splitlines()[0])["event"], "run_started")

    def test_sensitive_fields_are_discarded(self):
        telemetry = Telemetry(self.config(log_backend="jsonl"))
        telemetry.emit(
            "run_started",
            prompt="PRIVATE",
            api_key="PRIVATE",
            arguments={"secret": "PRIVATE"},
            status="PRIVATE",
            duration_seconds="PRIVATE",
        )
        telemetry.close()
        text = (self.root / "agent.jsonl").read_text()
        self.assertNotIn("PRIVATE", text)
        self.assertNotIn("arguments", text)

    def test_rotation_is_bounded(self):
        telemetry = Telemetry(
            self.config(log_backend="jsonl", log_max_bytes=200, log_backup_count=2)
        )
        for _ in range(20):
            telemetry.emit("run_started")
        telemetry.close()
        self.assertLessEqual(len(list(self.root.glob("agent.jsonl*"))), 3)

    def test_metrics_are_last_run_gauges(self):
        telemetry = Telemetry(self.config(metrics_backend="prometheus_textfile"))
        self.assertEqual(
            run(DemoProvider("payment-api"), observer=telemetry)["status"], "COMPLETED"
        )
        telemetry.close()
        text = (self.root / "agent.prom").read_text()
        self.assertIn("agent_last_run_model_requests 2", text)
        self.assertIn("agent_last_run_tool_calls 1", text)
        self.assertIn("agent_last_run_success 1", text)
        self.assertIn("# TYPE agent_last_run_model_requests gauge", text)

    def test_error_status_is_recorded_without_error_payload(self):
        class Failed:
            def next(self, results, timeout):
                raise ProviderError("SENSITIVE")

        telemetry = Telemetry(self.config(log_backend="jsonl"))
        run(Failed(), observer=telemetry)
        telemetry.close()
        text = (self.root / "agent.jsonl").read_text()
        self.assertIn("PROVIDER_ERROR", text)
        self.assertNotIn("SENSITIVE", text)

    def test_sink_failure_does_not_fail_agent(self):
        stream = io.StringIO()
        with contextlib.redirect_stderr(stream):
            telemetry = Telemetry(self.config(log_backend="jsonl"))
            with patch.object(telemetry.logger, "log", side_effect=OSError("SENSITIVE")):
                self.assertEqual(
                    run(DemoProvider("payment-api"), observer=telemetry)["status"], "COMPLETED"
                )
            telemetry.close()
        self.assertEqual(stream.getvalue().count("Warning:"), 1)
        self.assertNotIn("SENSITIVE", stream.getvalue())

    def test_cli_stdout_remains_json(self):
        result = subprocess.run(
            [sys.executable, "-m", "runtime", "--log-backend", "console"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "COMPLETED")
        self.assertIn("run_finished", result.stderr)

    def test_unknown_backend_rejected(self):
        with self.assertRaises(ValueError):
            self.config(log_backend="paid-service")

    def test_unknown_event_is_ignored(self):
        telemetry = Telemetry(self.config(log_backend="jsonl"))
        telemetry.emit("PRIVATE")
        telemetry.close()
        self.assertNotIn("PRIVATE", (self.root / "agent.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
