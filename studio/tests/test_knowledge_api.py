"""Offline knowledge HTTP tests."""

from studio.tests.api_test_case import StudioApiTestCase


class KnowledgeApiTests(StudioApiTestCase):
    async def test_vector_index_api_requires_scope_and_current_revision(self):
        headers = await self.headers()
        endpoint = "/api/v1/agents/my-test-agent/knowledge"
        self.assertEqual((await self.client.get(endpoint + "/index")).status_code, 403)
        initial = (await self.client.get(endpoint + "/index", headers=headers)).json()
        self.assertEqual(initial["status"], "missing")
        body = {"revision": initial["revision"], "action": "rebuild"}
        self.assertEqual((await self.client.post(endpoint + "/index", json=body)).status_code, 403)
        saved = await self.client.put(
            endpoint,
            headers=headers,
            json={
                "revision": initial["revision"],
                "id": None,
                "title": "Test note",
                "source": "Synthetic",
                "text": "Return warranty exchange",
            },
        )
        self.assertEqual(saved.status_code, 200)
        preview_path = endpoint + "/index/preview"
        self.assertEqual((await self.client.get(preview_path)).status_code, 403)
        preview = (await self.client.get(preview_path, headers=headers)).json()
        self.assertEqual(preview["revision"], saved.json()["revision"])
        self.assertEqual(preview["chunks"][0]["text"], "Return warranty exchange")
        self.assertEqual(preview["chunks"][0]["source"], "Synthetic")
        self.assertEqual(preview["chunks"][0]["offset"], 0)
        self.assertFalse((self.root / ".agent-state/studio-vectors").exists())
        self.assertEqual(
            (await self.client.post(endpoint + "/index", headers=headers, json=body)).status_code,
            409,
        )
        ready = await self.client.post(
            endpoint + "/index",
            headers=headers,
            json={"revision": preview["revision"], "action": "rebuild"},
        )
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json()["status"], "ready")
        hit = await self.client.post(
            endpoint + "/retrieve", headers=headers, json={"query": "warranty", "mode": "hybrid"}
        )
        self.assertEqual(hit.status_code, 200)
        self.assertEqual(hit.json()["hits"][0]["title"], "Test note")
        self.assertEqual(
            (
                await self.client.post(
                    endpoint + "/retrieve", json={"query": "warranty", "mode": "semantic"}
                )
            ).status_code,
            403,
        )

    async def test_knowledge_crud_search_and_agent_isolation(self):
        headers = await self.headers()
        url = "/api/v1/agents/my-test-agent/knowledge"
        initial = (await self.client.get(url, headers=headers)).json()
        self.assertEqual(initial["documents"], [])
        self.assertFalse((self.root / ".agent-state").exists())
        body = {
            "revision": initial["revision"],
            "title": "Product guide",
            "source": "Synthetic fixture",
            "text": "Warranty coverage lasts twelve months.",
        }
        self.assertEqual((await self.client.put(url, json=body)).status_code, 403)
        saved = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(saved.status_code, 200, saved.text)
        current = saved.json()
        document = current["documents"][0]
        self.assertTrue((self.root / ".agent-state/studio-knowledge/my-test-agent.json").is_file())
        self.assertEqual((await self.client.put(url, headers=headers, json=body)).status_code, 409)
        hit = await self.client.post(
            url + "/search", headers=headers, json={"query": "WARRANTY coverage"}
        )
        self.assertEqual(hit.json()["hits"][0]["matched_terms"], 2)
        self.assertEqual(hit.json()["hits"][0]["source"], "Synthetic fixture")
        unrelated = await self.client.post(
            "/api/v1/agents/text-assistant/knowledge/search",
            headers=headers,
            json={"query": "warranty"},
        )
        self.assertEqual(unrelated.json()["hits"], [])
        edited = await self.client.put(
            url,
            headers=headers,
            json={
                **body,
                "id": document["id"],
                "revision": current["revision"],
                "text": "Replacement text",
            },
        )
        self.assertEqual(edited.json()["documents"][0]["text"], "Replacement text")
        self.assertEqual((await self.client.get(url, headers=headers)).json(), edited.json())
        removed = await self.client.post(
            url + "/remove",
            headers=headers,
            json={"id": document["id"], "revision": edited.json()["revision"]},
        )
        self.assertEqual(removed.json()["documents"], [])

    async def test_knowledge_rejects_credentials_invalid_agents_and_symlinks(self):
        headers = await self.headers()
        (self.root / ".env").write_text("OPENAI_API_KEY=synthetic-key\n")
        url = "/api/v1/agents/my-test-agent/knowledge"
        initial = (await self.client.get(url, headers=headers)).json()
        body = {
            "revision": initial["revision"],
            "title": "Note",
            "source": "Fixture",
            "text": "synthetic-key",
        }
        rejected = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(rejected.status_code, 409)
        self.assertNotIn("synthetic-key", rejected.text)
        self.assertEqual(
            (
                await self.client.get("/api/v1/agents/not-found/knowledge", headers=headers)
            ).status_code,
            404,
        )
        folder = self.root / ".agent-state/studio-knowledge"
        folder.mkdir(parents=True)
        try:
            (folder / "my-test-agent.json").symlink_to(self.root / ".env")
        except OSError:
            self.skipTest("Symlink creation unavailable")
        response = await self.client.get(url, headers=headers)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("synthetic-key", response.text)
