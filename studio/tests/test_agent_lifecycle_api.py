"""Offline agent lifecycle HTTP tests."""

import json

from studio.tests.api_test_case import StudioApiTestCase


class AgentLifecycleApiTests(StudioApiTestCase):
    async def test_agent_lifecycle_archive_restore_duplicate_delete(self):
        name = "my-test-agent"
        endpoint = f"/api/v1/agents/{name}/lifecycle"
        headers = await self.headers()
        folder = self.root / f"runtime/agents/{name}"
        profile = self.root / f"knowledge/projects/{name}.md"
        original = {p.name: p.read_bytes() for p in folder.iterdir()}
        profile_bytes = profile.read_bytes()
        notes = self.root / f".agent-state/studio-knowledge/{name}.json"
        notes.parent.mkdir(parents=True)
        notes.write_text("[]")
        preserved = {
            self.root / ".env": b"OPENAI_API_KEY=synthetic-lifecycle-key\n",
            self.root / f".agent-state/{name}/state.sqlite3": b"fixture runtime state",
            self.root / ".agent-state/studio-runs.sqlite3": b"fixture history",
            self.root / ".agent-state/studio-evaluations/fixture.json": b"fixture review",
        }
        for path, value in preserved.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        preview = (await self.client.get(endpoint, headers=headers)).json()
        self.assertEqual(len(preview["files"]), 4)
        self.assertTrue(preview["can_duplicate"])
        self.assertEqual(
            (
                await self.client.post(
                    endpoint, json={"action": "archive", "revision": preview["revision"]}
                )
            ).status_code,
            403,
        )
        duplicate = await self.client.post(
            endpoint,
            headers=headers,
            json={"action": "duplicate", "revision": preview["revision"], "new_name": "my-copy"},
        )
        self.assertEqual(duplicate.status_code, 200, duplicate.text)
        copy_folder = self.root / "runtime/agents/my-copy"
        copy_config = json.loads((copy_folder / "config.json").read_text())
        self.assertEqual(copy_config["agent_definition"], "my-copy")
        self.assertEqual(copy_config["agent"], "my-copy")
        self.assertEqual(copy_config["database"], ".agent-state/my-copy/state.sqlite3")
        self.assertEqual(copy_config["provider"], "openai")
        self.assertFalse((self.root / ".agent-state/my-copy").exists())
        self.assertEqual(
            (copy_folder / "instructions.md").read_bytes(), original["instructions.md"]
        )
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "archive", "revision": preview["revision"]},
                )
            ).status_code,
            200,
        )
        workspace = (await self.client.get("/api/v1/workspace")).json()
        self.assertIn(name, workspace["archived_agents"])
        self.assertNotIn(name, [row["name"] for row in workspace["agents"]])
        self.assertFalse(folder.exists())
        self.assertEqual(
            (
                await self.client.get(f"/api/v1/agents/{name}/playground", headers=headers)
            ).status_code,
            404,
        )
        archived = (await self.client.get(endpoint, headers=headers)).json()
        self.assertTrue(archived["archived"])
        self.assertEqual(
            (
                await self.client.post(
                    "/api/v1/agents",
                    headers=headers,
                    json={
                        "name": name,
                        "purpose": "New",
                        "provider": "demo",
                        "model": None,
                        "toolset": "none",
                    },
                )
            ).status_code,
            409,
        )
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "restore", "revision": preview["revision"]},
                )
            ).status_code,
            409,
        )
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "restore", "revision": archived["revision"]},
                )
            ).status_code,
            200,
        )
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, original)
        restored = (await self.client.get(endpoint, headers=headers)).json()
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={
                        "action": "delete",
                        "revision": restored["revision"],
                        "confirmation": name.upper(),
                    },
                )
            ).status_code,
            422,
        )
        self.assertTrue(folder.exists())
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={
                        "action": "delete",
                        "revision": restored["revision"],
                        "confirmation": name,
                    },
                )
            ).status_code,
            200,
        )
        self.assertFalse(folder.exists())
        self.assertEqual(profile.read_bytes(), profile_bytes)
        self.assertEqual(notes.read_text(), "[]")
        self.assertTrue(all(path.read_bytes() == value for path, value in preserved.items()))
        self.assertEqual((await self.client.get(endpoint, headers=headers)).status_code, 404)

    async def test_agent_lifecycle_rejects_builtins_stale_and_custom_files(self):
        headers = await self.headers()
        endpoint = "/api/v1/agents/my-test-agent/lifecycle"
        self.assertEqual(
            (
                await self.client.get("/api/v1/agents/diagnostics/lifecycle", headers=headers)
            ).status_code,
            409,
        )
        preview = (await self.client.get(endpoint, headers=headers)).json()
        folder = self.root / "runtime/agents/my-test-agent"
        (folder / "instructions.md").write_text("Updated locally")
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "archive", "revision": preview["revision"]},
                )
            ).status_code,
            409,
        )
        (folder / "custom.py").write_text("# custom file")
        self.assertEqual((await self.client.get(endpoint, headers=headers)).status_code, 409)
        self.assertTrue((folder / "custom.py").exists())
