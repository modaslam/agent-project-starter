"""Offline tests for importing, reviewing and saving reusable instructions."""

from unittest.mock import patch

from studio.tests.api_test_case import StudioApiTestCase


class ResourceTests(StudioApiTestCase):
    async def test_skill_import_previews_before_save_and_project_skills_are_read_only(self):
        skill = self.root / ".agents/skills/project-skill/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("# Project procedure", encoding="utf-8")
        headers = await self.headers()
        self.assertEqual((await self.client.get("/api/v1/skills")).status_code, 403)
        url = "https://example.com/raw/SKILL.md"
        with patch("runtime.web_reader.fetch", return_value=("# Imported", "text/plain", False)):
            preview = await self.client.post(
                "/api/v1/skills/import-preview", json={"url": url}, headers=headers
            )
        self.assertEqual(preview.json(), {"text": "# Imported"})
        index = await self.client.get("/api/v1/skills", headers=headers)
        self.assertEqual(index.json(), [{"name": "project-skill", "source": "project"}])
        protected = await self.client.post(
            "/api/v1/skills", json={"name": "project-skill", **preview.json()}, headers=headers
        )
        self.assertEqual(protected.status_code, 409)
        self.assertEqual(skill.read_text(encoding="utf-8"), "# Project procedure")

        draft = {"name": "local-skill", **preview.json()}
        created = await self.client.post("/api/v1/skills", json=draft, headers=headers)
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["source"], "studio")
        edit = {**draft, "text": "# Reviewed", "revision": created.json()["revision"]}
        saved = await self.client.post("/api/v1/skills", json=edit, headers=headers)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(
            (await self.client.post("/api/v1/skills", json=edit, headers=headers)).status_code, 409
        )
        reopened = await self.client.get("/api/v1/skills/local-skill", headers=headers)
        self.assertEqual(reopened.json()["text"], "# Reviewed")

    async def test_web_preview_requires_a_session_and_returns_inert_excerpt(self):
        url = "https://example.com/article"
        html = (
            "<title>Article</title><script>ignored()</script><article>Read &amp; review</article>"
        )
        with patch("runtime.web_reader.fetch", return_value=(html, "text/html", False)) as fetch:
            blocked = await self.client.post("/api/v1/web/preview", json={"url": url})
            self.assertEqual(blocked.status_code, 403)
            fetch.assert_not_called()
            preview = await self.client.post(
                "/api/v1/web/preview", json={"url": url}, headers=await self.headers()
            )
        self.assertEqual(
            preview.json(),
            {
                "title": "Article",
                "url": url,
                "text": "Read & review",
                "truncated": False,
            },
        )
