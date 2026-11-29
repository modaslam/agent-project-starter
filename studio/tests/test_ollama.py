"""Offline verification of local model discovery and explicit Studio tests."""

from unittest.mock import ANY, patch

from studio.tests.api_test_case import StudioApiTestCase

PATH = "/api/v1/playground/local-models"
MODEL = "fixture:latest"
DIGEST = "a" * 64


class OllamaTests(StudioApiTestCase):
    async def test_discovery_readiness_and_explicit_text_run(self):
        headers = await self.headers()
        with patch("runtime.ollama._request") as upstream:
            upstream.side_effect = self.ollama
            response = await self.client.get(PATH, headers=headers)
            self.assertEqual(response.json(), {"models": [MODEL, "untagged"], "truncated": False})
            response = await self.client.get(
                PATH + "/readiness", params={"model": MODEL}, headers=headers
            )
            self.assertEqual(response.json(), {"digest": DIGEST})
            self.assertEqual(
                [call.args[0] for call in upstream.call_args_list],
                ["/api/status", "/api/tags", "/api/status", "/api/tags", "/api/show"],
            )
            response = await self.client.post(
                PATH + "/run",
                json={"model": MODEL, "digest": DIGEST, "prompt": "Sample prompt"},
                headers=headers,
            )
            self.assertEqual(
                response.json(), {"response": "Synthetic answer", "metrics_saved": True}
            )
            upstream.assert_called_with(
                "/api/chat",
                {
                    "model": MODEL,
                    "messages": [{"role": "user", "content": "Sample prompt"}],
                    "stream": False,
                    "options": {"num_predict": 512},
                },
                timeout=ANY,
            )
        history = await self.client.get("/api/v1/playground/history", headers=headers)
        self.assertEqual(history.json()["runs"], [])
        activity = (await self.client.get("/api/v1/analytics", headers=headers)).json()["runs"]
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity[0]["source"], "local-test")
        self.assertEqual(activity[0]["model"], MODEL)

    async def test_run_rechecks_cloud_and_model_before_dispatch(self):
        headers = await self.headers()
        body = {"model": MODEL, "digest": DIGEST, "prompt": "Sample prompt"}
        with patch("runtime.ollama._request") as upstream:
            result = await self.client.post(PATH + "/run", json=body)
            self.assertEqual(result.status_code, 403)
            upstream.assert_not_called()
            upstream.return_value = {"cloud": {"disabled": False}}
            result = await self.client.post(PATH + "/run", json=body, headers=headers)
            self.assertEqual(result.status_code, 409)
            upstream.assert_called_once_with("/api/status", timeout=ANY)
            upstream.reset_mock()
            upstream.side_effect = self.ollama
            for change in (
                {"model": "missing:latest"},
                {"model": "alias:latest"},
                {"digest": "b" * 64},
            ):
                result = await self.client.post(
                    PATH + "/run", json={**body, **change}, headers=headers
                )
                self.assertEqual(result.status_code, 409)
            self.assertNotIn("/api/chat", [call.args[0] for call in upstream.call_args_list])

    async def test_saved_agent_runs_locally_and_persists_results(self):
        name = "my-test-agent"
        endpoint = f"/api/v1/agents/{name}"
        headers = await self.headers()
        editor = await self.editor()
        updated = await self.client.put(
            endpoint + "/config",
            json={
                "revision": editor["config_revision"],
                "settings": {**editor["settings"], "provider": "ollama", "model": "fixture"},
            },
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual((await self.editor())["settings"]["provider"], "ollama")
        with patch("runtime.ollama._request", side_effect=self.ollama) as upstream:
            readiness = (await self.client.get(endpoint + "/readiness")).json()
            self.assertEqual(readiness["status"], "READY")
            self.assertFalse(readiness["network_checked"])
            plan = (await self.client.get(endpoint + "/playground", headers=headers)).json()
            self.assertTrue(plan["ready"])
            upstream.assert_not_called()
            for stream in (False, True):
                result = await self.client.post(
                    "/api/v1/playground/run",
                    json={
                        "agent": name,
                        "revision": plan["revision"],
                        "prompt": "Sample prompt",
                        "approve_paid": False,
                        "stream": stream,
                    },
                    headers=headers,
                )
                self.assertEqual(result.status_code, 202, result.text)
                run = await self.wait_playground(headers)
                self.assertEqual(run["provider"], "ollama")
                self.assertEqual(run["status"], "COMPLETED")
                self.assertEqual(run["response"], "Synthetic answer")
            self.assertEqual(
                [call.args[0] for call in upstream.call_args_list],
                ["/api/status", "/api/tags", "/api/show", "/api/chat"] * 2,
            )
            wire = upstream.call_args.args[1]
            self.assertEqual(wire["model"], "fixture")
            self.assertEqual([item["role"] for item in wire["messages"]], ["system", "user"])
            self.assertNotIn("tools", wire)
        history = (await self.client.get("/api/v1/playground/history", headers=headers)).json()
        self.assertEqual([entry["provider"] for entry in history["runs"]], ["ollama", "ollama"])

    async def test_ollama_conversation_and_collaboration_without_paid_approval(self):
        headers = await self.headers()
        created = await self.client.post(
            "/api/v1/agents",
            json={
                "name": "local-writer",
                "purpose": "Write synthetic examples",
                "provider": "ollama",
                "model": MODEL,
                "toolset": "none",
            },
            headers=headers,
        )
        self.assertEqual(created.status_code, 201, created.text)
        plan = (
            await self.client.get("/api/v1/agents/local-writer/playground", headers=headers)
        ).json()
        thread = (
            await self.client.post(
                "/api/v1/conversations",
                headers=headers,
                json={"agent": "local-writer", "title": "Local conversation"},
            )
        ).json()
        with patch("runtime.ollama._request", side_effect=self.ollama) as upstream:
            for prompt in ("First prompt", "Follow-up"):
                result = await self.client.post(
                    f"/api/v1/conversations/{thread['id']}/send",
                    headers=headers,
                    json={
                        "revision": thread["revision"],
                        "plan_revision": plan["revision"],
                        "prompt": prompt,
                        "approve_paid": False,
                        "stream": True,
                    },
                )
                self.assertEqual(result.status_code, 200, result.text)
                thread = result.json()
            self.assertEqual(len(thread["runs"]), 2)
            self.assertEqual(
                upstream.call_args.args[1]["messages"][1:],
                [
                    {"role": "user", "content": "First prompt"},
                    {"role": "assistant", "content": "Synthetic answer"},
                    {"role": "user", "content": "Follow-up"},
                ],
            )
            created = await self.client.post(
                "/api/v1/collaborations",
                headers=headers,
                json={
                    "title": "Local team",
                    "objective": "Write and review",
                    "assignments": [
                        {"agent": "local-writer", "role": "Writer", "responsibility": "Write"},
                        {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                    ],
                },
            )
            self.assertEqual(created.status_code, 201, created.text)
            session = created.json()
            contributed = await self.client.post(
                f"/api/v1/collaborations/{session['id']}/contribute",
                headers=headers,
                json={
                    "revision": session["revision"],
                    "plan_revision": plan["revision"],
                    "member": 0,
                    "prompt": "Write an example",
                    "approve_paid": False,
                    "stream": True,
                },
            )
            self.assertEqual(contributed.status_code, 200, contributed.text)
            members = contributed.json()["members"]
            self.assertEqual(members[0]["record"]["run"]["response"], "Synthetic answer")
            self.assertIsNone(members[1]["record"])

    @staticmethod
    def ollama(path, body=None, *, timeout):
        if path == "/api/status":
            return {"cloud": {"disabled": True}}
        if path == "/api/tags":
            return {
                "models": [
                    {"model": MODEL, "digest": DIGEST},
                    {"model": "untagged", "digest": DIGEST},
                    {"model": "alias:latest", "digest": DIGEST, "remote_host": "example.invalid"},
                    {"model": "fixture:cloud", "digest": DIGEST},
                ]
            }
        if path == "/api/show":
            return {"capabilities": ["completion"]}
        if path == "/api/chat":
            return {"done": True, "message": {"role": "assistant", "content": "Synthetic answer"}}
        raise AssertionError(f"Unexpected Ollama path {path}")
