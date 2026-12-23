"""Offline checks for worst-case prices and the enforced monthly limit."""

import json
from unittest.mock import patch

from evals import judge
from runtime.errors import ErrorCode, ProviderError
from runtime.providers import OpenAIProvider
from studio.backend.models import CostBasis
from studio.backend.spending import Spending, dollars, max_cost
from studio.tests.api_test_case import StudioApiTestCase

AGENT = "my-test-agent"
PLAN = f"/api/v1/agents/{AGENT}/playground"
PRICING = "/api/v1/analytics/pricing"
SPENDING = "/api/v1/spending"
REPLY = {
    "status": "completed",
    "output": [{"type": "message", "content": [{"type": "output_text", "text": "Blue."}]}],
    "usage": {"input_tokens": 1000, "output_tokens": 100},
}


class SpendingApiTests(StudioApiTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        (self.root / ".env").write_text("OPENAI_API_KEY=fixture-key\n", encoding="utf-8")
        self.auth = await self.headers()
        self.sent = []
        self.reply = REPLY

        def transport(url, headers, payload, timeout):
            self.sent.append(json.loads(json.dumps(payload)))
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply

        patcher = patch(
            "studio.backend.playground.OpenAIProvider",
            side_effect=lambda *args, **kwargs: OpenAIProvider(
                *args, transport=transport, **kwargs
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    async def get(self, path):
        response = await self.client.get(path, headers=self.auth)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def set_price(self, input_rate=10, output_rate=50, model="test-model"):
        pricing = (await self.get("/api/v1/analytics"))["pricing"]
        price = {
            "provider": "openai",
            "model": model,
            "input_per_million": input_rate,
            "output_per_million": output_rate,
        }
        saved = await self.client.put(
            PRICING, headers=self.auth, json={**pricing, "prices": [price]}
        )
        self.assertEqual(saved.status_code, 200, saved.text)

    async def set_limit(self, value):
        revision = (await self.get(SPENDING))["revision"]
        saved = await self.client.put(
            SPENDING + "/limit",
            headers=self.auth,
            json={"revision": revision, "monthly_limit": value},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        return saved.json()

    async def start(self, plan, prompt="Which color?"):
        return await self.client.post(
            "/api/v1/playground/run",
            headers=self.auth,
            json={
                "agent": AGENT,
                "revision": plan["revision"],
                "prompt": prompt,
                "approve_paid": True,
            },
        )

    async def test_plan_price_is_bound_to_approval_and_covers_the_request(self):
        unpriced = await self.get(PLAN)
        self.assertIsNone(unpriced["cost"])
        await self.set_price()
        plan = await self.get(PLAN)
        self.assertEqual(plan["cost"]["input_per_million"], 10)
        self.assertNotEqual(plan["revision"], unpriced["revision"])
        self.assertEqual((await self.start(unpriced)).status_code, 409)
        self.assertEqual(self.sent, [])
        prompt = "Couleur préférée? 🎨"
        self.assertEqual((await self.start(plan, prompt)).status_code, 202)
        await self.wait_playground(self.auth)
        text = self.sent[0]["instructions"] + self.sent[0]["input"][0]["content"]
        self.assertGreater(
            plan["cost"]["request_tokens"] + len(prompt.encode()), len(text.encode())
        )
        self.assertEqual(self.sent[0]["max_output_tokens"], plan["max_output_tokens"])
        spending = await self.get(SPENDING)
        self.assertAlmostEqual(spending["spent"], 0.015)
        self.assertEqual((spending["reserved"], spending["requests"]), (0, 1))

    async def test_limit_is_revision_bound_and_refuses_before_any_request(self):
        self.assertEqual((await self.client.get(SPENDING)).status_code, 403)
        await self.set_price()
        first = await self.get(SPENDING)
        self.assertIsNone(first["monthly_limit"])
        body = {"revision": first["revision"], "monthly_limit": 0.01}
        path = SPENDING + "/limit"
        self.assertEqual((await self.client.put(path, json=body)).status_code, 403)
        for bad in (-1, 1e12, "5"):
            refused = await self.client.put(
                path, headers=self.auth, json={**body, "monthly_limit": bad}
            )
            self.assertEqual(refused.status_code, 422)
        await self.set_limit(0.01)
        stale = await self.client.put(path, headers=self.auth, json=body)
        self.assertEqual(stale.status_code, 409)
        plan = await self.get(PLAN)
        refused = await self.start(plan)
        self.assertEqual(refused.status_code, 409)
        self.assertIn("more than is left of this month", refused.text)
        self.assertEqual(self.sent, [])
        self.assertEqual((await self.get("/api/v1/playground/run"))["run"], None)
        await self.set_limit(None)
        self.assertEqual((await self.start(plan)).status_code, 202)
        await self.wait_playground(self.auth)

    async def test_limit_refuses_models_without_a_price(self):
        plan = await self.get(PLAN)
        self.assertEqual((await self.start(plan)).status_code, 202)
        await self.wait_playground(self.auth)
        self.assertEqual((await self.get(SPENDING))["unpriced_requests"], 1)
        await self.set_limit(100)
        refused = await self.start(plan)
        self.assertEqual(refused.status_code, 409)
        self.assertIn("no saved price", refused.text)
        self.assertEqual(len(self.sent), 1)

    async def test_unclear_outcomes_hold_the_maximum_and_refusals_release_it(self):
        await self.set_price()
        plan = await self.get(PLAN)
        self.reply = ProviderError(code=ErrorCode.RATE_LIMITED)
        self.assertEqual((await self.start(plan)).status_code, 202)
        await self.wait_playground(self.auth)
        after = await self.get(SPENDING)
        self.assertEqual((after["spent"], after["reserved"], after["requests"]), (0, 0, 0))
        self.reply = ProviderError(code=ErrorCode.TIMEOUT)
        prompt = "Which color?"
        self.assertEqual((await self.start(plan, prompt)).status_code, 202)
        run = await self.wait_playground(self.auth)
        after = await self.get(SPENDING)
        expected = max_cost(CostBasis(**plan["cost"]), [prompt], plan["max_output_tokens"])
        self.assertEqual(after["spent"], 0)
        self.assertAlmostEqual(after["reserved"], expected)
        deleted = await self.client.request(
            "DELETE", "/api/v1/playground/history/" + run["run_id"], headers=self.auth
        )
        self.assertLess(deleted.status_code, 500)
        self.assertAlmostEqual((await self.get(SPENDING))["reserved"], expected)

    async def test_conversation_and_collaboration_share_the_limit(self):
        await self.set_price()
        plan = await self.get(PLAN)
        thread = (
            await self.client.post(
                "/api/v1/conversations",
                headers=self.auth,
                json={"agent": AGENT, "title": "Colors"},
            )
        ).json()
        session = (
            await self.client.post(
                "/api/v1/collaborations",
                headers=self.auth,
                json={
                    "title": "Colors",
                    "objective": "Pick a color",
                    "assignments": [
                        {"agent": AGENT, "role": "Author", "responsibility": "Draft"},
                        {"agent": "text-assistant", "role": "Critic", "responsibility": "Review"},
                    ],
                },
            )
        ).json()
        send = {
            "revision": thread["revision"],
            "plan_revision": plan["revision"],
            "prompt": "Which color?",
            "approve_paid": True,
        }
        contribute = {**send, "revision": session["revision"], "member": 0}
        send_path = f"/api/v1/conversations/{thread['id']}/send"
        contribute_path = f"/api/v1/collaborations/{session['id']}/contribute"
        await self.set_limit(0)
        for path, body in ((send_path, send), (contribute_path, contribute)):
            refused = await self.client.post(path, headers=self.auth, json=body)
            self.assertEqual(refused.status_code, 409, refused.text)
        self.assertEqual(self.sent, [])
        # A refused attempt is not stored, so the same revisions still work.
        await self.set_limit(5)
        for path, body in ((send_path, send), (contribute_path, contribute)):
            accepted = await self.client.post(path, headers=self.auth, json=body)
            self.assertEqual(accepted.status_code, 200, accepted.text)
        spending = await self.get(SPENDING)
        self.assertAlmostEqual(spending["spent"], 0.03)
        self.assertEqual((spending["reserved"], spending["requests"]), (0, 2))

    async def test_judge_price_covers_its_request_and_obeys_the_limit(self):
        await self.set_price(model="judge-model")
        suite = await self.get("/api/v1/evaluations/cases")
        case = suite["cases"][0]
        choice = {"case_id": case["id"], "provider": "openai", "model": "judge-model"}
        path = "/api/v1/evaluations/judge"
        self.assertEqual((await self.client.post(path + "/plan", json=choice)).status_code, 403)
        plan = (await self.client.post(path + "/plan", headers=self.auth, json=choice)).json()
        answer = 'Say "bleu" é 🎨\n'
        body = {
            **choice,
            "suite_revision": suite["revision"],
            "subject": "Fixture",
            "answer": answer,
            "approve_paid": True,
            "approved_cost": plan["cost"],
        }
        sent = []

        def provider(c, job, env):
            sent.append(len((judge.SYSTEM.format(rubric=c["rubric"]) + json.dumps(job)).encode()))
            raise ProviderError(code=ErrorCode.TIMEOUT)

        evaluate = judge.evaluate
        with patch(
            "evals.judge.evaluate",
            side_effect=lambda *args, **kwargs: evaluate(*args, **kwargs, factory=provider),
        ):
            await self.set_limit(0)
            refused = await self.client.post(path, headers=self.auth, json=body)
            self.assertEqual((refused.status_code, sent), (409, []))
            await self.set_limit(5)
            failed = await self.client.post(path, headers=self.auth, json=body)
            self.assertEqual(failed.status_code, 502, failed.text)
        escaped = json.dumps(answer.strip())[1:-1]
        self.assertGreater(plan["cost"]["request_tokens"] + len(escaped), sent[0])
        # The failed assessment is not saved as a review, but its possible cost still counts.
        self.assertAlmostEqual(
            (await self.get(SPENDING))["reserved"],
            max_cost(CostBasis(**plan["cost"]), [escaped], plan["max_output_tokens"]),
        )

    async def test_months_are_separate_and_restarts_keep_totals(self):
        cost = CostBasis(
            input_per_million=2, output_per_million=10, request_tokens=1000, message_tokens=16
        )
        # The same example is checked in the frontend's cost.test.ts.
        self.assertAlmostEqual(max_cost(cost, ["é", "ab"], 2048) or 0, 0.022552)
        self.assertEqual(dollars(0.022552), "$0.0226")
        self.assertEqual(dollars(0.0226), "$0.0226")
        spending = Spending(self.root)
        with patch.object(Spending, "month", return_value="2026-01"):
            charge = spending.reserve("openai", cost, ["ab"], 2048)
            self.assertIsNone(spending.reserve("ollama", None, ["ab"], 2048))
        with patch.object(Spending, "month", return_value="2026-02"):
            self.assertEqual(Spending(self.root).summary().requests, 0)
            spending.settle(charge, "COMPLETED", {"input_tokens": 1000, "output_tokens": 0})
            self.assertEqual(spending.summary().spent, 0)
        with patch.object(Spending, "month", return_value="2026-01"):
            self.assertAlmostEqual(Spending(self.root).summary().spent, 0.002)
