"""Offline evaluations HTTP tests."""

import asyncio
import json
import threading
from unittest.mock import patch

from evals import judge
from runtime.providers import Turn
from studio.tests.api_test_case import StudioApiTestCase


class EvaluationsApiTests(StudioApiTestCase):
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

    async def test_judge_releases_workspace_during_assessment(self):
        headers = await self.headers()
        suite = (await self.client.get("/api/v1/evaluations/cases", headers=headers)).json()
        endpoint = "/api/v1/evaluations/judge"
        body = {
            "suite_revision": suite["revision"],
            "case_id": suite["cases"][0]["id"],
            "subject": "Fixture",
            "answer": "A supplied answer",
            "provider": "demo",
            "model": None,
            "approve_paid": False,
        }
        started, release = threading.Event(), threading.Event()
        evaluate = judge.evaluate

        def slow(*args, **kwargs):
            started.set()
            release.wait(10)
            return evaluate(*args, **kwargs)

        with patch("evals.judge.evaluate", side_effect=slow):
            task = asyncio.create_task(self.client.post(endpoint, headers=headers, json=body))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                async with asyncio.timeout(3):
                    workspace = await self.client.get("/api/v1/workspace", headers=headers)
                    self.assertEqual(workspace.status_code, 200)
                    second = await self.client.post(endpoint, headers=headers, json=body)
                self.assertEqual(second.status_code, 409)
            finally:
                release.set()
            result = await task
        self.assertEqual(result.status_code, 201, result.text)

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
            factory.return_value.next.return_value = Turn(
                text=json.dumps({"results": rows}), usage={"input_tokens": 15, "output_tokens": 5}
            )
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
        activity = (await self.client.get("/api/v1/analytics", headers=headers)).json()["runs"]
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity[0]["source"], "evaluation")
        self.assertEqual(activity[0]["input_tokens"], 15)
        self.assertEqual(activity[0]["output_tokens"], 5)

    async def test_judge_refuses_a_price_the_user_did_not_approve(self):
        headers = await self.headers()
        suite = (await self.client.get("/api/v1/evaluations/cases", headers=headers)).json()
        case = suite["cases"][0]
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-judge-key\n", encoding="utf-8")
        pricing = (await self.client.get("/api/v1/analytics", headers=headers)).json()["pricing"]
        choice = {"case_id": case["id"], "provider": "openai", "model": "fixture-model"}

        async def set_price(revision, rate):
            saved = await self.client.put(
                "/api/v1/analytics/pricing",
                headers=headers,
                json={
                    "revision": revision,
                    "prices": [
                        {
                            "provider": "openai",
                            "model": "fixture-model",
                            "input_per_million": rate,
                            "output_per_million": rate,
                        }
                    ],
                },
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            return saved.json()["revision"]

        revision = await set_price(pricing["revision"], 1.0)
        plan = await self.client.post(
            "/api/v1/evaluations/judge/plan", headers=headers, json=choice
        )
        await set_price(revision, 100.0)
        body = {
            **choice,
            "suite_revision": suite["revision"],
            "subject": "Fixture",
            "answer": "Supplied answer",
            "approve_paid": True,
            "approved_cost": plan.json()["cost"],
        }
        with patch("evals.judge.OpenAIProvider") as factory:
            changed = await self.client.post(
                "/api/v1/evaluations/judge", headers=headers, json=body
            )
            missing = await self.client.post(
                "/api/v1/evaluations/judge", headers=headers, json={**body, "approved_cost": None}
            )
        for response in (changed, missing):
            self.assertEqual(response.status_code, 409, response.text)
            self.assertIn("price changed", response.json()["detail"])
        factory.assert_not_called()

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
