"""Offline organizations HTTP tests."""

from httpx import ASGITransport, AsyncClient

from studio.backend.app import create_app
from studio.tests.api_test_case import StudioApiTestCase


class OrganizationsApiTests(StudioApiTestCase):
    async def test_organization_catalog_revisions_references_and_persistence(self):
        url = "/api/v1/organizations"
        headers = await self.headers()
        self.assertEqual((await self.client.get(url)).status_code, 403)
        empty = (await self.client.get(url, headers=headers)).json()
        self.assertIsNone(empty["revision"])
        self.assertFalse((self.root / ".agent-state").exists())

        async def save(path, revision, **fields):
            return await self.client.post(
                f"{url}/{path}", headers=headers, json={"revision": revision, **fields}
            )

        author = {"agent": "my-test-agent", "role": "Author", "responsibility": "Draft a memo"}
        first = await save("roles", None, role=author)
        self.assertEqual(first.status_code, 200)
        initial_revision = first.json()["revision"]
        author_id = first.json()["roles"][0]["id"]
        reviewer = {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"}
        self.assertEqual((await save("roles", None, role=reviewer)).status_code, 409)
        second = (await save("roles", initial_revision, role=reviewer)).json()
        reviewer_id = second["roles"][1]["id"]
        revision = second["revision"]
        team = {"title": "Memo team", "objective": "Improve a short memo"}
        layout = [None, {"x": 80, "y": 160}]
        for invalid_fields in (
            {"role_ids": [author_id, author_id]},
            {"role_ids": [author_id, "0" * 32]},
            {"role_ids": [author_id, reviewer_id], "layout": [None]},
            {"role_ids": [author_id, reviewer_id], "layout": [None, {"x": 705, "y": 160}]},
            {"role_ids": [author_id, reviewer_id], "layout": [None, {"x": 80, "y": True}]},
            {
                "role_ids": [author_id, reviewer_id],
                "handoffs": [{"source": 0, "target": 1}, {"source": 1, "target": 0}],
            },
        ):
            result = await save("teams", revision, team={**team, **invalid_fields})
            self.assertEqual(result.status_code, 422)

        saved = await save(
            "teams",
            revision,
            team={
                **team,
                "role_ids": [author_id, reviewer_id],
                "handoffs": [{"source": 0, "target": 1}],
                "layout": layout,
            },
        )
        self.assertEqual(saved.status_code, 200)
        catalog = saved.json()
        self.assertEqual(catalog["teams"][0]["layout"], layout)
        revision = catalog["revision"]
        blocked = await save("delete", revision, kind="role", id=author_id, confirmation="Author")
        self.assertEqual(blocked.status_code, 409)
        edited = await save("roles", revision, id=author_id, role={**author, "role": "Writer"})
        self.assertEqual(edited.status_code, 200)
        catalog = edited.json()
        self.assertEqual(catalog["teams"][0]["role_ids"], [author_id, reviewer_id])
        self.assertEqual(catalog["roles"][0]["role"], "Writer")

        # The team survives a server restart, even if its agent is now unavailable.
        (self.root / "runtime/agents/my-test-agent/definition.json").unlink()
        restarted = create_app(self.root, serve_frontend=False)
        async with AsyncClient(
            transport=ASGITransport(app=restarted), base_url="http://127.0.0.1"
        ) as client:
            token = (await client.get("/api/v1/session")).json()["token"]
            self.assertEqual(
                (await client.get(url, headers={"X-Studio-Token": token})).json(), catalog
            )
        self.assertFalse((self.root / ".agent-state/studio-collaboration.sqlite3").exists())

        team_id = catalog["teams"][0]["id"]
        edited = await save(
            "teams",
            catalog["revision"],
            id=team_id,
            team={**team, "role_ids": [author_id, reviewer_id]},
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["teams"][0]["layout"], layout)
        reset = await save(
            "teams",
            edited.json()["revision"],
            id=team_id,
            team={**team, "role_ids": [author_id, reviewer_id], "layout": None},
        )
        self.assertEqual(reset.status_code, 200)
        self.assertIsNone(reset.json()["teams"][0]["layout"])
        revision = reset.json()["revision"]
        self.assertEqual(
            (
                await save("delete", revision, kind="team", id=team_id, confirmation="wrong")
            ).status_code,
            409,
        )
        deleted = await save("delete", revision, kind="team", id=team_id, confirmation="Memo team")
        result = await save(
            "delete", deleted.json()["revision"], kind="role", id=author_id, confirmation="Writer"
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["teams"], [])
        self.assertEqual([role["id"] for role in result.json()["roles"]], [reviewer_id])

    async def test_organization_mutations_do_not_store_or_echo_credentials(self):
        secret = "synthetic-provider-placeholder"
        (self.root / ".env").write_text(f"OPENAI_API_KEY={secret}\n", encoding="utf-8")
        url = "/api/v1/organizations/roles"
        body = {
            "revision": None,
            "role": {"agent": "text-assistant", "role": "Writer", "responsibility": secret},
        }
        headers = await self.headers()
        self.assertEqual((await self.client.post(url, json=body)).status_code, 403)
        untrusted = {**headers, "Origin": "http://localhost:5173"}
        self.assertEqual(
            (await self.client.post(url, headers=untrusted, json=body)).status_code, 403
        )
        response = await self.client.post(url, headers=headers, json=body)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn(secret, response.text)
        self.assertFalse((self.root / ".agent-state").exists())
