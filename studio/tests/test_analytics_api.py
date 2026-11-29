"""Offline analytics aggregation and revision-bound pricing checks."""

from studio.tests.api_test_case import StudioApiTestCase

PATH = "/api/v1/analytics"


class AnalyticsApiTests(StudioApiTestCase):
    async def test_pricing_is_write_scoped_and_revision_bound(self):
        headers = await self.headers()
        self.assertEqual((await self.client.get(PATH)).status_code, 403)
        initial = (await self.client.get(PATH, headers=headers)).json()
        self.assertEqual(initial["runs"], [])
        price = {
            "provider": "openai",
            "model": "sample-model",
            "input_per_million": 0.25,
            "output_per_million": 2,
        }
        body = {**initial["pricing"], "prices": [price]}
        self.assertEqual((await self.client.put(PATH + "/pricing", json=body)).status_code, 403)
        for bad in ([price, price], [{**price, "input_per_million": -1}]):
            result = await self.client.put(
                PATH + "/pricing", json={**body, "prices": bad}, headers=headers
            )
            self.assertEqual(result.status_code, 422, result.text)
        saved = await self.client.put(PATH + "/pricing", json=body, headers=headers)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["prices"], [price])
        stale = await self.client.put(PATH + "/pricing", json=body, headers=headers)
        self.assertEqual(stale.status_code, 409)
        snapshot = (await self.client.get(PATH, headers=headers)).json()
        self.assertEqual(snapshot["pricing"], saved.json())

    async def test_reads_multiple_sources_and_tracks_archive_lifecycle(self):
        headers = await self.headers()
        agent = "text-assistant"
        plan = (await self.client.get(f"/api/v1/agents/{agent}/playground", headers=headers)).json()
        prompt = "Private fixture prompt"
        result = await self.client.post(
            "/api/v1/playground/run",
            json={
                "agent": agent,
                "revision": plan["revision"],
                "prompt": prompt,
                "approve_paid": False,
            },
            headers=headers,
        )
        self.assertEqual(result.status_code, 202, result.text)
        run = await self.wait_playground(headers)
        thread = (
            await self.client.post(
                "/api/v1/conversations",
                headers=headers,
                json={"agent": agent, "title": "Private thread title"},
            )
        ).json()
        request = {"prompt": prompt, "approve_paid": False, "plan_revision": plan["revision"]}
        sent = await self.client.post(
            f"/api/v1/conversations/{thread['id']}/send",
            headers=headers,
            json={**request, "revision": thread["revision"]},
        )
        self.assertEqual(sent.status_code, 200, sent.text)
        session = (
            await self.client.post(
                "/api/v1/collaborations",
                headers=headers,
                json={
                    "title": "Private team title",
                    "objective": "Private objective",
                    "assignments": [
                        {"agent": agent, "role": "Writer", "responsibility": "Write"},
                        {"agent": agent, "role": "Reviewer", "responsibility": "Review"},
                    ],
                },
            )
        ).json()
        contribution = await self.client.post(
            f"/api/v1/collaborations/{session['id']}/contribute",
            headers=headers,
            json={**request, "revision": session["revision"], "member": 0},
        )
        self.assertEqual(contribution.status_code, 200, contribution.text)
        snapshot = await self.client.get(PATH, headers=headers)
        self.assertEqual(snapshot.status_code, 200, snapshot.text)
        self.assertNotIn("Private", snapshot.text)
        self.assertNotIn("scaffold demo completed", snapshot.text)
        self.assertCountEqual(
            [row["source"] for row in snapshot.json()["runs"]],
            ["playground", "conversation", "collaboration"],
        )
        archived = await self.client.post(
            "/api/v1/playground/history/archive",
            headers=headers,
            json={"run_ids": [run["run_id"]]},
        )
        self.assertEqual(archived.status_code, 200, archived.text)
        snapshot = (await self.client.get(PATH, headers=headers)).json()
        self.assertCountEqual(
            [row["source"] for row in snapshot["runs"]],
            ["archive", "conversation", "collaboration"],
        )
        deleted = await self.client.post(
            "/api/v1/playground/history/delete",
            headers=headers,
            json={"run_id": run["run_id"]},
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        snapshot = (await self.client.get(PATH, headers=headers)).json()
        self.assertCountEqual(
            [row["source"] for row in snapshot["runs"]], ["conversation", "collaboration"]
        )
