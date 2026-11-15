"""Offline orchestration and provider wire-contract tests; no credentials/network."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.agent import TOOLS, dispatch, instructions, run
from runtime.providers import (
    Call,
    ClaudeProvider,
    DemoProvider,
    OpenAIProvider,
    ProviderError,
    Turn,
)


class RuntimeTests(unittest.TestCase):
    def test_offline_demo(self):
        result = run(DemoProvider("payment-api"))
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["tool_calls"], 1)
        self.assertIn("DEGRADED", result["text"])

    def test_unknown_service(self):
        self.assertEqual(
            dispatch("get_service_status", {"service_name": "unknown"})["error"],
            "SERVICE_NOT_FOUND",
        )

    def test_unknown_tool(self):
        self.assertEqual(dispatch("shell", {"command": "echo nope"})["error"], "TOOL_NOT_ALLOWED")

    def test_invalid_arguments(self):
        for args in (None, [], {"service_name": 3}, {"service_name": "payment-api", "extra": True}):
            self.assertEqual(dispatch("get_service_status", args)["error"], "INVALID_ARGUMENTS")

    def test_round_limit_executes_nothing(self):
        result = run(
            DemoProvider("payment-api"),
            max_rounds=0,
            execute=lambda *args: self.fail("Executed beyond limit"),
        )
        self.assertEqual(result["status"], "BUDGET_EXHAUSTED")

    def test_call_limit_preflights_entire_batch(self):
        class Batch:
            def next(self, results, timeout):
                return Turn(calls=[Call("1", "a", {}), Call("2", "b", {})])

        result = run(
            Batch(), max_calls=1, execute=lambda *args: self.fail("Partially executed batch")
        )
        self.assertEqual(result["status"], "BUDGET_EXHAUSTED")

    def test_duplicate_ids_rejected(self):
        class Batch:
            def next(self, results, timeout):
                return Turn(calls=[Call("same", "a", {}), Call("same", "b", {})])

        self.assertEqual(run(Batch())["status"], "INVALID_TOOL_CALL")

    def test_partial_output_not_completed(self):
        class Partial:
            def next(self, results, timeout):
                return Turn(text="truncated", complete=False)

        self.assertEqual(run(Partial())["status"], "INCOMPLETE")

    def test_provider_failure(self):
        class Failed:
            def next(self, results, timeout):
                raise ProviderError("Do not expose provider detail")

        self.assertEqual(run(Failed())["status"], "PROVIDER_ERROR")

    def test_skill_traversal_rejected(self):
        with self.assertRaises(ValueError):
            instructions("../secret")

    def test_runtime_prompt_does_not_load_developer_rules(self):
        self.assertNotIn("## Maintain context", instructions())

    def test_openai_protocol_roundtrip(self):
        bodies = []

        def transport(url, headers, body, timeout):
            self.assertEqual(url, "https://api.openai.com/v1/responses")
            self.assertEqual(headers["Authorization"], "Bearer fake")
            bodies.append(json.loads(json.dumps(body)))
            if len(bodies) == 1:
                return {
                    "status": "completed",
                    "output": [
                        {
                            "type": "function_call",
                            "call_id": "one",
                            "name": "get_service_status",
                            "arguments": '{"service_name":"payment-api"}',
                        }
                    ],
                }
            return {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Synthetic DEGRADED"}],
                    }
                ],
            }

        result = run(OpenAIProvider("fake", "model", "rules", "prompt", TOOLS, transport))
        self.assertEqual(result["status"], "COMPLETED")
        self.assertFalse(bodies[0]["store"])
        self.assertEqual(bodies[1]["input"][-1]["call_id"], "one")

    def test_claude_protocol_roundtrip(self):
        bodies = []

        def transport(url, headers, body, timeout):
            self.assertEqual(headers["x-api-key"], "fake")
            bodies.append(json.loads(json.dumps(body)))
            if len(bodies) == 1:
                return {
                    "stop_reason": "tool_use",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "one",
                            "name": "get_service_status",
                            "input": {"service_name": "payment-api"},
                        }
                    ],
                }
            return {
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": "Synthetic DEGRADED"}],
            }

        result = run(ClaudeProvider("fake", "model", "rules", "prompt", TOOLS, transport))
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(bodies[1]["messages"][-1]["content"][0]["tool_use_id"], "one")


if __name__ == "__main__":
    unittest.main()
