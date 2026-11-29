"""Shared ASGI fixture for offline Studio API tests."""

import asyncio
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.definitions import ROOT
from runtime.initializer import apply_initialization, plan_initialization
from studio.backend.app import create_app


class StudioApiTestCase(unittest.IsolatedAsyncioTestCase):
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
            "evals/cases.json",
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

    async def headers(self):
        token = (await self.client.get("/api/v1/session")).json()["token"]
        return {"Origin": "http://127.0.0.1", "X-Studio-Token": token}

    async def editor(self):
        response = await self.client.get(
            "/api/v1/agents/my-test-agent/editor", headers=await self.headers()
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def wait_playground(self, headers):
        for _ in range(100):
            result = (await self.client.get("/api/v1/playground/run", headers=headers)).json()[
                "run"
            ]
            if result and result["status"] not in ("RUNNING", "CANCELLING"):
                return result
            await asyncio.sleep(0.01)
        self.fail("Playground run did not finish")
