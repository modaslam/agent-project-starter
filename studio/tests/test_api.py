"""Offline app-wide HTTP tests."""

from studio.tests.api_test_case import StudioApiTestCase


class StudioApiTests(StudioApiTestCase):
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
                "/api/v1/bundles/export",
                "/api/v1/bundles/preview",
                "/api/v1/bundles/import",
                "/api/v1/bundles/pending",
                "/api/v1/bundles/resume",
                "/api/v1/bundles/discard",
                "/api/v1/knowledge/pdf-preview",
                "/api/v1/web/preview",
                "/api/v1/skills",
                "/api/v1/skills/{name}",
                "/api/v1/skills/import-preview",
                "/api/v1/workspace",
                "/api/v1/agents/{name}/readiness",
                "/api/v1/session",
                "/api/v1/evaluations/cases",
                "/api/v1/evaluations/reviews",
                "/api/v1/evaluations/judge",
                "/api/v1/evaluations/judge/plan",
                "/api/v1/spending",
                "/api/v1/spending/limit",
                "/api/v1/evaluations/reviews/{review_id}",
                "/api/v1/providers",
                "/api/v1/providers/{provider}",
                "/api/v1/providers/{provider}/models",
                "/api/v1/agents/{name}/playground",
                "/api/v1/agents/{name}/knowledge",
                "/api/v1/agents/{name}/knowledge/remove",
                "/api/v1/agents/{name}/knowledge/search",
                "/api/v1/agents/{name}/knowledge/index",
                "/api/v1/agents/{name}/knowledge/index/preview",
                "/api/v1/agents/{name}/knowledge/retrieve",
                "/api/v1/agents/{name}/knowledge/retrieval-settings",
                "/api/v1/playground/run",
                "/api/v1/playground/local-models",
                "/api/v1/playground/local-models/readiness",
                "/api/v1/playground/local-models/run",
                "/api/v1/analytics",
                "/api/v1/analytics/pricing",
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
                "/api/v1/agents/{name}/tools",
                "/api/v1/agents/{name}/versions",
                "/api/v1/agents/{name}/versions/{version_id}",
                "/api/v1/agents/{name}/versions/restore",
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
                ("/api/v1/web/preview", "post"),
                ("/api/v1/skills", "post"),
                ("/api/v1/skills/import-preview", "post"),
                ("/api/v1/bundles/export", "post"),
                ("/api/v1/bundles/preview", "post"),
                ("/api/v1/bundles/import", "post"),
                ("/api/v1/bundles/resume", "post"),
                ("/api/v1/bundles/discard", "post"),
                ("/api/v1/evaluations/reviews", "post"),
                ("/api/v1/evaluations/judge", "post"),
                ("/api/v1/evaluations/judge/plan", "post"),
                ("/api/v1/spending/limit", "put"),
                ("/api/v1/providers/{provider}", "put"),
                ("/api/v1/providers/{provider}/models", "post"),
                ("/api/v1/playground/run", "post"),
                ("/api/v1/playground/local-models/run", "post"),
                ("/api/v1/analytics/pricing", "put"),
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
                ("/api/v1/knowledge/pdf-preview", "post"),
                ("/api/v1/agents/{name}/knowledge/index", "post"),
                ("/api/v1/agents/{name}/knowledge/retrieval-settings", "put"),
                ("/api/v1/agents/{name}/knowledge/retrieve", "post"),
                ("/api/v1/agents/{name}/config", "put"),
                ("/api/v1/agents/{name}/tools", "put"),
                ("/api/v1/agents/{name}/versions/restore", "post"),
                ("/api/v1/agents/{name}/lifecycle", "post"),
                ("/api/v1/agents/{name}/instructions", "put"),
            },
        )
