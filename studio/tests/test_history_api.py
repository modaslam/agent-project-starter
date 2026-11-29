"""Offline history HTTP tests."""

from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase


class HistoryApiTests(StudioApiTestCase):
    async def test_archive_persists_across_app_restart_and_can_be_deleted(self):
        name = "my-test-agent"
        endpoint = f"/api/v1/agents/{name}/lifecycle"
        headers = await self.headers()
        preview = (await self.client.get(endpoint, headers=headers)).json()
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
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            self.assertIn(
                name, (await restarted.get("/api/v1/workspace")).json()["archived_agents"]
            )
            archived = (await restarted.get(endpoint, headers=auth)).json()
            self.assertTrue(archived["archived"])
            self.assertEqual(
                (
                    await restarted.post(
                        endpoint,
                        headers=auth,
                        json={
                            "action": "delete",
                            "revision": archived["revision"],
                            "confirmation": name,
                        },
                    )
                ).status_code,
                200,
            )
            self.assertNotIn(
                name, (await restarted.get("/api/v1/workspace")).json()["archived_agents"]
            )
            self.assertTrue((self.root / f"knowledge/projects/{name}.md").is_file())

    async def test_history_survives_fresh_app_and_delete_removes_latest(self):
        headers = await self.headers()
        endpoint = "/api/v1/playground/history"
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        self.assertEqual((await self.client.get(endpoint, headers=headers)).json()["runs"], [])
        self.assertFalse((self.root / ".agent-state").exists())
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        request = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Persistent fixture",
            "approve_paid": False,
        }
        self.assertEqual(
            (
                await self.client.post("/api/v1/playground/run", headers=headers, json=request)
            ).status_code,
            202,
        )
        result = await self.wait_playground(headers)
        ident = result["run_id"]
        self.assertTrue(result["history_saved"])
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            latest = (await restarted.get("/api/v1/playground/run", headers=auth)).json()["run"]
            self.assertEqual(latest, result)
            history = (await restarted.get(endpoint, headers=auth)).json()
            self.assertEqual(history["runs"][0]["run_id"], ident)
            self.assertNotIn("prompt", history["runs"][0])
            record = (await restarted.get(endpoint + "/" + ident, headers=auth)).json()
            self.assertEqual(record["prompt"], request["prompt"])
            self.assertEqual(record["run"]["events"], result["events"])
            self.assertEqual(
                (await restarted.post(endpoint + "/delete", json={"run_id": ident})).status_code,
                403,
            )
            deleted = await restarted.post(
                endpoint + "/delete", headers=auth, json={"run_id": ident}
            )
            self.assertEqual(deleted.json()["runs"], [])
            self.assertEqual(
                (await restarted.get(endpoint + "/" + ident, headers=auth)).status_code, 404
            )
            self.assertIsNone(
                (await restarted.get("/api/v1/playground/run", headers=auth)).json()["run"]
            )

    async def test_archive_api_roundtrip_and_request_guards(self):
        headers = await self.headers()
        endpoint = "/api/v1/playground/history"
        settings = {"retention_days": 30, "capacity": 4, "auto_archive": True}
        self.assertEqual(
            (await self.client.put(endpoint + "/settings", json=settings)).status_code, 403
        )
        updated = await self.client.put(endpoint + "/settings", headers=headers, json=settings)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["retention_days"], 30)
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        request = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Archive fixture",
            "approve_paid": False,
        }
        self.assertEqual(
            (
                await self.client.post("/api/v1/playground/run", headers=headers, json=request)
            ).status_code,
            202,
        )
        result = await self.wait_playground(headers)
        selection = {"run_ids": [result["run_id"]]}
        self.assertEqual(
            (await self.client.post(endpoint + "/archive", json=selection)).status_code, 403
        )
        moved = await self.client.post(endpoint + "/archive", headers=headers, json=selection)
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(moved.json()["runs"], [])
        self.assertEqual(moved.json()["archived_runs"][0]["run_id"], result["run_id"])
        exported = await self.client.post(endpoint + "/export", headers=headers, json=selection)
        self.assertEqual(exported.status_code, 200)
        bundle = exported.json()
        self.assertEqual(bundle["records"][0]["run"], result)
        imported = await self.client.post(endpoint + "/import", headers=headers, json=bundle)
        self.assertEqual(len(imported.json()["archived_runs"]), 1)
        bundle["records"][0]["prompt"] = "Conflict"
        self.assertEqual(
            (
                await self.client.post(endpoint + "/import", headers=headers, json=bundle)
            ).status_code,
            409,
        )
        bundle["records"][0]["run"]["status"] = "RUNNING"
        self.assertEqual(
            (
                await self.client.post(endpoint + "/import", headers=headers, json=bundle)
            ).status_code,
            422,
        )
        self.assertIsNone(
            (await self.client.get("/api/v1/playground/run", headers=headers)).json()["run"]
        )
        detail = await self.client.get(endpoint + "/" + result["run_id"], headers=headers)
        self.assertEqual(detail.json()["prompt"], request["prompt"])

    async def test_history_write_failure_is_visible_without_retrying_run(self):
        headers = await self.headers()
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        body = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Fixture",
            "approve_paid": False,
        }
        with patch(
            "studio.backend.history.History.save", side_effect=OSError("disk unavailable")
        ) as save:
            self.assertEqual(
                (
                    await self.client.post("/api/v1/playground/run", headers=headers, json=body)
                ).status_code,
                202,
            )
            result = await self.wait_playground(headers)
            self.assertEqual(result["status"], "COMPLETED")
            self.assertFalse(result["history_saved"])
            save.assert_called_once()
        self.assertEqual(
            (await self.client.get("/api/v1/playground/history", headers=headers)).json()["runs"],
            [],
        )
