"""Offline presentation HTTP tests."""

import json
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.providers import OpenAIProvider
from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase


class PresentationApiTests(StudioApiTestCase):
    async def test_openui_format_preserves_existing_conversation_turns(self):
        headers = await self.headers()
        editor = await self.editor()
        config_path = "/api/v1/agents/my-test-agent/config"
        updated = await self.client.put(
            config_path,
            headers=headers,
            json={
                "revision": editor["config_revision"],
                "settings": {
                    **editor["settings"],
                    "provider": "demo",
                    "response_format": "markdown",
                },
            },
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        plan_path = "/api/v1/agents/my-test-agent/playground"
        markdown = (await self.client.get(plan_path, headers=headers)).json()
        created = await self.client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"agent": "my-test-agent", "title": "Existing conversation"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        thread = created.json()
        path = "/api/v1/conversations/" + thread["id"]
        sent = await self.client.post(
            path + "/send",
            headers=headers,
            json={
                "revision": thread["revision"],
                "plan_revision": markdown["revision"],
                "prompt": "Hello",
                "approve_paid": False,
            },
        )
        self.assertEqual(sent.status_code, 200, sent.text)
        prior = sent.json()
        editor = updated.json()
        changed = await self.client.put(
            config_path,
            headers=headers,
            json={
                "revision": editor["config_revision"],
                "settings": {**editor["settings"], "response_format": "openui"},
            },
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        plan = (await self.client.get(plan_path, headers=headers)).json()
        self.assertEqual(plan["response_format"], "openui")
        self.assertNotEqual(markdown["revision"], plan["revision"])
        body = {
            "revision": prior["revision"],
            "plan_revision": markdown["revision"],
            "prompt": "Show report",
            "approve_paid": False,
            "stream": True,
        }
        self.assertEqual(
            (await self.client.post(path + "/send", headers=headers, json=body)).status_code, 409
        )
        body["plan_revision"] = plan["revision"]
        result = await self.client.post(path + "/send", headers=headers, json=body)
        self.assertEqual(result.status_code, 200, result.text)
        runs = result.json()["runs"]
        self.assertEqual(runs[0], prior["runs"][0])
        self.assertEqual(runs[0]["run"]["response_format"], "markdown")
        self.assertEqual(runs[1]["run"]["response_format"], "openui")
        self.assertTrue(runs[1]["run"]["response"].startswith("root = Card("))
        self.assertEqual(runs[1]["run"]["status"], "COMPLETED")
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            reopened = (await restarted.get(path, headers=auth)).json()
            self.assertEqual(reopened["runs"], runs)

    async def test_openui_playground_uses_instructions_and_existing_paid_guard(self):
        from studio.backend.presentation import OPENUI_INSTRUCTIONS, demo_openui

        editor = await self.editor()
        headers = await self.headers()
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        saved = await self.client.put(
            "/api/v1/agents/my-test-agent/config",
            headers=headers,
            json={
                "revision": editor["config_revision"],
                "settings": {**editor["settings"], "response_format": "openui"},
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        body = {
            "agent": "my-test-agent",
            "revision": plan["revision"],
            "prompt": "Render a report",
            "approve_paid": False,
        }
        with patch(
            "studio.backend.playground.stream_text_turn",
            return_value=("COMPLETED", demo_openui(), {"input_tokens": 7, "output_tokens": 8}),
        ) as execute:
            body["stream"] = True
            self.assertEqual(
                (
                    await self.client.post("/api/v1/playground/run", headers=headers, json=body)
                ).status_code,
                403,
            )
            execute.assert_not_called()
            body["approve_paid"] = True
            started = await self.client.post("/api/v1/playground/run", headers=headers, json=body)
            self.assertEqual(started.status_code, 202)
            run = await self.wait_playground(headers)
        self.assertIn(OPENUI_INSTRUCTIONS, execute.call_args.args[0].instructions)
        self.assertEqual(run["response"], demo_openui())
        self.assertEqual(run["response_format"], "openui")
        self.assertEqual(run["output_tokens"], 8)

    async def test_structured_format_configuration_and_persistence(self):
        editor = await self.editor()
        headers = await self.headers()
        plan_path = "/api/v1/agents/my-test-agent/playground"
        original = (await self.client.get(plan_path, headers=headers)).json()
        self.assertEqual(original["response_format"], "markdown")
        saved = await self.client.put(
            "/api/v1/agents/my-test-agent/config",
            headers=headers,
            json={
                "revision": editor["config_revision"],
                "settings": {
                    **editor["settings"],
                    "provider": "demo",
                    "response_format": "structured",
                },
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        plan = (await self.client.get(plan_path, headers=headers)).json()
        self.assertEqual(plan["response_format"], "structured")
        self.assertNotEqual(original["revision"], plan["revision"])
        body = {
            "agent": "my-test-agent",
            "revision": plan["revision"],
            "prompt": "Show an example",
            "approve_paid": False,
        }
        with patch(
            "studio.backend.playground.OpenAIProvider", side_effect=AssertionError("live call")
        ):
            started = await self.client.post("/api/v1/playground/run", headers=headers, json=body)
            self.assertEqual(started.status_code, 202)
            result = await self.wait_playground(headers)
            self.assertEqual(result["response_format"], "structured")
            self.assertEqual(json.loads(result["response"])["version"], 1)
            self.assertTrue(result["history_saved"])
            created = await self.client.post(
                "/api/v1/conversations",
                headers=headers,
                json={
                    "agent": "my-test-agent",
                    "title": "Structured chat",
                    "run_id": result["run_id"],
                },
            )
            self.assertEqual(created.status_code, 201, created.text)
            thread = created.json()
            endpoint = "/api/v1/conversations/" + thread["id"]
            sent = await self.client.post(
                endpoint + "/send",
                headers=headers,
                json={
                    "revision": thread["revision"],
                    "plan_revision": plan["revision"],
                    "prompt": "Follow-up",
                    "approve_paid": False,
                },
            )
            self.assertEqual(sent.status_code, 200, sent.text)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            reopened = (await restarted.get(endpoint, headers=auth)).json()
            self.assertEqual(reopened["run_count"], 2)
            for item in reopened["runs"]:
                self.assertEqual(item["run"]["response_format"], "structured")
                self.assertEqual(json.loads(item["run"]["response"])["version"], 1)
                self.assertEqual(item["run"]["events"][-1]["stage"], "finished")

    async def test_structured_live_request_keeps_paid_guard_and_original_text(self):
        from studio.backend.presentation import demo_response

        headers = await self.headers()
        editor = await self.editor()
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        saved = await self.client.put(
            "/api/v1/agents/my-test-agent/config",
            headers=headers,
            json={
                "revision": editor["config_revision"],
                "settings": {**editor["settings"], "response_format": "structured"},
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        requests = []
        answer = demo_response()

        def transport(url, headers, payload, timeout):
            requests.append(payload)
            return {
                "status": "completed",
                "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": answer}]}
                ],
                "usage": {"input_tokens": 100, "output_tokens": 50},
            }

        def factory(*args, **kwargs):
            return OpenAIProvider(*args, transport=transport, **kwargs)

        body = {
            "agent": "my-test-agent",
            "revision": plan["revision"],
            "prompt": "Show a report",
            "approve_paid": False,
        }
        with patch("studio.backend.playground.OpenAIProvider", side_effect=factory):
            denied = await self.client.post("/api/v1/playground/run", headers=headers, json=body)
            self.assertEqual(denied.status_code, 403)
            self.assertEqual(requests, [])
            body["approve_paid"] = True
            started = await self.client.post("/api/v1/playground/run", headers=headers, json=body)
            self.assertEqual(started.status_code, 202)
            run = await self.wait_playground(headers)
        self.assertEqual(len(requests), 1)
        self.assertIn("Studio response presentation", requests[0]["instructions"])
        self.assertEqual(requests[0]["tools"], [])
        self.assertEqual(run["response"], answer)
        self.assertEqual(run["response_format"], "structured")
        self.assertEqual(run["input_tokens"], 100)
        self.assertEqual(run["output_tokens"], 50)
