"""Offline playground HTTP tests."""

import asyncio
import json
import threading
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.providers import Call, Turn
from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase


class PlaygroundApiTests(StudioApiTestCase):
    async def test_streamed_playground_partial_cancel_and_recovery_marker(self):
        headers = await self.headers()
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        published = threading.Event()
        release = threading.Event()

        def stream(prepared, messages, publish, cancelled):
            publish("Partial answer")
            published.set()
            release.wait(3)
            return "CANCELLED" if cancelled() else "COMPLETED", None, {}

        with patch("studio.backend.playground.stream_text_turn", side_effect=stream):
            try:
                response = await self.client.post(
                    "/api/v1/playground/run",
                    headers=headers,
                    json={
                        "agent": "text-assistant",
                        "revision": plan["revision"],
                        "prompt": "Draft",
                        "approve_paid": False,
                        "stream": True,
                    },
                )
                self.assertEqual(response.status_code, 202, response.text)
                self.assertTrue(await asyncio.to_thread(published.wait, 2))
                run_id = response.json()["run_id"]
                active = (await self.client.get("/api/v1/playground/run", headers=headers)).json()[
                    "run"
                ]
                self.assertEqual(active["response"], "Partial answer")
                marker = (
                    await self.client.get("/api/v1/playground/history/" + run_id, headers=headers)
                ).json()
                self.assertEqual(marker["run"]["outcome"], "INTERRUPTED")
                self.assertIsNone(marker["run"]["response"])
                async with AsyncClient(
                    transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
                    base_url="http://127.0.0.1",
                ) as restarted:
                    token = (await restarted.get("/api/v1/session")).json()["token"]
                    auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
                    recovered = (
                        await restarted.get("/api/v1/playground/run", headers=auth)
                    ).json()["run"]
                    self.assertEqual(recovered["outcome"], "INTERRUPTED")
                cancelled = await self.client.post(
                    "/api/v1/playground/cancel", headers=headers, json={"run_id": run_id}
                )
                self.assertEqual(cancelled.json()["run"]["status"], "CANCELLING")
                self.assertIsNone(cancelled.json()["run"]["response"])
            finally:
                release.set()
            terminal = await self.wait_playground(headers)
        self.assertEqual(terminal["status"], "CANCELLED")
        self.assertTrue(terminal["history_saved"])
        stored = (
            await self.client.get("/api/v1/playground/history/" + run_id, headers=headers)
        ).json()
        self.assertEqual(stored["run"]["status"], "CANCELLED")

    async def test_playground_offline_demo_and_scope(self):
        headers = await self.headers()
        endpoint = "/api/v1/playground/run"
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        self.assertTrue(plan["ready"])
        body = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Hello",
            "approve_paid": False,
        }
        self.assertEqual((await self.client.post(endpoint, json=body)).status_code, 403)
        with patch(
            "studio.backend.playground.OpenAIProvider", side_effect=AssertionError("live call")
        ):
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=body)).status_code, 202
            )
            result = await self.wait_playground(headers)
        self.assertEqual(result["status"], "COMPLETED")
        self.assertIn("Offline scaffold demo", result["response"])
        self.assertEqual(
            [event["stage"] for event in result["events"]],
            ["accepted", "model_started", "model_finished", "finished"],
        )
        self.assertIsNone(result["input_tokens"])
        self.assertTrue(result["history_saved"])
        self.assertTrue((self.root / ".agent-state/studio-runs.sqlite3").is_file())

    async def test_playground_paid_approval_revision_and_redaction(self):
        headers = await self.headers()
        env = self.root / ".env"
        env.write_text("OPENAI_API_KEY=synthetic-secret\n")
        endpoint = "/api/v1/playground/run"
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        self.assertTrue(plan["ready"])
        body = {
            "agent": "my-test-agent",
            "revision": plan["revision"],
            "prompt": "Hello",
            "approve_paid": False,
        }
        with patch("studio.backend.playground.OpenAIProvider") as factory:
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=body)).status_code, 403
            )
            factory.assert_not_called()
            env.write_text("OPENAI_API_KEY=synthetic-replacement\n")
            body["approve_paid"] = True
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=body)).status_code, 409
            )
            factory.assert_not_called()
            current = (
                await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
            ).json()
            body["revision"] = current["revision"]
            self.assertNotIn("synthetic-replacement", json.dumps(current))
            factory.return_value.history = []
            factory.return_value.next.return_value = Turn(
                text="Hello synthetic-replacement", usage={"input_tokens": 3, "output_tokens": 4}
            )
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=body)).status_code, 202
            )
            result = await self.wait_playground(headers)
            self.assertEqual(result["response"], "Hello [redacted]")
            self.assertEqual(result["input_tokens"], 3)
            self.assertEqual(factory.call_args.args[4], [])
            factory.return_value.next.assert_called_once()

    async def test_playground_never_dispatches_model_tool_calls(self):
        headers = await self.headers()
        (self.root / ".env").write_text("OPENAI_API_KEY=synthetic-secret\n")
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        with (
            patch("studio.backend.playground.OpenAIProvider") as factory,
            patch("studio.backend.playground.no_dispatch") as dispatch,
        ):
            factory.return_value.history = []
            factory.return_value.next.return_value = Turn(
                calls=[Call("fake", "get_service_status", {})]
            )
            body = {
                "agent": "my-test-agent",
                "revision": plan["revision"],
                "prompt": "Hello",
                "approve_paid": True,
            }
            self.assertEqual(
                (
                    await self.client.post("/api/v1/playground/run", headers=headers, json=body)
                ).status_code,
                202,
            )
            result = await self.wait_playground(headers)
            self.assertEqual(result["outcome"], "BUDGET_EXHAUSTED")
            dispatch.assert_not_called()
            factory.return_value.next.assert_called_once()

    async def test_playground_cancellation_keeps_single_active_slot(self):
        headers = await self.headers()
        (self.root / ".env").write_text("OPENAI_API_KEY=synthetic-secret\n")
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        release = threading.Event()
        entered = threading.Event()

        def delayed(*args):
            entered.set()
            release.wait(3)
            return Turn(text="Should be discarded")

        with patch("studio.backend.playground.OpenAIProvider") as factory:
            factory.return_value.history = []
            factory.return_value.next.side_effect = delayed
            body = {
                "agent": "my-test-agent",
                "revision": plan["revision"],
                "prompt": "Hello",
                "approve_paid": True,
            }
            try:
                started = await self.client.post(
                    "/api/v1/playground/run", headers=headers, json=body
                )
                self.assertEqual(started.status_code, 202)
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                cancelled = await self.client.post(
                    "/api/v1/playground/cancel",
                    headers=headers,
                    json={"run_id": started.json()["run_id"]},
                )
                self.assertEqual(cancelled.json()["run"]["status"], "CANCELLING")
                endpoint = "/api/v1/agents/my-test-agent/lifecycle"
                preview = (await self.client.get(endpoint, headers=headers)).json()
                self.assertTrue(preview["active_run"])
                for action in ("archive", "delete", "duplicate"):
                    blocked = await self.client.post(
                        endpoint,
                        headers=headers,
                        json={
                            "action": action,
                            "revision": preview["revision"],
                            "confirmation": "my-test-agent",
                            "new_name": "copy-agent",
                        },
                    )
                    self.assertEqual(blocked.status_code, 409)
                self.assertEqual(
                    (
                        await self.client.post("/api/v1/playground/run", headers=headers, json=body)
                    ).status_code,
                    409,
                )
            finally:
                release.set()
            result = await self.wait_playground(headers)
            self.assertEqual(result["status"], "CANCELLED")
            self.assertIsNone(result["response"])
