"""Offline agent management HTTP tests."""

import json
from unittest.mock import patch

from runtime import definitions
from runtime.tools import Tool, ToolRegistry
from studio.tests.api_test_case import StudioApiTestCase


class AgentManagementApiTests(StudioApiTestCase):
    async def test_customize_tools_from_multiple_presets_and_reject_stale_edits(self):
        extra = Tool("fixture_tool", "Synthetic tool", {}, lambda _: {}, lambda _: {"ok": True})
        with patch.dict(definitions._TOOLSETS, {"fixture": (ToolRegistry((extra,)), None)}):
            options = (await self.client.get("/api/v1/agents/options")).json()
            self.assertIn("fixture/fixture_tool", {tool["ref"] for tool in options["tools"]})
            editor = await self.editor()
            self.assertIsNone(editor["tools"])
            body = {
                "revision": editor["config_revision"],
                "toolset": "diagnostics",
                "tools": ["diagnostics/get_service_status", "fixture/fixture_tool"],
            }
            path = "/api/v1/agents/my-test-agent/tools"
            headers = await self.headers()
            self.assertEqual((await self.client.put(path, json=body)).status_code, 403)
            invalid = await self.client.put(
                path, json={**body, "tools": ["fixture/missing"]}, headers=headers
            )
            self.assertEqual(invalid.status_code, 422)
            saved = await self.client.put(path, json=body, headers=headers)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["tools"], body["tools"])
            definition = definitions.get_definition("my-test-agent", self.root)
            self.assertEqual(
                [tool["name"] for tool in definition.tools.schemas()],
                ["get_service_status", "fixture_tool"],
            )
            self.assertEqual(
                (await self.client.put(path, json=body, headers=headers)).status_code, 409
            )
            exported = await self.client.post(
                "/api/v1/bundles/export", json={"agents": ["my-test-agent"]}, headers=headers
            )
            self.assertEqual(exported.status_code, 200, exported.text)
            self.assertEqual(exported.json()["agents"][0]["tools"], body["tools"])

    async def test_create_requires_token_origin_and_valid_body(self):
        body = {
            "name": "fresh-test-agent",
            "purpose": "Synthetic reporting",
            "provider": "demo",
            "model": None,
            "toolset": "none",
        }
        path = "/api/v1/agents"
        self.assertEqual((await self.client.post(path, json=body)).status_code, 403)
        headers = await self.headers()
        self.assertEqual(
            (
                await self.client.post(
                    path, json=body, headers={**headers, "Origin": "http://127.0.0.1:9999"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.post(
                    path, json=body, headers={**headers, "Sec-Fetch-Site": "same-site"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.post(
                    path, json=body, headers={"X-Studio-Token": headers["X-Studio-Token"]}
                )
            ).status_code,
            403,
        )
        bad = await self.client.post(
            path, json={**body, "api_key": "private-value"}, headers=headers
        )
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn("private-value", bad.text)
        self.assertFalse((self.root / "runtime/agents/fresh-test-agent").exists())
        created = await self.client.post(path, json=body, headers=headers)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["name"], "fresh-test-agent")
        folder = self.root / "runtime/agents/fresh-test-agent"
        self.assertEqual(
            {p.name for p in folder.iterdir()},
            {"definition.json", "config.json", "instructions.md", "README.md"},
        )
        self.assertTrue((self.root / "knowledge/projects/fresh-test-agent.md").is_file())
        before = (folder / "instructions.md").read_bytes()
        self.assertEqual(
            (await self.client.post(path, json=body, headers=headers)).status_code, 409
        )
        self.assertEqual((folder / "instructions.md").read_bytes(), before)

    async def test_config_update_preserves_paths_and_rejects_stale_revision(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/config.json"
        original = json.loads(path.read_text())
        updated = {
            **editor["settings"],
            "store": "sqlite",
            "enable_memory": True,
            "max_calls": 2,
            "log_backend": "jsonl",
        }
        route = "/api/v1/agents/my-test-agent/config"
        response = await self.client.put(
            route,
            json={"revision": editor["config_revision"], "settings": updated},
            headers=await self.headers(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        actual = json.loads(path.read_text())
        self.assertEqual(actual["store"], "sqlite")
        self.assertEqual(actual["database"], original["database"])
        self.assertEqual(actual["agent_definition"], original["agent_definition"])
        self.assertFalse((self.root / original["database"]).exists())
        self.assertFalse((self.root / original["log_file"]).exists())
        self.assertTrue(
            (self.root / ".agent-state/studio-versions/my-test-agent.sqlite3").is_file()
        )
        self.assertEqual(
            (
                await self.client.put(
                    route,
                    json={"revision": editor["config_revision"], "settings": updated},
                    headers=await self.headers(),
                )
            ).status_code,
            409,
        )
        self.assertEqual(json.loads(path.read_text()), actual)

    async def test_invalid_settings_never_write(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/config.json"
        before = path.read_bytes()
        route = "/api/v1/agents/my-test-agent/config"
        for patch_settings in (
            {"max_rounds": -1},
            {"store": "none", "enable_memory": True},
            {"store": "sqlite", "ttl_seconds": 1},
            {"database": "/tmp/other"},
        ):
            response = await self.client.put(
                route,
                json={
                    "revision": editor["config_revision"],
                    "settings": {**editor["settings"], **patch_settings},
                },
                headers=await self.headers(),
            )
            self.assertEqual(response.status_code, 422, response.text)
            self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.root / ".agent-state").exists())

    async def test_instructions_edit_uses_revision_and_local_path(self):
        editor = await self.editor()
        route = "/api/v1/agents/my-test-agent/instructions"
        response = await self.client.put(
            route,
            json={
                "revision": editor["instructions_revision"],
                "instructions": "# Revised prompt\nUse synthetic evidence.",
            },
            headers=await self.headers(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        path = self.root / "runtime/agents/my-test-agent/instructions.md"
        self.assertIn("Revised prompt", path.read_text())
        self.assertEqual(
            (
                await self.client.put(
                    route,
                    json={"revision": editor["instructions_revision"], "instructions": "stale"},
                    headers=await self.headers(),
                )
            ).status_code,
            409,
        )
        self.assertNotIn("stale", path.read_text())

    async def test_sensitive_editor_scope_and_overridden_instructions(self):
        route = "/api/v1/agents/my-test-agent/editor"
        self.assertEqual((await self.client.get(route)).status_code, 403)
        self.assertEqual(
            (
                await self.client.get("/api/v1/session", headers={"Sec-Fetch-Site": "same-site"})
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.get(
                    "/api/v1/agents/diagnostics/editor", headers=await self.headers()
                )
            ).status_code,
            409,
        )
        (self.root / ".env").write_text(
            "AGENT_INSTRUCTIONS_FILE=runtime/agent.md\nAGENT_MODEL=overridden\n", encoding="utf-8"
        )
        editor = await self.editor()
        self.assertIsNone(editor["instructions"])
        self.assertEqual(editor["settings"]["model"], "test-model")
        self.assertIn("model", editor["environment_overrides"])
        self.assertIsNone(editor["instructions_revision"])

    async def test_known_credentials_not_returned_in_editor(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=private-key-placeholder\n", encoding="utf-8"
        )
        path = self.root / "runtime/agents/my-test-agent/instructions.md"
        path.write_text("private-key-placeholder", encoding="utf-8")
        result = await self.client.get(
            "/api/v1/agents/my-test-agent/editor", headers=await self.headers()
        )
        self.assertEqual(result.status_code, 409)
        self.assertNotIn("private-key-placeholder", result.text)

    async def test_external_edit_is_not_overwritten(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/config.json"
        config = json.loads(path.read_text())
        config["max_rounds"] = 1
        path.write_text(json.dumps(config), encoding="utf-8")
        before = path.read_bytes()
        result = await self.client.put(
            "/api/v1/agents/my-test-agent/config",
            json={
                "revision": editor["config_revision"],
                "settings": {**editor["settings"], "max_rounds": 2},
            },
            headers=await self.headers(),
        )
        self.assertEqual(result.status_code, 409)
        self.assertEqual(path.read_bytes(), before)

    async def test_symlinked_agent_file_is_not_exposed_or_edited(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/instructions.md"
        target = self.root / "other.md"
        target.write_text("external content", encoding="utf-8")
        path.unlink()
        try:
            path.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("File symlinks unavailable")
        response = await self.client.get(
            "/api/v1/agents/my-test-agent/editor", headers=await self.headers()
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertNotIn("external content", response.text)
        response = await self.client.put(
            "/api/v1/agents/my-test-agent/instructions",
            json={"revision": editor["instructions_revision"], "instructions": "replacement"},
            headers=await self.headers(),
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertEqual(target.read_text(encoding="utf-8"), "external content")
