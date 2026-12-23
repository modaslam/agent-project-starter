"""Offline conversations HTTP tests."""

import asyncio
import json
import sqlite3
import threading
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.providers import OpenAIProvider
from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase


class ConversationsApiTests(StudioApiTestCase):
    async def test_streamed_conversation_progress_and_cancel_during_request(self):
        headers = await self.headers()
        created = await self.client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"agent": "text-assistant", "title": "Streaming"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        thread = created.json()
        path = "/api/v1/conversations/" + thread["id"]
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        published = threading.Event()
        release = threading.Event()

        def stream(prepared, messages, publish, cancelled):
            publish("Live draft")
            published.set()
            release.wait(3)
            return "CANCELLED" if cancelled() else "COMPLETED", None, {}

        with patch("studio.backend.live.stream_text_turn", side_effect=stream):
            task = asyncio.create_task(
                self.client.post(
                    path + "/send",
                    headers=headers,
                    json={
                        "revision": thread["revision"],
                        "plan_revision": plan["revision"],
                        "prompt": "Draft",
                        "approve_paid": False,
                        "stream": True,
                    },
                )
            )
            try:
                self.assertTrue(await asyncio.to_thread(published.wait, 2))
                self.assertEqual((await self.client.get("/api/v1/live")).status_code, 403)
                progress = (await self.client.get("/api/v1/live", headers=headers)).json()["active"]
                self.assertEqual(progress["surface"], "conversation")
                self.assertEqual(progress["owner"], thread["id"])
                self.assertEqual(progress["response"], "Live draft")
                # Reopening the conversation must show the running turn, not wait for its reply.
                async with asyncio.timeout(2):
                    reopened = await self.client.get(path, headers=headers)
                running = reopened.json()["runs"][0]
                self.assertEqual(running["prompt"], "Draft")
                self.assertEqual(running["run"]["run_id"], progress["run_id"])
                cancelled = await self.client.post(
                    "/api/v1/live/cancel", headers=headers, json={"run_id": progress["run_id"]}
                )
                self.assertEqual(cancelled.status_code, 200)
                self.assertEqual(cancelled.json()["active"]["status"], "CANCELLING")
            finally:
                release.set()
            result = await task
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["runs"][0]["run"]["status"], "CANCELLED")
        self.assertIsNone((await self.client.get("/api/v1/live", headers=headers)).json()["active"])

    async def test_workspace_stays_usable_and_run_is_protected_during_inference(self):
        headers = await self.headers()
        fields = {"agent": "my-test-agent", "title": "Slow reply"}
        config = self.root / "runtime/agents/my-test-agent/config.json"
        settings = json.loads(config.read_text(encoding="utf-8"))
        config.write_text(json.dumps({**settings, "provider": "demo"}), encoding="utf-8")
        created = await self.client.post("/api/v1/conversations", headers=headers, json=fields)
        thread = created.json()
        path = "/api/v1/conversations/" + thread["id"]
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        body = {
            "revision": thread["revision"],
            "plan_revision": plan["revision"],
            "prompt": "Draft",
            "approve_paid": False,
        }
        started, release = threading.Event(), threading.Event()

        def slow(prepared, messages):
            started.set()
            release.wait(10)
            return "COMPLETED", "Saved reply", {}

        with patch("studio.backend.conversations.text_turn", side_effect=slow):
            task = asyncio.create_task(self.client.post(path + "/send", headers=headers, json=body))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                async with asyncio.timeout(3):
                    workspace = await self.client.get("/api/v1/workspace", headers=headers)
                    self.assertEqual(workspace.status_code, 200)
                    preview = await self.client.get(
                        "/api/v1/agents/my-test-agent/lifecycle", headers=headers
                    )
                    self.assertTrue(preview.json()["active_run"])
                    second = await self.client.post(path + "/send", headers=headers, json=body)
                    self.assertEqual(second.status_code, 409)
                    run = await self.client.post(
                        "/api/v1/playground/run",
                        headers=headers,
                        json={
                            "agent": "my-test-agent",
                            "prompt": "Overlap",
                            "revision": plan["revision"],
                            "approve_paid": False,
                        },
                    )
                    self.assertEqual(run.status_code, 409, run.text)
                    # The current revision would otherwise allow a change that loses the reply.
                    active = sqlite3.connect(
                        self.root / ".agent-state/studio-conversations.sqlite3"
                    )
                    revision = active.execute("SELECT revision FROM records").fetchone()[0]
                    active.close()
                    change = await self.client.post(
                        path + "/change",
                        headers=headers,
                        json={"action": "archive", "revision": revision},
                    )
                    self.assertEqual(change.status_code, 409)
                reading = asyncio.create_task(self.client.get(path, headers=headers))
                await asyncio.sleep(0.1)
                self.assertFalse(reading.done())
            finally:
                release.set()
            sent = await task
        self.assertEqual(sent.status_code, 200, sent.text)
        self.assertEqual((await reading).json()["runs"][0]["run"]["response"], "Saved reply")
        current = sent.json()
        again = await self.client.post(
            path + "/send", headers=headers, json={**body, "revision": current["revision"]}
        )
        self.assertEqual(again.status_code, 200, again.text)

    async def test_conversation_followup_after_restart_uses_real_provider_message_contract(self):
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        headers = await self.headers()
        endpoint = "/api/v1/conversations"
        created = await self.client.post(
            endpoint,
            headers=headers,
            json={
                "agent": "my-test-agent",
                "title": "Follow-ups",
            },
        )
        self.assertEqual(created.status_code, 201)
        thread = created.json()
        endpoint += "/" + thread["id"]
        plan_path = "/api/v1/agents/my-test-agent/playground"
        plan = (await self.client.get(plan_path, headers=headers)).json()
        body = {
            "revision": thread["revision"],
            "plan_revision": plan["revision"],
            "prompt": "Remember blue.",
            "approve_paid": False,
        }
        requests = []

        def transport(url, headers, payload, timeout):
            requests.append(payload)
            # Copy the outbound input before the provider extends its history.
            requests[-1] = json.loads(json.dumps(payload))
            return {
                "status": "completed",
                "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": "Blue."}]}
                ],
                "usage": {"input_tokens": 10, "output_tokens": 2},
            }

        def factory(*args, **kwargs):
            return OpenAIProvider(*args, transport=transport, **kwargs)

        with patch("studio.backend.playground.OpenAIProvider", side_effect=factory):
            denied = await self.client.post(endpoint + "/send", headers=headers, json=body)
            self.assertEqual(denied.status_code, 403)
            self.assertEqual(requests, [])
            body["approve_paid"] = True
            first = await self.client.post(endpoint + "/send", headers=headers, json=body)
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(first.json()["runs"][0]["run"]["input_tokens"], 10)
            stale = await self.client.post(endpoint + "/send", headers=headers, json=body)
            self.assertEqual(stale.status_code, 409)
            async with AsyncClient(
                transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
                base_url="http://127.0.0.1",
            ) as restarted:
                token = (await restarted.get("/api/v1/session")).json()["token"]
                auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
                resumed = (await restarted.get(endpoint, headers=auth)).json()
                plan = (await restarted.get(plan_path, headers=auth)).json()
                second = await restarted.post(
                    endpoint + "/send",
                    headers=auth,
                    json={
                        "revision": resumed["revision"],
                        "plan_revision": plan["revision"],
                        "prompt": "Which color?",
                        "approve_paid": True,
                    },
                )
                self.assertEqual(second.status_code, 200, second.text)
                self.assertEqual(second.json()["run_count"], 2)
        self.assertEqual(len(requests), 2)
        self.assertEqual(
            requests[1]["input"],
            [
                {"role": "user", "content": "Remember blue."},
                {"role": "assistant", "content": "Blue."},
                {"role": "user", "content": "Which color?"},
            ],
        )
        self.assertEqual(requests[1]["tools"], [])

    async def test_saved_key_in_one_conversation_does_not_lock_the_others(self):
        headers = await self.headers()
        endpoint = "/api/v1/conversations"
        ids = []
        for title in ("Ordinary", "About fixture-key"):
            created = await self.client.post(
                endpoint, headers=headers, json={"agent": "text-assistant", "title": title}
            )
            self.assertEqual(created.status_code, 201, created.text)
            ids.append(created.json()["id"])
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        listing = await self.client.get(endpoint, headers=headers)
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual(
            {item["title"] for item in listing.json()["threads"]}, {"Ordinary", "About [redacted]"}
        )
        detail = await self.client.get(f"{endpoint}/{ids[1]}", headers=headers)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertNotIn("fixture-key", detail.text)
        deleted = await self.client.post(
            f"{endpoint}/{ids[1]}/change",
            headers=headers,
            json={
                "action": "delete",
                "revision": detail.json()["revision"],
                "confirmation": "About [redacted]",
            },
        )
        self.assertLess(deleted.status_code, 300, deleted.text)
        remaining = (await self.client.get(endpoint, headers=headers)).json()["threads"]
        self.assertEqual([item["title"] for item in remaining], ["Ordinary"])
