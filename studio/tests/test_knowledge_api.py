"""Offline knowledge HTTP tests."""

from studio.tests.api_test_case import StudioApiTestCase


class KnowledgeApiTests(StudioApiTestCase):
    async def test_reviewed_chunking_is_saved_with_the_index(self):
        headers = await self.headers()
        endpoint = "/api/v1/agents/my-test-agent/knowledge"
        base = (await self.client.get(endpoint, headers=headers)).json()
        text = "alpha " * 90 + "warranty exchange " + "beta " * 80 + "policy"
        saved = await self.client.put(
            endpoint,
            headers=headers,
            json={
                "revision": base["revision"],
                "title": "Guide",
                "source": "Synthetic",
                "text": text,
            },
        )
        self.assertEqual(saved.status_code, 200)
        url = endpoint + "/index/preview"
        invalid = await self.client.get(url, headers=headers, params={"size": 400, "overlap": 1})
        self.assertEqual(invalid.status_code, 422)
        draft = await self.client.get(url, headers=headers, params={"size": 600, "overlap": 100})
        self.assertEqual(draft.status_code, 200)
        reviewed = draft.json()
        pairs = {chunk["offset"]: chunk["text"] for chunk in reviewed["chunks"]}
        self.assertEqual(pairs, {0: text[:600], 500: text[500:1100]})
        self.assertFalse((self.root / ".agent-state/studio-vectors").exists())
        body = {
            "action": "rebuild",
            **{key: reviewed[key] for key in ("revision", "chunking", "preview_token")},
        }
        mismatch = await self.client.post(
            endpoint + "/index",
            headers=headers,
            json={**body, "chunking": {"size": 700, "overlap": 100}},
        )
        self.assertEqual(mismatch.status_code, 409)
        ready = await self.client.post(endpoint + "/index", headers=headers, json=body)
        self.assertEqual(ready.status_code, 200)
        status = (await self.client.get(endpoint + "/index", headers=headers)).json()
        self.assertEqual(status["chunking"], {"size": 600, "overlap": 100})
        result = await self.client.post(
            endpoint + "/retrieve", headers=headers, json={"query": "warranty", "mode": "hybrid"}
        )
        hit = result.json()["hits"][0]
        self.assertEqual(hit["excerpt"], pairs[hit["offset"]])
        keyword = await self.client.post(
            endpoint + "/search", headers=headers, json={"query": "warranty"}
        )
        self.assertIn(keyword.json()["hits"][0]["excerpt"], pairs.values())

    async def test_search_collection_filters_every_mode_and_preserves_unassigned_documents(self):
        headers = await self.headers()
        endpoint = "/api/v1/agents/my-test-agent/knowledge"
        current = (await self.client.get(endpoint, headers=headers)).json()
        for title, group in (("Warranty", "Support"), ("Renewal", "Sales"), ("Legacy", None)):
            fields = {"collection_name": group} if group else {}
            saved = await self.client.put(
                endpoint,
                headers=headers,
                json={
                    "revision": current["revision"],
                    "title": title,
                    "source": "Synthetic",
                    "text": "Warranty exchange policy",
                    **fields,
                },
            )
            self.assertEqual(saved.status_code, 200)
            current = saved.json()
        original = current["documents"][0]
        saved = await self.client.put(
            endpoint,
            headers=headers,
            json={
                "revision": current["revision"],
                "id": original["id"],
                "title": original["title"],
                "source": original["source"],
                "text": original["text"],
            },
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["documents"][0]["collection_name"], "Support")
        index = await self.client.post(
            endpoint + "/index",
            headers=headers,
            json={
                "revision": saved.json()["revision"],
                "action": "rebuild",
            },
        )
        self.assertEqual(index.status_code, 200)
        self.assertEqual(index.json()["collections"], ["Sales", "Support"])
        for path, fields in (
            ("search", {}),
            ("retrieve", {"mode": "semantic"}),
            ("retrieve", {"mode": "hybrid"}),
        ):
            with self.subTest(path=path, fields=fields):
                body = {"query": "warranty", **fields}
                all_hits = await self.client.post(f"{endpoint}/{path}", headers=headers, json=body)
                self.assertEqual(
                    {hit["title"] for hit in all_hits.json()["hits"]},
                    {"Warranty", "Renewal", "Legacy"},
                )
                scoped = await self.client.post(
                    f"{endpoint}/{path}",
                    headers=headers,
                    json={**body, "collection_name": "support"},
                )
                self.assertEqual([hit["title"] for hit in scoped.json()["hits"]], ["Warranty"])
        settings_url = endpoint + "/retrieval-settings"
        edit = {
            "revision": None,
            "settings": {"default_mode": "hybrid", "limit": 1, "semantic_weight": 0},
        }
        self.assertEqual((await self.client.put(settings_url, json=edit)).status_code, 403)
        rejected = await self.client.put(
            settings_url, headers=headers, json={**edit, "settings": {"limit": 9}}
        )
        self.assertEqual(rejected.status_code, 422)
        updated = await self.client.put(settings_url, headers=headers, json=edit)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            (await self.client.put(settings_url, headers=headers, json=edit)).status_code, 409
        )
        status = (await self.client.get(endpoint + "/index", headers=headers)).json()
        self.assertEqual(status["status"], "ready")
        self.assertEqual(status["retrieval_preferences"], updated.json())
        for path, fields in (("search", {}), ("retrieve", {"mode": "hybrid"})):
            body = {"query": "warranty", **fields}
            default_hits = (
                await self.client.post(f"{endpoint}/{path}", headers=headers, json=body)
            ).json()["hits"]
            self.assertEqual(len(default_hits), 1)
            overridden = (
                await self.client.post(
                    f"{endpoint}/{path}", headers=headers, json={**body, "limit": 2}
                )
            ).json()["hits"]
            self.assertEqual(len(overridden), 2)
            if path == "retrieve":
                self.assertEqual(default_hits[0]["score"], 1.0)
                weighted = (
                    await self.client.post(
                        f"{endpoint}/{path}", headers=headers, json={**body, "semantic_weight": 100}
                    )
                ).json()["hits"]
                self.assertAlmostEqual(weighted[0]["score"], weighted[0]["similarity"])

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
