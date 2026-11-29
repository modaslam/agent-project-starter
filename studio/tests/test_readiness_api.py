"""Offline readiness HTTP tests."""

from unittest.mock import patch

from studio.tests.api_test_case import StudioApiTestCase


class ReadinessApiTests(StudioApiTestCase):
    async def test_doctor_reads_env_without_echoing_or_calling_models(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=studio-private-placeholder\n", encoding="utf-8"
        )
        with (
            patch("runtime.providers.OpenAIProvider", side_effect=AssertionError("model called")),
            patch("runtime.providers.post", side_effect=AssertionError("network")),
        ):
            result = await self.client.get("/api/v1/agents/my-test-agent/readiness")
        self.assertEqual(result.status_code, 200)
        body = result.json()
        self.assertEqual(body["status"], "READY")
        self.assertFalse(body["network_checked"])
        self.assertFalse(body["write_probe"])
        self.assertNotIn("studio-private-placeholder", result.text)
        self.assertFalse((self.root / ".agent-state").exists())

    async def test_missing_key_returns_blocking_check(self):
        body = (await self.client.get("/api/v1/agents/my-test-agent/readiness")).json()
        self.assertEqual(body["status"], "NOT_READY")
        self.assertTrue(
            any(
                check["code"] == "API_KEY_MISSING" and check["status"] == "FAIL"
                for check in body["checks"]
            )
        )

    async def test_invalid_config_is_reported_and_never_echoed(self):
        (self.root / "runtime/agents/my-test-agent/config.json").write_text(
            '{"key":"secret-value"}', encoding="utf-8"
        )
        raw = await self.client.get("/api/v1/agents/my-test-agent/readiness")
        self.assertEqual(raw.json()["checks"][0]["code"], "CONFIG_INVALID")
        self.assertNotIn("secret-value", raw.text)

    async def test_invalid_environment_is_reported_without_values(self):
        (self.root / ".env").write_text('OPENAI_API_KEY="private-token', encoding="utf-8")
        raw = await self.client.get("/api/v1/workspace")
        self.assertEqual(raw.json()["environment_status"], "invalid")
        self.assertNotIn("private-token", raw.text)

    async def test_model_label_never_discloses_env_key(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=private-token\nAGENT_MODEL=private-token\n", encoding="utf-8"
        )
        raw = await self.client.get("/api/v1/workspace")
        self.assertNotIn("private-token", raw.text)
        self.assertTrue(all(row["model"] is None for row in raw.json()["agents"]))

    async def test_readiness_reports_real_completion_timestamp_and_duration(self):
        one = (await self.client.get("/api/v1/agents/diagnostics/readiness")).json()
        two = (await self.client.get("/api/v1/agents/diagnostics/readiness")).json()
        self.assertNotEqual(one["checked_at"], two["checked_at"])
        self.assertGreaterEqual(one["duration_ms"], 0)
