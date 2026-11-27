"""Exercise Studio through ASGI; model providers must never be constructed."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.definitions import ROOT
from runtime.initializer import apply_initialization, plan_initialization
from studio.backend.app import create_app


class StudioApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        # Copy only the starter fixtures required by the service, never a user's
        # generated agent directories or local project configuration.
        for relative in (
            "runtime/definitions.py",
            "runtime/agent.md",
            "runtime/agents/text.md",
            "knowledge/index.md",
            "knowledge/project.md",
        ):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        plan = plan_initialization(
            "my-test-agent",
            root=self.root,
            purpose="Synthetic diagnostics",
            toolset="diagnostics",
            overrides={"provider": "openai", "model": "test-model"},
        )
        apply_initialization(plan)
        self.app = create_app(self.root, serve_frontend=False)
        self.client = AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://127.0.0.1"
        )
        self.addAsyncCleanup(self.client.aclose)
        self.env = patch.dict("os.environ", {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    async def test_catalog_discovers_builtin_and_project_agents(self):
        raw = await self.client.get("/api/v1/workspace")
        self.assertEqual(raw.status_code, 200)
        rows = {row["name"]: row for row in raw.json()["agents"]}
        self.assertEqual(rows["diagnostics"]["tool_count"], 1)
        self.assertEqual(rows["text-assistant"]["tool_count"], 0)
        self.assertEqual(rows["my-test-agent"]["provider"], "openai")
        self.assertEqual(rows["my-test-agent"]["config_status"], "configured")
        self.assertEqual(rows["my-test-agent"]["model"], "test-model")
        self.assertNotIn("instructions", raw.text)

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

    async def test_http_boundary_and_no_mutations(self):
        self.assertEqual(
            (
                await self.client.get("/api/v1/health", headers={"Host": "example.invalid"})
            ).status_code,
            400,
        )
        self.assertEqual(
            (
                await self.client.get(
                    "/api/v1/workspace", headers={"Origin": "https://example.invalid"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.get("/api/v1/workspace", headers={"Sec-Fetch-Site": "cross-site"})
            ).status_code,
            403,
        )
        self.assertEqual((await self.client.post("/api/v1/workspace", json={})).status_code, 405)
        self.assertEqual(
            (await self.client.get("/api/v1/agents/not-found/readiness")).status_code, 404
        )
        self.assertEqual((await self.client.get("/api/v1/unknown")).status_code, 404)
        self.assertEqual((await self.client.get("/.env")).status_code, 404)
        headers = (await self.client.get("/api/v1/health")).headers
        self.assertEqual(headers["cache-control"], "no-store")
        self.assertEqual(headers["x-frame-options"], "DENY")

    async def test_schema_contains_only_public_read_endpoints(self):
        schema = self.app.openapi()
        self.assertEqual(
            set(schema["paths"]),
            {"/api/v1/health", "/api/v1/workspace", "/api/v1/agents/{name}/readiness"},
        )
        self.assertTrue(all(set(methods) == {"get"} for methods in schema["paths"].values()))
