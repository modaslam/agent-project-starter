"""Offline collaboration HTTP tests."""

import asyncio
import json
import threading
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.providers import OpenAIProvider
from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase


class CollaborationApiTests(StudioApiTestCase):
    async def test_streamed_demo_collaboration_persists_one_role(self):
        headers = await self.headers()
        created = await self.client.post(
            "/api/v1/collaborations",
            headers=headers,
            json={
                "title": "Demo team",
                "objective": "Draft a report",
                "assignments": [
                    {"agent": "text-assistant", "role": "Author", "responsibility": "Draft"},
                    {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                ],
                "handoffs": [{"source": 0, "target": 1}],
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        session = created.json()
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        result = await self.client.post(
            "/api/v1/collaborations/" + session["id"] + "/contribute",
            headers=headers,
            json={
                "revision": session["revision"],
                "plan_revision": plan["revision"],
                "member": 0,
                "prompt": "Draft",
                "approve_paid": False,
                "stream": True,
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        roles = result.json()["members"]
        self.assertEqual(roles[0]["record"]["run"]["status"], "COMPLETED")
        self.assertIn("Offline scaffold demo", roles[0]["record"]["run"]["response"])
        self.assertIsNone(roles[1]["record"])

    async def test_contribution_releases_workspace_and_blocks_deletion(self):
        headers = await self.headers()
        endpoint = "/api/v1/collaborations"
        created = await self.client.post(
            endpoint,
            headers=headers,
            json={
                "title": "Slow team",
                "objective": "Draft a report",
                "assignments": [
                    {"agent": "text-assistant", "role": "Author", "responsibility": "Draft"},
                    {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                ],
            },
        )
        session = created.json()
        path = f"{endpoint}/{session['id']}"
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        started, release = threading.Event(), threading.Event()

        def slow(prepared, messages):
            started.set()
            release.wait(10)
            return "COMPLETED", "Saved contribution", {}

        with patch("studio.backend.collaboration.text_turn", side_effect=slow):
            task = asyncio.create_task(
                self.client.post(
                    path + "/contribute",
                    headers=headers,
                    json={
                        "revision": session["revision"],
                        "plan_revision": plan["revision"],
                        "member": 0,
                        "prompt": "Draft",
                        "approve_paid": False,
                    },
                )
            )
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                async with asyncio.timeout(3):
                    sessions = (await self.client.get(endpoint, headers=headers)).json()["sessions"]
                    self.assertEqual(sessions[0]["attempted_count"], 1)
                    deleted = await self.client.post(
                        path + "/delete",
                        headers=headers,
                        json={"revision": session["revision"], "confirmation": "Slow team"},
                    )
                self.assertEqual(deleted.status_code, 409)
                self.assertIn("active request", deleted.json()["detail"])
            finally:
                release.set()
            result = await task
        self.assertEqual(result.status_code, 200, result.text)
        run = result.json()["members"][0]["record"]["run"]
        self.assertEqual(run["response"], "Saved contribution")

    async def test_visual_workflow_validates_dependencies_and_never_schedules_roles(self):
        headers = await self.headers()
        endpoint = "/api/v1/collaborations"
        body = {
            "title": "Review workflow",
            "objective": "Improve a report",
            "assignments": [
                {"agent": "text-assistant", "role": "Author", "responsibility": "Draft"},
                {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                {"agent": "text-assistant", "role": "Editor", "responsibility": "Edit"},
            ],
        }
        for edges in (
            [{"source": 0, "target": 0}],
            [{"source": 0, "target": 3}],
            [{"source": 0, "target": 1}, {"source": 0, "target": 1}],
            [{"source": 0, "target": 1}, {"source": 1, "target": 2}, {"source": 2, "target": 0}],
        ):
            rejected = await self.client.post(
                endpoint, headers=headers, json={**body, "handoffs": edges}
            )
            self.assertEqual(rejected.status_code, 422, rejected.text)
        edges = [{"source": 0, "target": 2}, {"source": 1, "target": 2}]
        layout = [{"x": 400, "y": 80}, None, {"x": 20, "y": 180}]
        invalid_layout = await self.client.post(
            endpoint, headers=headers, json={**body, "handoffs": edges, "layout": layout[:2]}
        )
        self.assertEqual(invalid_layout.status_code, 422)
        with patch(
            "studio.backend.collaboration.text_turn",
            return_value=("COMPLETED", "Reviewed content", {}),
        ) as execute:
            created = await self.client.post(
                endpoint, headers=headers, json={**body, "handoffs": edges, "layout": layout}
            )
            self.assertEqual(created.status_code, 201, created.text)
            execute.assert_not_called()
            session = created.json()
            self.assertEqual(session["handoffs"], edges)
            self.assertEqual(session["layout"], layout)
            path = endpoint + "/" + session["id"]
            plan = (
                await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
            ).json()
            request = {
                "revision": session["revision"],
                "plan_revision": plan["revision"],
                "member": 2,
                "prompt": "Edit report",
                "approve_paid": False,
            }
            self.assertEqual(
                (
                    await self.client.post(path + "/contribute", headers=headers, json=request)
                ).status_code,
                409,
            )
            execute.assert_not_called()
            for index in (1, 0):
                response = await self.client.post(
                    path + "/contribute", headers=headers, json={**request, "member": index}
                )
                self.assertEqual(response.status_code, 200, response.text)
                session = response.json()
                request["revision"] = session["revision"]
                self.assertIsNone(session["members"][2]["record"])
                if index == 1:
                    self.assertEqual(
                        (
                            await self.client.post(
                                path + "/contribute", headers=headers, json=request
                            )
                        ).status_code,
                        409,
                    )
                    self.assertEqual(execute.call_count, 1)
            self.assertEqual(execute.call_count, 2)
            final = await self.client.post(path + "/contribute", headers=headers, json=request)
            self.assertEqual(final.status_code, 200, final.text)
            self.assertEqual(execute.call_count, 3)
            self.assertEqual(
                execute.call_args.args[1], [{"role": "user", "content": "Edit report"}]
            )
            self.assertEqual(final.json()["completed_count"], 3)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            persisted = (await restarted.get(path, headers=auth)).json()
            self.assertEqual(persisted["handoffs"], edges)
            self.assertEqual(persisted["layout"], layout)

    async def test_collaboration_manual_contributions_and_persistence(self):
        headers = await self.headers()
        endpoint = "/api/v1/collaborations"
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        body = {
            "title": "Report review",
            "objective": "Prepare a readable report",
            "assignments": [
                {"agent": "text-assistant", "role": "Author", "responsibility": "Draft a report"},
                {"agent": "diagnostics", "role": "Reviewer", "responsibility": "Review clarity"},
            ],
        }
        with patch("studio.backend.collaboration.text_turn", side_effect=AssertionError("not run")):
            created = await self.client.post(endpoint, headers=headers, json=body)
            self.assertEqual(created.status_code, 201, created.text)
            session = created.json()
            self.assertEqual(session["attempted_count"], 0)
            duplicate = {**body, "assignments": [body["assignments"][0]] * 2}
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=duplicate)).status_code,
                422,
            )
        ident = session["id"]
        path = endpoint + "/" + ident
        reviewer_plan = (
            await self.client.get("/api/v1/agents/diagnostics/playground", headers=headers)
        ).json()
        request = {
            "revision": session["revision"],
            "plan_revision": reviewer_plan["revision"],
            "member": 1,
            "prompt": "Review the report structure independently",
            "approve_paid": False,
        }
        with patch(
            "studio.backend.collaboration.text_turn",
            return_value=("COMPLETED", "Reviewed outline", {"input_tokens": 5, "output_tokens": 7}),
        ) as execute:
            first = await self.client.post(path + "/contribute", headers=headers, json=request)
            self.assertEqual(first.status_code, 200, first.text)
            session = first.json()
            self.assertEqual(execute.call_count, 1)
            self.assertEqual(
                execute.call_args.args[1], [{"role": "user", "content": request["prompt"]}]
            )
            self.assertIsNone(session["members"][0]["record"])
            self.assertEqual(session["members"][1]["record"]["run"]["input_tokens"], 5)
            self.assertEqual(session["attempted_count"], 1)
            self.assertEqual(
                (
                    await self.client.post(path + "/contribute", headers=headers, json=request)
                ).status_code,
                409,
            )
            request["revision"] = session["revision"]
            self.assertEqual(
                (
                    await self.client.post(path + "/contribute", headers=headers, json=request)
                ).status_code,
                409,
            )
            self.assertEqual(execute.call_count, 1)
        author_plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        request.update(
            member=0,
            plan_revision=author_plan["revision"],
            prompt="Draft the report. Reviewed excerpt: Reviewed outline",
        )
        with patch(
            "studio.backend.collaboration.text_turn", return_value=("COMPLETED", "Draft", {})
        ) as execute:
            second = await self.client.post(path + "/contribute", headers=headers, json=request)
            self.assertEqual(second.status_code, 200, second.text)
            session = second.json()
            self.assertEqual(
                execute.call_args.args[1], [{"role": "user", "content": request["prompt"]}]
            )
        self.assertEqual(session["completed_count"], 2)
        self.assertEqual(
            [e["stage"] for e in session["members"][0]["record"]["run"]["events"]],
            ["accepted", "model_started", "model_finished", "finished"],
        )
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            self.assertEqual((await restarted.get(path, headers=auth)).json(), session)
            listing = (await restarted.get(endpoint, headers=auth)).json()
            self.assertEqual(listing["sessions"][0]["completed_count"], 2)
        self.assertEqual(
            (await self.client.get("/api/v1/playground/history", headers=headers)).json()["runs"],
            [],
        )
        self.assertEqual(
            (
                await self.client.post(
                    path + "/delete",
                    headers=headers,
                    json={"revision": session["revision"], "confirmation": "wrong"},
                )
            ).status_code,
            409,
        )
        deleted = await self.client.post(
            path + "/delete",
            headers=headers,
            json={"revision": session["revision"], "confirmation": session["title"]},
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["sessions"], [])

    async def test_collaboration_paid_guard_and_no_tool_dispatch(self):
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        headers = await self.headers()
        created = await self.client.post(
            "/api/v1/collaborations",
            headers=headers,
            json={
                "title": "Writing",
                "objective": "Improve an article",
                "assignments": [
                    {"agent": "my-test-agent", "role": "Author", "responsibility": "Draft"},
                    {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                ],
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        session = created.json()
        path = "/api/v1/collaborations/" + session["id"] + "/contribute"
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        body = {
            "revision": session["revision"],
            "plan_revision": plan["revision"],
            "member": 0,
            "prompt": "Draft a short article",
            "approve_paid": False,
        }
        requests = []

        def transport(url, headers, payload, timeout):
            requests.append(json.loads(json.dumps(payload)))
            return {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Draft article"}],
                    }
                ],
                "usage": {"input_tokens": 20, "output_tokens": 10},
            }

        def factory(*args, **kwargs):
            return OpenAIProvider(*args, transport=transport, **kwargs)

        with patch("studio.backend.playground.OpenAIProvider", side_effect=factory):
            self.assertEqual(
                (await self.client.post(path, headers=headers, json=body)).status_code, 403
            )
            self.assertEqual(requests, [])
            body["approve_paid"] = True
            result = await self.client.post(path, headers=headers, json=body)
            self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["tools"], [])
        self.assertEqual(requests[0]["input"], [{"role": "user", "content": body["prompt"]}])
        self.assertEqual(result.json()["members"][0]["record"]["run"]["output_tokens"], 10)
        self.assertIsNone(result.json()["members"][1]["record"])

    async def test_saved_key_in_one_session_does_not_lock_the_others(self):
        headers = await self.headers()
        endpoint = "/api/v1/collaborations"
        assignments = [
            {"agent": "text-assistant", "role": role, "responsibility": "Help"}
            for role in ("Author", "Reviewer")
        ]
        ids = []
        for title, objective in (("Ordinary", "Write"), ("Other", "Mention fixture-key")):
            created = await self.client.post(
                endpoint,
                headers=headers,
                json={"title": title, "objective": objective, "assignments": assignments},
            )
            self.assertEqual(created.status_code, 201, created.text)
            ids.append(created.json()["id"])
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        listing = await self.client.get(endpoint, headers=headers)
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual(len(listing.json()["sessions"]), 2)
        detail = await self.client.get(f"{endpoint}/{ids[1]}", headers=headers)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["objective"], "Mention [redacted]")
