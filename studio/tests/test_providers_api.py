"""Offline providers HTTP tests."""

from unittest.mock import patch

from studio.tests.api_test_case import StudioApiTestCase


class ProvidersApiTests(StudioApiTestCase):
    async def test_model_discovery_requires_explicit_authenticated_request(self):
        headers = await self.headers()
        endpoint = "/api/v1/providers/openai/models"
        with patch(
            "studio.backend.discovery.get", return_value={"data": [{"id": "fixture-model"}]}
        ) as transport:
            self.assertEqual((await self.client.get(endpoint)).status_code, 403)
            self.assertEqual(
                (await self.client.get(endpoint, headers=headers)).json()["status"], "missing_key"
            )
            (self.root / ".env").write_text("OPENAI_API_KEY=fictional-discovery-key\n")
            self.assertEqual(
                (await self.client.get(endpoint, headers=headers)).json()["status"], "not_loaded"
            )
            self.assertEqual(
                (await self.client.post(endpoint, json={"discover": True})).status_code, 403
            )
            self.assertEqual(
                (
                    await self.client.post(endpoint, headers=headers, json={"discover": False})
                ).status_code,
                422,
            )
            transport.assert_not_called()
            loaded = await self.client.post(endpoint, headers=headers, json={"discover": True})
            self.assertEqual(loaded.status_code, 200)
            self.assertEqual(loaded.json()["models"], ["fixture-model"])
            self.assertNotIn("fictional-discovery-key", loaded.text)
            self.assertEqual(
                (await self.client.get(endpoint, headers=headers)).json(), loaded.json()
            )
            self.assertEqual(
                (
                    await self.client.post(
                        "/api/v1/providers/demo/models", headers=headers, json={"discover": True}
                    )
                ).status_code,
                422,
            )
            transport.assert_called_once()

    async def test_provider_credentials_write_only_and_revision_checked(self):
        path = self.root / ".env"
        path.write_text("# Keep this\nAGENT_MODEL=test-model\nOTHER=value\n", encoding="utf-8")
        headers = await self.headers()
        self.assertEqual((await self.client.get("/api/v1/providers")).status_code, 403)
        initial = await self.client.get("/api/v1/providers", headers=headers)
        body = {"revision": initial.json()["revision"], "credential": "synthetic-test-key"}
        url = "/api/v1/providers/openai"
        self.assertEqual((await self.client.put(url, json=body)).status_code, 403)
        saved = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertNotIn(body["credential"], saved.text)
        self.assertIn("OTHER=value", path.read_text())
        self.assertIn("OPENAI_API_KEY=synthetic-test-key", path.read_text())
        self.assertEqual((await self.client.put(url, headers=headers, json=body)).status_code, 409)
        body = {"revision": saved.json()["revision"], "credential": "bad\nAGENT_MODEL=other"}
        invalid = await self.client.put(url, headers=headers, json=body)
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn("AGENT_MODEL", invalid.text)
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            statuses = (await self.client.get("/api/v1/providers", headers=headers)).json()
            row = next(row for row in statuses["providers"] if row["provider"] == "openai")
            self.assertEqual(row["source"], "exported")
            self.assertFalse(row["configured"])
        removed = await self.client.put(url, headers=headers, json={**body, "credential": None})
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(path.read_text(), "# Keep this\nAGENT_MODEL=test-model\nOTHER=value\n")

    async def test_gui_overrides_removes_and_restores_an_inherited_key(self):
        headers = await self.headers()
        path = self.root / ".env"
        url = "/api/v1/providers/openai"
        with (
            patch.dict("os.environ", {"OPENAI_API_KEY": "synthetic-inherited-key"}) as exported,
            patch("studio.backend.discovery.get", return_value={"data": []}) as transport,
        ):
            initial = (await self.client.get("/api/v1/providers", headers=headers)).json()
            self.assertEqual(initial["providers"][1]["source"], "exported")
            saved = await self.client.put(
                url,
                headers=headers,
                json={"revision": initial["revision"], "credential": "synthetic-project-key"},
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertNotIn("synthetic-project-key", saved.text)
            self.assertNotIn("synthetic-inherited-key", saved.text)
            status = saved.json()
            self.assertTrue(status["providers"][1]["use_project_key"])
            self.assertEqual(status["providers"][1]["source"], "dotenv")
            await self.client.post(url + "/models", headers=headers, json={"discover": True})
            self.assertEqual(
                transport.call_args.args[1]["Authorization"], "Bearer synthetic-project-key"
            )
            removed = await self.client.put(
                url, headers=headers, json={"revision": status["revision"], "credential": None}
            )
            self.assertEqual(removed.status_code, 200, removed.text)
            status = removed.json()
            self.assertTrue(status["providers"][1]["use_project_key"])
            self.assertFalse(status["providers"][1]["configured"])
            self.assertNotIn("synthetic-project-key", path.read_text())
            discovery = await self.client.post(
                url + "/models", headers=headers, json={"discover": True}
            )
            self.assertEqual(discovery.json()["status"], "missing_key")
            transport.assert_called_once()
            restored = await self.client.put(
                url,
                headers=headers,
                json={"revision": status["revision"], "credential": None, "use_environment": True},
            )
            self.assertEqual(restored.status_code, 200, restored.text)
            self.assertEqual(restored.json()["providers"][1]["source"], "exported")
            self.assertEqual(exported["OPENAI_API_KEY"], "synthetic-inherited-key")

    async def test_placeholder_key_is_rejected(self):
        headers = await self.headers()
        initial = (await self.client.get("/api/v1/providers", headers=headers)).json()
        rejected = await self.client.put(
            "/api/v1/providers/openai",
            headers=headers,
            json={"revision": initial["revision"], "credential": "test"},
        )
        self.assertEqual(rejected.status_code, 422)
        self.assertIn("too short", rejected.json()["detail"])
        self.assertFalse((self.root / ".env").exists())

    async def test_provider_file_creation_and_invalid_env(self):
        headers = await self.headers()
        path = self.root / ".env"
        initial = (await self.client.get("/api/v1/providers", headers=headers)).json()
        saved = await self.client.put(
            "/api/v1/providers/claude",
            headers=headers,
            json={"revision": initial["revision"], "credential": "synthetic-claude"},
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(path.read_text(), "ANTHROPIC_API_KEY=synthetic-claude\n")
        path.write_text("ANTHROPIC_API_KEY=one\nANTHROPIC_API_KEY=two\n")
        self.assertEqual(
            (await self.client.get("/api/v1/providers", headers=headers)).status_code, 409
        )
