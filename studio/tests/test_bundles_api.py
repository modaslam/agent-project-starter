"""Offline, validated workspace bundle transfers and recovery."""

from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase

PATH = "/api/v1/bundles"


class BundlesApiTests(StudioApiTestCase):
    async def sample(self):
        agent = await self.editor()
        roles = [
            {"agent": "my-test-agent", "role": "Author", "responsibility": "Write a fixture"},
            {"agent": "absent-reviewer", "role": "Reviewer", "responsibility": "Review a fixture"},
        ]
        graph = {
            "objective": "Improve a fixture",
            "handoffs": [{"source": 0, "target": 1}],
            "layout": [{"x": 48, "y": 64}, None],
        }
        return {
            "version": 1,
            "agents": [
                {
                    "name": agent["name"],
                    "toolset": agent["toolset"],
                    "settings": agent["settings"],
                    "instructions": agent["instructions"],
                }
            ],
            "knowledge": [
                {
                    "agent": agent["name"],
                    "documents": [
                        {
                            "title": "Fixture note",
                            "source": "Fixture",
                            "text": "A synthetic note",
                            "collection_name": "Reviewed",
                        }
                    ],
                }
            ],
            "roles": roles,
            "teams": [{"title": "Fixture team", "roles": ["Author", "Reviewer"], **graph}],
            "workflows": [{"title": "Fixture workflow", "assignments": roles, **graph}],
        }

    async def review(self, bundle, headers, **extra):
        response = await self.client.post(
            PATH + "/preview", headers=headers, json={"bundle": bundle, **extra}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_review_resolve_and_round_trip_all_assets(self):
        headers = await self.headers()
        bundle = await self.sample()
        unauthorized = await self.client.post(PATH + "/preview", json={"bundle": bundle})
        self.assertEqual(unauthorized.status_code, 403)
        blocked = await self.review(bundle, headers)
        self.assertFalse(blocked["ready"])
        self.assertFalse((self.root / ".agent-state").exists())
        self.assertEqual(
            {
                row["source"]
                for row in blocked["rows"]
                if row["kind"] == "agent" and row["status"] == "conflict"
            },
            {"my-test-agent", "absent-reviewer"},
        )
        fixes = [
            {"key": "agent:my-test-agent", "target": "portable-copy"},
            {"key": "agent:absent-reviewer", "target": "text-assistant", "reuse": True},
        ]
        approved = await self.review(bundle, headers, resolutions=fixes)
        self.assertTrue(approved["ready"], approved)
        self.assertFalse((self.root / ".agent-state").exists())
        body = {"bundle": bundle, "resolutions": fixes, "revision": approved["revision"]}
        imported = await self.client.post(PATH + "/import", headers=headers, json=body)
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertEqual(imported.json()["entries"], 6)
        self.assertEqual(
            (await self.client.post(PATH + "/import", headers=headers, json=body)).status_code, 409
        )
        copied = await self.client.get("/api/v1/agents/portable-copy/editor", headers=headers)
        self.assertEqual(copied.status_code, 200, copied.text)
        self.assertEqual(copied.json()["instructions"], bundle["agents"][0]["instructions"])
        catalog = (await self.client.get("/api/v1/organizations", headers=headers)).json()
        self.assertEqual(
            [entry["agent"] for entry in catalog["roles"]], ["portable-copy", "text-assistant"]
        )
        team = catalog["teams"][0]
        self.assertEqual(team["layout"], bundle["teams"][0]["layout"])
        sessions = (await self.client.get("/api/v1/collaborations", headers=headers)).json()
        workflow = sessions["sessions"][0]
        self.assertEqual(workflow["attempted_count"], 0)
        exported = await self.client.post(
            PATH + "/export",
            headers=headers,
            json={
                "agents": ["portable-copy"],
                "knowledge": ["portable-copy"],
                "teams": [team["id"]],
                "workflows": [workflow["id"]],
            },
        )
        self.assertEqual(exported.status_code, 200, exported.text)
        portable = exported.json()
        self.assertEqual(portable["knowledge"][0]["documents"], bundle["knowledge"][0]["documents"])
        self.assertEqual(portable["workflows"][0]["handoffs"], bundle["workflows"][0]["handoffs"])
        self.assertEqual(portable["workflows"][0]["layout"], bundle["workflows"][0]["layout"])
        self.assertNotIn("role_ids", exported.text)
        self.assertNotIn("agent_definition", exported.text)
        self.assertNotIn("run_id", exported.text)

    async def test_stale_and_invalid_reviews_cannot_write(self):
        headers = await self.headers()
        template = await self.sample()
        entry = {**template["agents"][0], "name": "portable-copy"}
        bundle = {"version": 1, "agents": [entry]}
        approved = await self.review(bundle, headers)
        self.assertTrue(approved["ready"])
        changed = {"version": 1, "agents": [{**entry, "instructions": "Unreviewed change"}]}
        response = await self.client.post(
            PATH + "/import",
            headers=headers,
            json={"bundle": changed, "revision": approved["revision"]},
        )
        self.assertEqual(response.status_code, 409)
        for invalid in ({"version": 2}, {"version": 1, "agents": [{**entry, "path": "../file"}]}):
            response = await self.client.post(
                PATH + "/preview", headers=headers, json={"bundle": invalid}
            )
            self.assertEqual(response.status_code, 422)
        self.assertFalse((self.root / ".agent-state").exists())
        self.assertFalse((self.root / "runtime/agents/portable-copy").exists())

    async def test_interrupted_import_can_resume_after_restart(self):
        headers = await self.headers()
        fixture = await self.sample()
        entry = {**fixture["agents"][0], "name": "portable-copy"}
        role = {**fixture["roles"][0], "agent": entry["name"]}
        skill = {"name": "resume-skill", "text": "# Reusable fixture"}
        bundle = {"version": 1, "agents": [entry], "roles": [role], "skills": [skill]}
        approved = await self.review(bundle, headers)
        with patch(
            "studio.backend.organizations.Organizations.save", side_effect=OSError("fixture")
        ):
            interrupted = await self.client.post(
                PATH + "/import",
                headers=headers,
                json={"bundle": bundle, "revision": approved["revision"]},
            )
        self.assertEqual(interrupted.status_code, 409)
        self.assertTrue((self.root / "runtime/agents/portable-copy/definition.json").is_file())
        self.assertEqual(
            (self.root / ".agent-state/studio-skills/resume-skill.md").read_bytes(),
            skill["text"].encode(),
        )
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            headers = {**headers, "X-Studio-Token": token}
            pending = (await restarted.get(PATH + "/pending", headers=headers)).json()
            self.assertEqual(pending["revision"], approved["revision"])
            resumed = await restarted.post(
                PATH + "/resume", headers=headers, json={"revision": pending["revision"]}
            )
            self.assertEqual(resumed.status_code, 200, resumed.text)
            self.assertIsNone((await restarted.get(PATH + "/pending", headers=headers)).json())
            catalog = (await restarted.get("/api/v1/organizations", headers=headers)).json()
            self.assertEqual(len(catalog["roles"]), 1)
            restored = await restarted.get("/api/v1/skills/resume-skill", headers=headers)
            self.assertEqual(restored.json()["text"], skill["text"])

    async def test_blocked_pending_import_can_be_discarded(self):
        headers = await self.headers()
        bundle = {"version": 1, "skills": [{"name": "blocked-skill", "text": "# Bundled"}]}
        approved = await self.review(bundle, headers)
        body = {"bundle": bundle, "revision": approved["revision"]}
        with patch(
            "studio.backend.bundle_storage.apply_initialization", side_effect=OSError("fixture")
        ):
            failed = await self.client.post(PATH + "/import", headers=headers, json=body)
        self.assertEqual(failed.status_code, 409)
        local = self.root / ".agent-state/studio-skills/blocked-skill.md"
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text("# Local", encoding="utf-8")

        revision = {"revision": approved["revision"]}
        resumed = await self.client.post(PATH + "/resume", headers=headers, json=revision)
        self.assertEqual(resumed.status_code, 409)
        self.assertIn("blocked-skill.md", resumed.json()["detail"])
        stale = await self.client.post(
            PATH + "/discard", headers=headers, json={"revision": "0" * 64}
        )
        self.assertEqual(stale.status_code, 409)
        discarded = await self.client.post(PATH + "/discard", headers=headers, json=revision)
        self.assertEqual(discarded.status_code, 200, discarded.text)
        self.assertIsNone((await self.client.get(PATH + "/pending", headers=headers)).json())
        self.assertEqual(local.read_text(encoding="utf-8"), "# Local")

        other = {"version": 1, "skills": [{"name": "other-skill", "text": "# Other"}]}
        approved = await self.review(other, headers)
        imported = await self.client.post(
            PATH + "/import",
            headers=headers,
            json={"bundle": other, "revision": approved["revision"]},
        )
        self.assertEqual(imported.status_code, 200, imported.text)

    async def test_skill_transfer_reviews_collisions_and_round_trips_text(self):
        headers = await self.headers()
        source = {"name": "shared-procedure", "text": "# Reviewed\n\nPreserve café text.\n"}
        body = {"version": 1, "skills": [source]}
        original = await self.review(body, headers)
        self.assertTrue(original["ready"])
        self.assertFalse((self.root / ".agent-state").exists())

        canonical = self.root / ".agents/skills/shared-procedure/SKILL.md"
        canonical.parent.mkdir(parents=True)
        canonical.write_text("# Project procedure", encoding="utf-8")
        response = await self.client.post(
            PATH + "/import",
            headers=headers,
            json={"bundle": body, "revision": original["revision"]},
        )
        self.assertEqual(response.status_code, 409)
        blocked = await self.review(body, headers)
        self.assertEqual(blocked["rows"][0]["status"], "conflict")
        fixes = [{"key": "skill:shared-procedure", "target": "local-procedure"}]
        approved = await self.review(body, headers, resolutions=fixes)
        response = await self.client.post(
            PATH + "/import",
            headers=headers,
            json={"bundle": body, "resolutions": fixes, "revision": approved["revision"]},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["entries"], 1)
        self.assertEqual(canonical.read_text(encoding="utf-8"), "# Project procedure")

        repeat = await self.review(body, headers, resolutions=fixes)
        self.assertEqual(repeat["rows"][0]["status"], "skip")
        self.assertFalse(repeat["ready"])
        for name, expected in (("shared-procedure", 422), ("local-procedure", 200)):
            exported = await self.client.post(
                PATH + "/export", json={"skills": [name]}, headers=headers
            )
            self.assertEqual(exported.status_code, expected, exported.text)
        self.assertEqual(exported.json()["skills"], [{**source, "name": "local-procedure"}])

    async def test_skill_import_rejects_invalid_entries_and_full_library(self):
        headers = await self.headers()
        for name, text in (("../untrusted", "# Fixture"), ("valid-name", " \0 ")):
            result = await self.review(
                {"version": 1, "skills": [{"name": name, "text": text}]}, headers
            )
            self.assertEqual(result["rows"][0]["status"], "conflict")
            self.assertFalse(result["ready"])
        folder = self.root / ".agent-state/studio-skills"
        folder.mkdir(parents=True)
        for index in range(63):
            (folder / f"existing-{index}.md").write_text("Example", encoding="utf-8")
        result = await self.review(
            {
                "version": 1,
                "skills": [
                    {"name": "first", "text": "First"},
                    {"name": "second", "text": "Second"},
                ],
            },
            headers,
        )
        self.assertEqual([row["status"] for row in result["rows"]], ["add", "conflict"])
        self.assertFalse(result["ready"])
        self.assertFalse((folder / "first.md").exists())
