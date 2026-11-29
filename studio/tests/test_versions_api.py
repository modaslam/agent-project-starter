"""Version history, reviewed restores, and interrupted two-file writes."""

from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from studio.backend.app import create_app
from studio.backend.management import atomic_replace
from studio.tests.api_test_case import StudioApiTestCase

AGENT = "/api/v1/agents/my-test-agent"
VERSIONS = AGENT + "/versions"


class VersionsApiTests(StudioApiTestCase):
    async def change_agent(self, headers):
        original = await self.editor()
        result = await self.client.put(
            AGENT + "/config",
            headers=headers,
            json={
                "revision": original["config_revision"],
                "settings": {**original["settings"], "max_calls": 4},
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        result = await self.client.put(
            AGENT + "/instructions",
            headers=headers,
            json={
                "revision": result.json()["instructions_revision"],
                "instructions": "A new fixture instruction.\n",
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        return original, result.json()

    async def test_compare_saved_versions_and_restore_as_a_new_version(self):
        self.assertEqual((await self.client.get(VERSIONS)).status_code, 403)
        headers = await self.headers()
        self.assertEqual((await self.client.get(VERSIONS, headers=headers)).json()["versions"], [])
        original, changed = await self.change_agent(headers)
        listed = (await self.client.get(VERSIONS, headers=headers)).json()["versions"]
        self.assertEqual(
            [entry["change"] for entry in listed], ["instructions", "configuration", "baseline"]
        )
        self.assertNotIn("instructions", listed[0])
        oldest = listed[-1]["id"]
        comparison = await self.client.get(
            f"{VERSIONS}/{oldest}", headers=headers, params={"against": listed[1]["id"]}
        )
        self.assertEqual(comparison.status_code, 200, comparison.text)
        self.assertIsNone(comparison.json()["restore_revision"])
        self.assertEqual(
            comparison.json()["settings"],
            [{"field": "max_calls", "before": 4, "after": original["settings"]["max_calls"]}],
        )
        review = (await self.client.get(f"{VERSIONS}/{oldest}", headers=headers)).json()
        self.assertIn("-A new fixture instruction", review["instructions_diff"])
        body = {"version": oldest, "revision": review["restore_revision"]}
        response = await self.client.post(VERSIONS + "/restore", json=body)
        self.assertEqual(response.status_code, 403)
        restored = await self.client.post(VERSIONS + "/restore", json=body, headers=headers)
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertEqual(restored.json()["settings"], original["settings"])
        self.assertEqual(restored.json()["instructions"], original["instructions"])
        versions = (await self.client.get(VERSIONS, headers=headers)).json()["versions"]
        self.assertEqual(versions[0]["change"], "restore")
        self.assertEqual(versions[0]["restored_from"], oldest)
        self.assertEqual(versions[1:], listed)
        stale = await self.client.post(VERSIONS + "/restore", json=body, headers=headers)
        self.assertEqual(stale.status_code, 409)
        self.assertNotEqual(changed["instructions"], restored.json()["instructions"])

    async def test_interrupted_restore_recovers_on_reopen_and_blocks_partial_execution(self):
        headers = await self.headers()
        original, _ = await self.change_agent(headers)
        listed = (await self.client.get(VERSIONS, headers=headers)).json()["versions"]
        oldest = listed[-1]["id"]
        review = (await self.client.get(f"{VERSIONS}/{oldest}", headers=headers)).json()

        def interrupt(path, content, previous):
            if path.name == "instructions.md":
                raise OSError("Injected second-file failure")
            atomic_replace(path, content, previous)

        with patch("studio.backend.versions.atomic_replace", side_effect=interrupt):
            interrupted = await self.client.post(
                VERSIONS + "/restore",
                headers=headers,
                json={"version": oldest, "revision": review["restore_revision"]},
            )
        self.assertEqual(interrupted.status_code, 409, interrupted.text)
        plan = await self.client.get(AGENT + "/playground", headers=headers)
        self.assertEqual(plan.status_code, 409, plan.text)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            restarted_headers = {**headers, "X-Studio-Token": token}
            recovered = await restarted.get(AGENT + "/editor", headers=restarted_headers)
            self.assertEqual(recovered.status_code, 200, recovered.text)
            self.assertEqual(recovered.json()["settings"], original["settings"])
            self.assertEqual(recovered.json()["instructions"], original["instructions"])
            final = (await restarted.get(VERSIONS, headers=restarted_headers)).json()["versions"]
            self.assertEqual([entry["change"] for entry in final].count("restore"), 1)
            plan = await restarted.get(AGENT + "/playground", headers=restarted_headers)
            self.assertEqual(plan.status_code, 200, plan.text)

    async def test_restore_preview_is_invalidated_by_external_changes(self):
        headers = await self.headers()
        await self.change_agent(headers)
        versions = (await self.client.get(VERSIONS, headers=headers)).json()["versions"]
        oldest = versions[-1]["id"]
        review = (await self.client.get(f"{VERSIONS}/{oldest}", headers=headers)).json()
        prompt = self.root / "runtime/agents/my-test-agent/instructions.md"
        prompt.write_text("Externally edited instructions.\n", encoding="utf-8")
        stale = await self.client.post(
            VERSIONS + "/restore",
            headers=headers,
            json={"version": oldest, "revision": review["restore_revision"]},
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(prompt.read_text(encoding="utf-8"), "Externally edited instructions.\n")
