"""Exercise Studio through ASGI; model providers must never be constructed."""

import asyncio
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from runtime.definitions import ROOT
from runtime.initializer import apply_initialization, plan_initialization
from runtime.providers import Call, OpenAIProvider, Turn
from studio.backend.app import create_app


class StudioApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        # Copy only the starter fixtures required by the service, never a user's
        # generated agent directories or local project configuration.
        for relative in (
            "runtime/definitions.py",
            "runtime/agent.md",
            "runtime/agents/text.md",
            "knowledge/index.md",
            "knowledge/project.md",
            "evals/cases.json",
        ):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        plan = plan_initialization(
            "my-test-agent",
            root=self.root,
            purpose="Synthetic diagnostics",
            toolset="diagnostics",
            overrides={"provider": "openai", "model": "test-model"},
        )
        apply_initialization(plan)
        self.app = create_app(self.root, serve_frontend=False)
        self.client = AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://127.0.0.1"
        )
        self.addAsyncCleanup(self.client.aclose)
        self.env = patch.dict("os.environ", {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    async def headers(self):
        token = (await self.client.get("/api/v1/session")).json()["token"]
        return {"Origin": "http://127.0.0.1", "X-Studio-Token": token}

    async def editor(self):
        response = await self.client.get(
            "/api/v1/agents/my-test-agent/editor", headers=await self.headers()
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_catalog_discovers_builtin_and_project_agents(self):
        raw = await self.client.get("/api/v1/workspace")
        self.assertEqual(raw.status_code, 200)
        rows = {row["name"]: row for row in raw.json()["agents"]}
        self.assertEqual(rows["diagnostics"]["tool_count"], 1)
        self.assertEqual(rows["text-assistant"]["tool_count"], 0)
        self.assertEqual(rows["my-test-agent"]["provider"], "openai")
        self.assertEqual(rows["my-test-agent"]["config_status"], "configured")
        self.assertEqual(rows["my-test-agent"]["model"], "test-model")
        self.assertNotIn("instructions", raw.text)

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
        for invalid_fields in (
            {"role_ids": [author_id, author_id]},
            {"role_ids": [author_id, "0" * 32]},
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
            },
        )
        self.assertEqual(saved.status_code, 200)
        catalog = saved.json()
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
        revision = catalog["revision"]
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

    async def test_doctor_reads_env_without_echoing_or_calling_models(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=studio-private-placeholder\n", encoding="utf-8"
        )
        with (
            patch("runtime.providers.OpenAIProvider", side_effect=AssertionError("model called")),
            patch("runtime.providers.post", side_effect=AssertionError("network")),
        ):
            result = await self.client.get("/api/v1/agents/my-test-agent/readiness")
        self.assertEqual(result.status_code, 200)
        body = result.json()
        self.assertEqual(body["status"], "READY")
        self.assertFalse(body["network_checked"])
        self.assertFalse(body["write_probe"])
        self.assertNotIn("studio-private-placeholder", result.text)
        self.assertFalse((self.root / ".agent-state").exists())

    async def test_missing_key_returns_blocking_check(self):
        body = (await self.client.get("/api/v1/agents/my-test-agent/readiness")).json()
        self.assertEqual(body["status"], "NOT_READY")
        self.assertTrue(
            any(
                check["code"] == "API_KEY_MISSING" and check["status"] == "FAIL"
                for check in body["checks"]
            )
        )

    async def test_invalid_config_is_reported_and_never_echoed(self):
        (self.root / "runtime/agents/my-test-agent/config.json").write_text(
            '{"key":"secret-value"}', encoding="utf-8"
        )
        raw = await self.client.get("/api/v1/agents/my-test-agent/readiness")
        self.assertEqual(raw.json()["checks"][0]["code"], "CONFIG_INVALID")
        self.assertNotIn("secret-value", raw.text)

    async def test_invalid_environment_is_reported_without_values(self):
        (self.root / ".env").write_text('OPENAI_API_KEY="private-token', encoding="utf-8")
        raw = await self.client.get("/api/v1/workspace")
        self.assertEqual(raw.json()["environment_status"], "invalid")
        self.assertNotIn("private-token", raw.text)

    async def test_model_label_never_discloses_env_key(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=private-token\nAGENT_MODEL=private-token\n", encoding="utf-8"
        )
        raw = await self.client.get("/api/v1/workspace")
        self.assertNotIn("private-token", raw.text)
        self.assertTrue(all(row["model"] is None for row in raw.json()["agents"]))

    async def test_http_boundary_and_no_mutations(self):
        self.assertEqual(
            (
                await self.client.get("/api/v1/health", headers={"Host": "example.invalid"})
            ).status_code,
            400,
        )
        self.assertEqual(
            (
                await self.client.get(
                    "/api/v1/workspace", headers={"Origin": "https://example.invalid"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.get("/api/v1/workspace", headers={"Sec-Fetch-Site": "cross-site"})
            ).status_code,
            403,
        )
        self.assertEqual((await self.client.post("/api/v1/workspace", json={})).status_code, 403)
        self.assertEqual(
            (await self.client.get("/api/v1/agents/not-found/readiness")).status_code, 404
        )
        self.assertEqual((await self.client.get("/api/v1/unknown")).status_code, 404)
        self.assertEqual((await self.client.get("/.env")).status_code, 404)
        headers = (await self.client.get("/api/v1/health")).headers
        self.assertEqual(headers["cache-control"], "no-store")
        self.assertEqual(headers["x-frame-options"], "DENY")

    async def test_schema_has_only_intended_endpoints(self):
        schema = self.app.openapi()
        self.assertEqual(
            set(schema["paths"]),
            {
                "/api/v1/health",
                "/api/v1/workspace",
                "/api/v1/agents/{name}/readiness",
                "/api/v1/session",
                "/api/v1/evaluations/cases",
                "/api/v1/evaluations/reviews",
                "/api/v1/evaluations/judge",
                "/api/v1/evaluations/reviews/{review_id}",
                "/api/v1/providers",
                "/api/v1/providers/{provider}",
                "/api/v1/providers/{provider}/models",
                "/api/v1/agents/{name}/playground",
                "/api/v1/agents/{name}/knowledge",
                "/api/v1/agents/{name}/knowledge/remove",
                "/api/v1/agents/{name}/knowledge/search",
                "/api/v1/agents/{name}/knowledge/index",
                "/api/v1/agents/{name}/knowledge/retrieve",
                "/api/v1/playground/run",
                "/api/v1/live",
                "/api/v1/live/cancel",
                "/api/v1/playground/cancel",
                "/api/v1/playground/history",
                "/api/v1/playground/history/{run_id}",
                "/api/v1/playground/history/delete",
                "/api/v1/playground/history/settings",
                "/api/v1/playground/history/archive",
                "/api/v1/playground/history/export",
                "/api/v1/playground/history/import",
                "/api/v1/conversations",
                "/api/v1/conversations/{ident}",
                "/api/v1/conversations/{ident}/change",
                "/api/v1/conversations/{ident}/send",
                "/api/v1/collaborations",
                "/api/v1/collaborations/{ident}",
                "/api/v1/collaborations/{ident}/contribute",
                "/api/v1/collaborations/{ident}/delete",
                "/api/v1/organizations",
                "/api/v1/organizations/roles",
                "/api/v1/organizations/teams",
                "/api/v1/organizations/delete",
                "/api/v1/agents/options",
                "/api/v1/agents",
                "/api/v1/agents/{name}/editor",
                "/api/v1/agents/{name}/lifecycle",
                "/api/v1/agents/{name}/config",
                "/api/v1/agents/{name}/instructions",
            },
        )
        self.assertEqual(
            {
                (path, method)
                for path, methods in schema["paths"].items()
                for method in methods
                if method != "get"
            },
            {
                ("/api/v1/agents", "post"),
                ("/api/v1/evaluations/reviews", "post"),
                ("/api/v1/evaluations/judge", "post"),
                ("/api/v1/providers/{provider}", "put"),
                ("/api/v1/providers/{provider}/models", "post"),
                ("/api/v1/playground/run", "post"),
                ("/api/v1/live/cancel", "post"),
                ("/api/v1/playground/cancel", "post"),
                ("/api/v1/playground/history/delete", "post"),
                ("/api/v1/playground/history/settings", "put"),
                ("/api/v1/playground/history/archive", "post"),
                ("/api/v1/playground/history/export", "post"),
                ("/api/v1/playground/history/import", "post"),
                ("/api/v1/conversations", "post"),
                ("/api/v1/conversations/{ident}/change", "post"),
                ("/api/v1/conversations/{ident}/send", "post"),
                ("/api/v1/collaborations", "post"),
                ("/api/v1/collaborations/{ident}/contribute", "post"),
                ("/api/v1/collaborations/{ident}/delete", "post"),
                ("/api/v1/organizations/roles", "post"),
                ("/api/v1/organizations/teams", "post"),
                ("/api/v1/organizations/delete", "post"),
                ("/api/v1/agents/{name}/knowledge", "put"),
                ("/api/v1/agents/{name}/knowledge/remove", "post"),
                ("/api/v1/agents/{name}/knowledge/search", "post"),
                ("/api/v1/agents/{name}/knowledge/index", "post"),
                ("/api/v1/agents/{name}/knowledge/retrieve", "post"),
                ("/api/v1/agents/{name}/config", "put"),
                ("/api/v1/agents/{name}/lifecycle", "post"),
                ("/api/v1/agents/{name}/instructions", "put"),
            },
        )

    async def test_agent_lifecycle_archive_restore_duplicate_delete(self):
        name = "my-test-agent"
        endpoint = f"/api/v1/agents/{name}/lifecycle"
        headers = await self.headers()
        folder = self.root / f"runtime/agents/{name}"
        profile = self.root / f"knowledge/projects/{name}.md"
        original = {p.name: p.read_bytes() for p in folder.iterdir()}
        profile_bytes = profile.read_bytes()
        notes = self.root / f".agent-state/studio-knowledge/{name}.json"
        notes.parent.mkdir(parents=True)
        notes.write_text("[]")
        preserved = {
            self.root / ".env": b"OPENAI_API_KEY=synthetic-lifecycle-key\n",
            self.root / f".agent-state/{name}/state.sqlite3": b"fixture runtime state",
            self.root / ".agent-state/studio-runs.sqlite3": b"fixture history",
            self.root / ".agent-state/studio-evaluations/fixture.json": b"fixture review",
        }
        for path, value in preserved.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        preview = (await self.client.get(endpoint, headers=headers)).json()
        self.assertEqual(len(preview["files"]), 4)
        self.assertTrue(preview["can_duplicate"])
        self.assertEqual(
            (
                await self.client.post(
                    endpoint, json={"action": "archive", "revision": preview["revision"]}
                )
            ).status_code,
            403,
        )
        duplicate = await self.client.post(
            endpoint,
            headers=headers,
            json={"action": "duplicate", "revision": preview["revision"], "new_name": "my-copy"},
        )
        self.assertEqual(duplicate.status_code, 200, duplicate.text)
        copy_folder = self.root / "runtime/agents/my-copy"
        copy_config = json.loads((copy_folder / "config.json").read_text())
        self.assertEqual(copy_config["agent_definition"], "my-copy")
        self.assertEqual(copy_config["agent"], "my-copy")
        self.assertEqual(copy_config["database"], ".agent-state/my-copy/state.sqlite3")
        self.assertEqual(copy_config["provider"], "openai")
        self.assertFalse((self.root / ".agent-state/my-copy").exists())
        self.assertEqual(
            (copy_folder / "instructions.md").read_bytes(), original["instructions.md"]
        )
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "archive", "revision": preview["revision"]},
                )
            ).status_code,
            200,
        )
        workspace = (await self.client.get("/api/v1/workspace")).json()
        self.assertIn(name, workspace["archived_agents"])
        self.assertNotIn(name, [row["name"] for row in workspace["agents"]])
        self.assertFalse(folder.exists())
        self.assertEqual(
            (
                await self.client.get(f"/api/v1/agents/{name}/playground", headers=headers)
            ).status_code,
            404,
        )
        archived = (await self.client.get(endpoint, headers=headers)).json()
        self.assertTrue(archived["archived"])
        self.assertEqual(
            (
                await self.client.post(
                    "/api/v1/agents",
                    headers=headers,
                    json={
                        "name": name,
                        "purpose": "New",
                        "provider": "demo",
                        "model": None,
                        "toolset": "none",
                    },
                )
            ).status_code,
            409,
        )
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "restore", "revision": preview["revision"]},
                )
            ).status_code,
            409,
        )
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "restore", "revision": archived["revision"]},
                )
            ).status_code,
            200,
        )
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, original)
        restored = (await self.client.get(endpoint, headers=headers)).json()
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={
                        "action": "delete",
                        "revision": restored["revision"],
                        "confirmation": name.upper(),
                    },
                )
            ).status_code,
            422,
        )
        self.assertTrue(folder.exists())
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={
                        "action": "delete",
                        "revision": restored["revision"],
                        "confirmation": name,
                    },
                )
            ).status_code,
            200,
        )
        self.assertFalse(folder.exists())
        self.assertEqual(profile.read_bytes(), profile_bytes)
        self.assertEqual(notes.read_text(), "[]")
        self.assertTrue(all(path.read_bytes() == value for path, value in preserved.items()))
        self.assertEqual((await self.client.get(endpoint, headers=headers)).status_code, 404)

    async def test_agent_lifecycle_rejects_builtins_stale_and_custom_files(self):
        headers = await self.headers()
        endpoint = "/api/v1/agents/my-test-agent/lifecycle"
        self.assertEqual(
            (
                await self.client.get("/api/v1/agents/diagnostics/lifecycle", headers=headers)
            ).status_code,
            409,
        )
        preview = (await self.client.get(endpoint, headers=headers)).json()
        folder = self.root / "runtime/agents/my-test-agent"
        (folder / "instructions.md").write_text("Updated locally")
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "archive", "revision": preview["revision"]},
                )
            ).status_code,
            409,
        )
        (folder / "custom.py").write_text("# custom file")
        self.assertEqual((await self.client.get(endpoint, headers=headers)).status_code, 409)
        self.assertTrue((folder / "custom.py").exists())

    async def test_archive_persists_across_app_restart_and_can_be_deleted(self):
        name = "my-test-agent"
        endpoint = f"/api/v1/agents/{name}/lifecycle"
        headers = await self.headers()
        preview = (await self.client.get(endpoint, headers=headers)).json()
        self.assertEqual(
            (
                await self.client.post(
                    endpoint,
                    headers=headers,
                    json={"action": "archive", "revision": preview["revision"]},
                )
            ).status_code,
            200,
        )
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            self.assertIn(
                name, (await restarted.get("/api/v1/workspace")).json()["archived_agents"]
            )
            archived = (await restarted.get(endpoint, headers=auth)).json()
            self.assertTrue(archived["archived"])
            self.assertEqual(
                (
                    await restarted.post(
                        endpoint,
                        headers=auth,
                        json={
                            "action": "delete",
                            "revision": archived["revision"],
                            "confirmation": name,
                        },
                    )
                ).status_code,
                200,
            )
            self.assertNotIn(
                name, (await restarted.get("/api/v1/workspace")).json()["archived_agents"]
            )
            self.assertTrue((self.root / f"knowledge/projects/{name}.md").is_file())

    async def test_automated_judge_demo_and_paid_guard(self):
        headers = await self.headers()
        suite = (await self.client.get("/api/v1/evaluations/cases", headers=headers)).json()
        endpoint = "/api/v1/evaluations/judge"
        body = {
            "suite_revision": suite["revision"],
            "case_id": suite["cases"][0]["id"],
            "subject": "Fixture",
            "answer": "A supplied answer",
            "provider": "openai",
            "model": "test-model",
            "approve_paid": False,
        }
        with patch("evals.judge.evaluate", side_effect=AssertionError("No paid request")):
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=body)).status_code, 403
            )
            self.assertEqual((await self.client.post(endpoint, json=body)).status_code, 403)
        body.update(provider="demo", model=None)
        saved = await self.client.post(endpoint, headers=headers, json=body)
        self.assertEqual(saved.status_code, 201, saved.text)
        record = saved.json()
        self.assertEqual(record["status"], "not-run")
        self.assertTrue(all(item["score"] is None for item in record["judge"]["results"]))
        history = (await self.client.get("/api/v1/evaluations/reviews", headers=headers)).json()
        self.assertTrue(history["reviews"][0]["automated"])
        self.assertEqual(
            (
                await self.client.get(
                    "/api/v1/evaluations/reviews/" + record["id"], headers=headers
                )
            ).json(),
            record,
        )

    async def test_automated_judge_live_transport_mock_and_invalid_response(self):
        headers = await self.headers()
        suite = (await self.client.get("/api/v1/evaluations/cases", headers=headers)).json()
        case = suite["cases"][0]
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-judge-key\n", encoding="utf-8")
        body = {
            "suite_revision": suite["revision"],
            "case_id": case["id"],
            "subject": "Fixture",
            "answer": "Supplied answer",
            "provider": "openai",
            "model": "fixture-model",
            "approve_paid": True,
        }
        rows = [
            {
                "criterion_index": i,
                "score": 1 if i == 0 else None,
                "rationale": "Fixture assessment",
                "evidence_ids": [],
            }
            for i in range(len(case["criteria"]))
        ]
        with patch("evals.judge.OpenAIProvider") as factory:
            factory.return_value.next.return_value = Turn(text=json.dumps({"results": rows}))
            result = await self.client.post("/api/v1/evaluations/judge", headers=headers, json=body)
            self.assertEqual(result.status_code, 201, result.text)
            self.assertEqual(result.json()["judge"]["results"][0]["score"], 1)
            self.assertEqual(factory.call_args.args[4], [])
            factory.return_value.next.return_value = Turn(text="invalid")
            invalid = await self.client.post(
                "/api/v1/evaluations/judge", headers=headers, json=body
            )
            self.assertEqual(invalid.status_code, 502)
        history = (await self.client.get("/api/v1/evaluations/reviews", headers=headers)).json()
        self.assertEqual(len(history["reviews"]), 1)

    async def test_evaluation_manual_review_and_snapshot(self):
        headers = await self.headers()
        endpoint = "/api/v1/evaluations/reviews"
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        suite = (await self.client.get("/api/v1/evaluations/cases", headers=headers)).json()
        case = next(case for case in suite["cases"] if case["id"] == "negative-routing")
        self.assertFalse((self.root / ".agent-state").exists())
        body = {
            "suite_revision": suite["revision"],
            "case_id": case["id"],
            "subject": "Synthetic answer",
            "reviewer": "Tester",
            "answer": "4",
            "scores": [
                {"criterion_index": i, "status": "not-run", "evidence": None}
                for i in range(len(case["criteria"]))
            ],
        }
        self.assertEqual((await self.client.post(endpoint, json=body)).status_code, 403)
        body["scores"][0] = {"criterion_index": 0, "status": "pass", "evidence": "Answer is 4"}
        with patch("runtime.providers.post", side_effect=AssertionError("network")):
            saved = await self.client.post(endpoint, headers=headers, json=body)
        self.assertEqual(saved.status_code, 201, saved.text)
        record = saved.json()
        self.assertEqual(record["status"], "incomplete")
        self.assertEqual(record["case"], case)
        self.assertEqual(
            (await self.client.get(endpoint + "/" + record["id"], headers=headers)).json(), record
        )
        summary = (await self.client.get(endpoint, headers=headers)).json()["reviews"][0]
        self.assertEqual(summary["passed"], 1)
        self.assertEqual(summary["not_run"], 2)
        self.assertNotIn("answer", summary)
        case_file = self.root / "evals/cases.json"
        changed = json.loads(case_file.read_text())
        changed[0]["prompt"] += " Updated."
        case_file.write_text(json.dumps(changed))
        self.assertEqual(
            (await self.client.post(endpoint, headers=headers, json=body)).status_code, 409
        )
        self.assertEqual(
            (await self.client.get(endpoint + "/" + record["id"], headers=headers)).json(), record
        )

    async def test_evaluation_rejects_missing_evidence_duplicate_scores_and_credentials(self):
        headers = await self.headers()
        endpoint = "/api/v1/evaluations/reviews"
        suite = (await self.client.get("/api/v1/evaluations/cases", headers=headers)).json()
        case = suite["cases"][0]
        scores = [
            {"criterion_index": i, "status": "pass", "evidence": "Observed fixture"}
            for i in range(len(case["criteria"]))
        ]
        body = {
            "suite_revision": suite["revision"],
            "case_id": case["id"],
            "subject": "Fixture",
            "reviewer": "Tester",
            "answer": "Example",
            "scores": scores,
        }
        scores[0]["evidence"] = None
        self.assertEqual(
            (await self.client.post(endpoint, headers=headers, json=body)).status_code, 422
        )
        scores[0]["evidence"] = "Observed"
        scores[0]["criterion_index"] = 1
        self.assertEqual(
            (await self.client.post(endpoint, headers=headers, json=body)).status_code, 422
        )
        scores[0]["criterion_index"] = 0
        (self.root / ".env").write_text("OPENAI_API_KEY=synthetic-secret\n")
        rejected = await self.client.post(
            endpoint, headers=headers, json={**body, "answer": "synthetic-secret"}
        )
        self.assertEqual(rejected.status_code, 409)
        self.assertNotIn("synthetic-secret", rejected.text)
        self.assertFalse((self.root / ".agent-state").exists())
        scores[0]["status"] = "fail"
        saved = await self.client.post(endpoint, headers=headers, json=body)
        self.assertEqual(saved.json()["status"], "fail")
        self.assertEqual(
            (await self.client.get(endpoint + "/not-a-review", headers=headers)).status_code, 404
        )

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
        self.assertEqual(
            (await self.client.post(endpoint + "/index", headers=headers, json=body)).status_code,
            409,
        )
        ready = await self.client.post(
            endpoint + "/index",
            headers=headers,
            json={"revision": saved.json()["revision"], "action": "rebuild"},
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

    async def wait_playground(self, headers):
        for _ in range(100):
            result = (await self.client.get("/api/v1/playground/run", headers=headers)).json()[
                "run"
            ]
            if result and result["status"] not in ("RUNNING", "CANCELLING"):
                return result
            await asyncio.sleep(0.01)
        self.fail("Playground run did not finish")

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

    async def test_streamed_demo_collaboration_persists_one_role(self):
        headers = await self.headers()
        created = await self.client.post(
            "/api/v1/collaborations",
            headers=headers,
            json={
                "title": "Demo team",
                "objective": "Draft a report",
                "assignments": [
                    {"agent": "text-assistant", "role": "Author", "responsibility": "Draft"},
                    {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                ],
                "handoffs": [{"source": 0, "target": 1}],
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        session = created.json()
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        result = await self.client.post(
            "/api/v1/collaborations/" + session["id"] + "/contribute",
            headers=headers,
            json={
                "revision": session["revision"],
                "plan_revision": plan["revision"],
                "member": 0,
                "prompt": "Draft",
                "approve_paid": False,
                "stream": True,
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        roles = result.json()["members"]
        self.assertEqual(roles[0]["record"]["run"]["status"], "COMPLETED")
        self.assertIn("Offline scaffold demo", roles[0]["record"]["run"]["response"])
        self.assertIsNone(roles[1]["record"])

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

    async def test_visual_workflow_validates_dependencies_and_never_schedules_roles(self):
        headers = await self.headers()
        endpoint = "/api/v1/collaborations"
        body = {
            "title": "Review workflow",
            "objective": "Improve a report",
            "assignments": [
                {"agent": "text-assistant", "role": "Author", "responsibility": "Draft"},
                {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                {"agent": "text-assistant", "role": "Editor", "responsibility": "Edit"},
            ],
        }
        for edges in (
            [{"source": 0, "target": 0}],
            [{"source": 0, "target": 3}],
            [{"source": 0, "target": 1}, {"source": 0, "target": 1}],
            [{"source": 0, "target": 1}, {"source": 1, "target": 2}, {"source": 2, "target": 0}],
        ):
            rejected = await self.client.post(
                endpoint, headers=headers, json={**body, "handoffs": edges}
            )
            self.assertEqual(rejected.status_code, 422, rejected.text)
        edges = [{"source": 0, "target": 2}, {"source": 1, "target": 2}]
        with patch(
            "studio.backend.collaboration.text_turn",
            return_value=("COMPLETED", "Reviewed content", {}),
        ) as execute:
            created = await self.client.post(
                endpoint, headers=headers, json={**body, "handoffs": edges}
            )
            self.assertEqual(created.status_code, 201, created.text)
            execute.assert_not_called()
            session = created.json()
            self.assertEqual(session["handoffs"], edges)
            path = endpoint + "/" + session["id"]
            plan = (
                await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
            ).json()
            request = {
                "revision": session["revision"],
                "plan_revision": plan["revision"],
                "member": 2,
                "prompt": "Edit report",
                "approve_paid": False,
            }
            self.assertEqual(
                (
                    await self.client.post(path + "/contribute", headers=headers, json=request)
                ).status_code,
                409,
            )
            execute.assert_not_called()
            for index in (1, 0):
                response = await self.client.post(
                    path + "/contribute", headers=headers, json={**request, "member": index}
                )
                self.assertEqual(response.status_code, 200, response.text)
                session = response.json()
                request["revision"] = session["revision"]
                self.assertIsNone(session["members"][2]["record"])
                if index == 1:
                    self.assertEqual(
                        (
                            await self.client.post(
                                path + "/contribute", headers=headers, json=request
                            )
                        ).status_code,
                        409,
                    )
                    self.assertEqual(execute.call_count, 1)
            self.assertEqual(execute.call_count, 2)
            final = await self.client.post(path + "/contribute", headers=headers, json=request)
            self.assertEqual(final.status_code, 200, final.text)
            self.assertEqual(execute.call_count, 3)
            self.assertEqual(
                execute.call_args.args[1], [{"role": "user", "content": "Edit report"}]
            )
            self.assertEqual(final.json()["completed_count"], 3)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            self.assertEqual((await restarted.get(path, headers=auth)).json()["handoffs"], edges)

    async def test_collaboration_manual_contributions_and_persistence(self):
        headers = await self.headers()
        endpoint = "/api/v1/collaborations"
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        body = {
            "title": "Report review",
            "objective": "Prepare a readable report",
            "assignments": [
                {"agent": "text-assistant", "role": "Author", "responsibility": "Draft a report"},
                {"agent": "diagnostics", "role": "Reviewer", "responsibility": "Review clarity"},
            ],
        }
        with patch("studio.backend.collaboration.text_turn", side_effect=AssertionError("not run")):
            created = await self.client.post(endpoint, headers=headers, json=body)
            self.assertEqual(created.status_code, 201, created.text)
            session = created.json()
            self.assertEqual(session["attempted_count"], 0)
            duplicate = {**body, "assignments": [body["assignments"][0]] * 2}
            self.assertEqual(
                (await self.client.post(endpoint, headers=headers, json=duplicate)).status_code,
                422,
            )
        ident = session["id"]
        path = endpoint + "/" + ident
        reviewer_plan = (
            await self.client.get("/api/v1/agents/diagnostics/playground", headers=headers)
        ).json()
        request = {
            "revision": session["revision"],
            "plan_revision": reviewer_plan["revision"],
            "member": 1,
            "prompt": "Review the report structure independently",
            "approve_paid": False,
        }
        with patch(
            "studio.backend.collaboration.text_turn",
            return_value=("COMPLETED", "Reviewed outline", {"input_tokens": 5, "output_tokens": 7}),
        ) as execute:
            first = await self.client.post(path + "/contribute", headers=headers, json=request)
            self.assertEqual(first.status_code, 200, first.text)
            session = first.json()
            self.assertEqual(execute.call_count, 1)
            self.assertEqual(
                execute.call_args.args[1], [{"role": "user", "content": request["prompt"]}]
            )
            self.assertIsNone(session["members"][0]["record"])
            self.assertEqual(session["members"][1]["record"]["run"]["input_tokens"], 5)
            self.assertEqual(session["attempted_count"], 1)
            self.assertEqual(
                (
                    await self.client.post(path + "/contribute", headers=headers, json=request)
                ).status_code,
                409,
            )
            request["revision"] = session["revision"]
            self.assertEqual(
                (
                    await self.client.post(path + "/contribute", headers=headers, json=request)
                ).status_code,
                409,
            )
            self.assertEqual(execute.call_count, 1)
        author_plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        request.update(
            member=0,
            plan_revision=author_plan["revision"],
            prompt="Draft the report. Reviewed excerpt: Reviewed outline",
        )
        with patch(
            "studio.backend.collaboration.text_turn", return_value=("COMPLETED", "Draft", {})
        ) as execute:
            second = await self.client.post(path + "/contribute", headers=headers, json=request)
            self.assertEqual(second.status_code, 200, second.text)
            session = second.json()
            self.assertEqual(
                execute.call_args.args[1], [{"role": "user", "content": request["prompt"]}]
            )
        self.assertEqual(session["completed_count"], 2)
        self.assertEqual(
            [e["stage"] for e in session["members"][0]["record"]["run"]["events"]],
            ["accepted", "model_started", "model_finished", "finished"],
        )
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            self.assertEqual((await restarted.get(path, headers=auth)).json(), session)
            listing = (await restarted.get(endpoint, headers=auth)).json()
            self.assertEqual(listing["sessions"][0]["completed_count"], 2)
        self.assertEqual(
            (await self.client.get("/api/v1/playground/history", headers=headers)).json()["runs"],
            [],
        )
        self.assertEqual(
            (
                await self.client.post(
                    path + "/delete",
                    headers=headers,
                    json={"revision": session["revision"], "confirmation": "wrong"},
                )
            ).status_code,
            409,
        )
        deleted = await self.client.post(
            path + "/delete",
            headers=headers,
            json={"revision": session["revision"], "confirmation": session["title"]},
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["sessions"], [])

    async def test_collaboration_paid_guard_and_no_tool_dispatch(self):
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        headers = await self.headers()
        created = await self.client.post(
            "/api/v1/collaborations",
            headers=headers,
            json={
                "title": "Writing",
                "objective": "Improve an article",
                "assignments": [
                    {"agent": "my-test-agent", "role": "Author", "responsibility": "Draft"},
                    {"agent": "text-assistant", "role": "Reviewer", "responsibility": "Review"},
                ],
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        session = created.json()
        path = "/api/v1/collaborations/" + session["id"] + "/contribute"
        plan = (
            await self.client.get("/api/v1/agents/my-test-agent/playground", headers=headers)
        ).json()
        body = {
            "revision": session["revision"],
            "plan_revision": plan["revision"],
            "member": 0,
            "prompt": "Draft a short article",
            "approve_paid": False,
        }
        requests = []

        def transport(url, headers, payload, timeout):
            requests.append(json.loads(json.dumps(payload)))
            return {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Draft article"}],
                    }
                ],
                "usage": {"input_tokens": 20, "output_tokens": 10},
            }

        def factory(*args, **kwargs):
            return OpenAIProvider(*args, transport=transport, **kwargs)

        with patch("studio.backend.playground.OpenAIProvider", side_effect=factory):
            self.assertEqual(
                (await self.client.post(path, headers=headers, json=body)).status_code, 403
            )
            self.assertEqual(requests, [])
            body["approve_paid"] = True
            result = await self.client.post(path, headers=headers, json=body)
            self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["tools"], [])
        self.assertEqual(requests[0]["input"], [{"role": "user", "content": body["prompt"]}])
        self.assertEqual(result.json()["members"][0]["record"]["run"]["output_tokens"], 10)
        self.assertIsNone(result.json()["members"][1]["record"])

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

    async def test_history_survives_fresh_app_and_delete_removes_latest(self):
        headers = await self.headers()
        endpoint = "/api/v1/playground/history"
        self.assertEqual((await self.client.get(endpoint)).status_code, 403)
        self.assertEqual((await self.client.get(endpoint, headers=headers)).json()["runs"], [])
        self.assertFalse((self.root / ".agent-state").exists())
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        request = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Persistent fixture",
            "approve_paid": False,
        }
        self.assertEqual(
            (
                await self.client.post("/api/v1/playground/run", headers=headers, json=request)
            ).status_code,
            202,
        )
        result = await self.wait_playground(headers)
        ident = result["run_id"]
        self.assertTrue(result["history_saved"])
        async with AsyncClient(
            transport=ASGITransport(app=create_app(self.root, serve_frontend=False)),
            base_url="http://127.0.0.1",
        ) as restarted:
            token = (await restarted.get("/api/v1/session")).json()["token"]
            auth = {"Origin": "http://127.0.0.1", "X-Studio-Token": token}
            latest = (await restarted.get("/api/v1/playground/run", headers=auth)).json()["run"]
            self.assertEqual(latest, result)
            history = (await restarted.get(endpoint, headers=auth)).json()
            self.assertEqual(history["runs"][0]["run_id"], ident)
            self.assertNotIn("prompt", history["runs"][0])
            record = (await restarted.get(endpoint + "/" + ident, headers=auth)).json()
            self.assertEqual(record["prompt"], request["prompt"])
            self.assertEqual(record["run"]["events"], result["events"])
            self.assertEqual(
                (await restarted.post(endpoint + "/delete", json={"run_id": ident})).status_code,
                403,
            )
            deleted = await restarted.post(
                endpoint + "/delete", headers=auth, json={"run_id": ident}
            )
            self.assertEqual(deleted.json()["runs"], [])
            self.assertEqual(
                (await restarted.get(endpoint + "/" + ident, headers=auth)).status_code, 404
            )
            self.assertIsNone(
                (await restarted.get("/api/v1/playground/run", headers=auth)).json()["run"]
            )

    async def test_archive_api_roundtrip_and_request_guards(self):
        headers = await self.headers()
        endpoint = "/api/v1/playground/history"
        settings = {"retention_days": 30, "capacity": 4, "auto_archive": True}
        self.assertEqual(
            (await self.client.put(endpoint + "/settings", json=settings)).status_code, 403
        )
        updated = await self.client.put(endpoint + "/settings", headers=headers, json=settings)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["retention_days"], 30)
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        request = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Archive fixture",
            "approve_paid": False,
        }
        self.assertEqual(
            (
                await self.client.post("/api/v1/playground/run", headers=headers, json=request)
            ).status_code,
            202,
        )
        result = await self.wait_playground(headers)
        selection = {"run_ids": [result["run_id"]]}
        self.assertEqual(
            (await self.client.post(endpoint + "/archive", json=selection)).status_code, 403
        )
        moved = await self.client.post(endpoint + "/archive", headers=headers, json=selection)
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(moved.json()["runs"], [])
        self.assertEqual(moved.json()["archived_runs"][0]["run_id"], result["run_id"])
        exported = await self.client.post(endpoint + "/export", headers=headers, json=selection)
        self.assertEqual(exported.status_code, 200)
        bundle = exported.json()
        self.assertEqual(bundle["records"][0]["run"], result)
        imported = await self.client.post(endpoint + "/import", headers=headers, json=bundle)
        self.assertEqual(len(imported.json()["archived_runs"]), 1)
        bundle["records"][0]["prompt"] = "Conflict"
        self.assertEqual(
            (
                await self.client.post(endpoint + "/import", headers=headers, json=bundle)
            ).status_code,
            409,
        )
        bundle["records"][0]["run"]["status"] = "RUNNING"
        self.assertEqual(
            (
                await self.client.post(endpoint + "/import", headers=headers, json=bundle)
            ).status_code,
            422,
        )
        self.assertIsNone(
            (await self.client.get("/api/v1/playground/run", headers=headers)).json()["run"]
        )
        detail = await self.client.get(endpoint + "/" + result["run_id"], headers=headers)
        self.assertEqual(detail.json()["prompt"], request["prompt"])

    async def test_history_write_failure_is_visible_without_retrying_run(self):
        headers = await self.headers()
        plan = (
            await self.client.get("/api/v1/agents/text-assistant/playground", headers=headers)
        ).json()
        body = {
            "agent": "text-assistant",
            "revision": plan["revision"],
            "prompt": "Fixture",
            "approve_paid": False,
        }
        with patch(
            "studio.backend.history.History.save", side_effect=OSError("disk unavailable")
        ) as save:
            self.assertEqual(
                (
                    await self.client.post("/api/v1/playground/run", headers=headers, json=body)
                ).status_code,
                202,
            )
            result = await self.wait_playground(headers)
            self.assertEqual(result["status"], "COMPLETED")
            self.assertFalse(result["history_saved"])
            save.assert_called_once()
        self.assertEqual(
            (await self.client.get("/api/v1/playground/history", headers=headers)).json()["runs"],
            [],
        )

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
            self.assertEqual(
                (
                    await self.client.put(url, headers=headers, json={**body, "credential": None})
                ).status_code,
                409,
            )
        removed = await self.client.put(url, headers=headers, json={**body, "credential": None})
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(path.read_text(), "# Keep this\nAGENT_MODEL=test-model\nOTHER=value\n")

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

    async def test_create_requires_token_origin_and_valid_body(self):
        body = {
            "name": "fresh-test-agent",
            "purpose": "Synthetic reporting",
            "provider": "demo",
            "model": None,
            "toolset": "none",
        }
        path = "/api/v1/agents"
        self.assertEqual((await self.client.post(path, json=body)).status_code, 403)
        headers = await self.headers()
        self.assertEqual(
            (
                await self.client.post(
                    path, json=body, headers={**headers, "Origin": "http://127.0.0.1:9999"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.post(
                    path, json=body, headers={**headers, "Sec-Fetch-Site": "same-site"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.post(
                    path, json=body, headers={"X-Studio-Token": headers["X-Studio-Token"]}
                )
            ).status_code,
            403,
        )
        bad = await self.client.post(
            path, json={**body, "api_key": "private-value"}, headers=headers
        )
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn("private-value", bad.text)
        self.assertFalse((self.root / "runtime/agents/fresh-test-agent").exists())
        created = await self.client.post(path, json=body, headers=headers)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["name"], "fresh-test-agent")
        folder = self.root / "runtime/agents/fresh-test-agent"
        self.assertEqual(
            {p.name for p in folder.iterdir()},
            {"definition.json", "config.json", "instructions.md", "README.md"},
        )
        self.assertTrue((self.root / "knowledge/projects/fresh-test-agent.md").is_file())
        before = (folder / "instructions.md").read_bytes()
        self.assertEqual(
            (await self.client.post(path, json=body, headers=headers)).status_code, 409
        )
        self.assertEqual((folder / "instructions.md").read_bytes(), before)

    async def test_config_update_preserves_paths_and_rejects_stale_revision(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/config.json"
        original = json.loads(path.read_text())
        updated = {
            **editor["settings"],
            "store": "sqlite",
            "enable_memory": True,
            "max_calls": 2,
            "log_backend": "jsonl",
        }
        route = "/api/v1/agents/my-test-agent/config"
        response = await self.client.put(
            route,
            json={"revision": editor["config_revision"], "settings": updated},
            headers=await self.headers(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        actual = json.loads(path.read_text())
        self.assertEqual(actual["store"], "sqlite")
        self.assertEqual(actual["database"], original["database"])
        self.assertEqual(actual["agent_definition"], original["agent_definition"])
        self.assertFalse((self.root / ".agent-state").exists())
        self.assertEqual(
            (
                await self.client.put(
                    route,
                    json={"revision": editor["config_revision"], "settings": updated},
                    headers=await self.headers(),
                )
            ).status_code,
            409,
        )
        self.assertEqual(json.loads(path.read_text()), actual)

    async def test_invalid_settings_never_write(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/config.json"
        before = path.read_bytes()
        route = "/api/v1/agents/my-test-agent/config"
        for patch_settings in (
            {"max_rounds": -1},
            {"store": "none", "enable_memory": True},
            {"store": "sqlite", "ttl_seconds": 1},
            {"database": "/tmp/other"},
        ):
            response = await self.client.put(
                route,
                json={
                    "revision": editor["config_revision"],
                    "settings": {**editor["settings"], **patch_settings},
                },
                headers=await self.headers(),
            )
            self.assertEqual(response.status_code, 422, response.text)
            self.assertEqual(path.read_bytes(), before)

    async def test_instructions_edit_uses_revision_and_local_path(self):
        editor = await self.editor()
        route = "/api/v1/agents/my-test-agent/instructions"
        response = await self.client.put(
            route,
            json={
                "revision": editor["instructions_revision"],
                "instructions": "# Revised prompt\nUse synthetic evidence.",
            },
            headers=await self.headers(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        path = self.root / "runtime/agents/my-test-agent/instructions.md"
        self.assertIn("Revised prompt", path.read_text())
        self.assertEqual(
            (
                await self.client.put(
                    route,
                    json={"revision": editor["instructions_revision"], "instructions": "stale"},
                    headers=await self.headers(),
                )
            ).status_code,
            409,
        )
        self.assertNotIn("stale", path.read_text())

    async def test_sensitive_editor_scope_and_overridden_instructions(self):
        route = "/api/v1/agents/my-test-agent/editor"
        self.assertEqual((await self.client.get(route)).status_code, 403)
        self.assertEqual(
            (
                await self.client.get("/api/v1/session", headers={"Sec-Fetch-Site": "same-site"})
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.get(
                    "/api/v1/agents/diagnostics/editor", headers=await self.headers()
                )
            ).status_code,
            409,
        )
        (self.root / ".env").write_text(
            "AGENT_INSTRUCTIONS_FILE=runtime/agent.md\nAGENT_MODEL=overridden\n", encoding="utf-8"
        )
        editor = await self.editor()
        self.assertIsNone(editor["instructions"])
        self.assertEqual(editor["settings"]["model"], "test-model")
        self.assertIn("model", editor["environment_overrides"])
        self.assertIsNone(editor["instructions_revision"])

    async def test_known_credentials_not_returned_in_editor(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=private-key-placeholder\n", encoding="utf-8"
        )
        path = self.root / "runtime/agents/my-test-agent/instructions.md"
        path.write_text("private-key-placeholder", encoding="utf-8")
        result = await self.client.get(
            "/api/v1/agents/my-test-agent/editor", headers=await self.headers()
        )
        self.assertEqual(result.status_code, 409)
        self.assertNotIn("private-key-placeholder", result.text)

    async def test_readiness_reports_real_completion_timestamp_and_duration(self):
        one = (await self.client.get("/api/v1/agents/diagnostics/readiness")).json()
        two = (await self.client.get("/api/v1/agents/diagnostics/readiness")).json()
        self.assertNotEqual(one["checked_at"], two["checked_at"])
        self.assertGreaterEqual(one["duration_ms"], 0)

    async def test_external_edit_is_not_overwritten(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/config.json"
        config = json.loads(path.read_text())
        config["max_rounds"] = 1
        path.write_text(json.dumps(config), encoding="utf-8")
        before = path.read_bytes()
        result = await self.client.put(
            "/api/v1/agents/my-test-agent/config",
            json={
                "revision": editor["config_revision"],
                "settings": {**editor["settings"], "max_rounds": 2},
            },
            headers=await self.headers(),
        )
        self.assertEqual(result.status_code, 409)
        self.assertEqual(path.read_bytes(), before)

    async def test_symlinked_agent_file_is_not_exposed_or_edited(self):
        editor = await self.editor()
        path = self.root / "runtime/agents/my-test-agent/instructions.md"
        target = self.root / "other.md"
        target.write_text("external content", encoding="utf-8")
        path.unlink()
        try:
            path.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("File symlinks unavailable")
        response = await self.client.get(
            "/api/v1/agents/my-test-agent/editor", headers=await self.headers()
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertNotIn("external content", response.text)
        response = await self.client.put(
            "/api/v1/agents/my-test-agent/instructions",
            json={"revision": editor["instructions_revision"], "instructions": "replacement"},
            headers=await self.headers(),
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertEqual(target.read_text(encoding="utf-8"), "external content")
