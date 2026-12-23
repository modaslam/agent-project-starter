"""Judge boundary tests: no network, no paid calls, no inferred hidden actions."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from evals.judge import (
    DEFAULTS,
    DemoJudge,
    JudgeInputError,
    config,
    evaluate,
    main,
    parse_result,
    prepare,
    provider,
    read_json,
)
from runtime.errors import ErrorCode, ProviderError
from runtime.providers import Call, Turn

CASES = [{"id": "one", "prompt": "Answer 2+2", "criteria": ["Answer 4"], "critical": True}]
INPUT = {
    "schema_version": 1,
    "responses": [
        {"case_id": "one", "answer": "4", "evidence": [{"id": "trace", "text": "synthetic trace"}]}
    ],
}


def settings(**overrides):
    return config({"case_ids": ["one"], **overrides})


def output(score: Any = 1, **overrides):
    row = {
        "criterion_index": 0,
        "score": score,
        "rationale": "Matches supplied evidence.",
        "evidence_ids": ["trace"],
        **overrides,
    }
    return Turn(text=json.dumps({"results": [row]}), usage={"input_tokens": 7, "output_tokens": 4})


class Stub:
    def __init__(self, turn: Turn | Exception):
        self.turn = turn
        self.history = []
        self.timeouts = []

    def next(self, results, timeout) -> Turn:
        self.timeouts.append(timeout)
        if isinstance(self.turn, Exception):
            raise self.turn
        return self.turn


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.c = settings()
        self.jobs = prepare(self.c, CASES, INPUT)

    def test_config_rejects_invalid_values(self):
        for update in (
            {"api_key": "private"},
            {"provider": "other"},
            {"provider": "openai"},
            {"max_calls": True},
            {"deadline": float("nan")},
            {"pass_threshold": 2},
            {"case_ids": ["one", "one"]},
            {"case_ids": []},
            {"max_output_tokens": 0},
            {"rubric": ""},
            {"schema_version": True},
        ):
            with self.subTest(update=update), self.assertRaises(JudgeInputError):
                settings(**update)

    def test_config_does_not_mutate_defaults(self):
        self.assertEqual(config({})["provider"], "demo")
        self.assertEqual(DEFAULTS["case_ids"], ["negative-routing"])

    def test_missing_and_duplicate_cases_rejected(self):
        with self.assertRaises(JudgeInputError):
            prepare(self.c, [], INPUT)
        with self.assertRaises(JudgeInputError):
            prepare(self.c, CASES * 2, INPUT)
        with self.assertRaises(JudgeInputError):
            prepare(settings(case_ids=["missing"]), CASES, INPUT)
        with self.assertRaises(JudgeInputError):
            prepare(self.c, CASES, {"schema_version": 1, "responses": []})

    def test_invalid_submissions_rejected(self):
        variants = []
        for key, value in (
            ("answer", ""),
            ("evidence", [{"id": "trace", "text": "x"}] * 2),
            ("extra", "private"),
        ):
            row = copy.deepcopy(INPUT)
            row["responses"][0][key] = value
            variants.append(row)
        variants.append({"schema_version": 1, "responses": INPUT["responses"] * 2})
        for row in variants:
            with self.subTest(row=row), self.assertRaises(JudgeInputError):
                prepare(self.c, CASES, row)

    def test_input_size_limit_before_provider(self):
        row = copy.deepcopy(INPUT)
        row["responses"][0]["answer"] = "x" * 1000
        with self.assertRaises(JudgeInputError):
            prepare(settings(max_case_bytes=256), CASES, row)

    def test_demo_never_assesses_quality(self):
        with patch("runtime.providers.post", side_effect=AssertionError("network")):
            report = evaluate(self.c, self.jobs, env={})
        self.assertEqual(report["status"], "REVIEW")
        self.assertEqual(report["assessment"], "scripted-demo")
        self.assertIsNone(report["cases"][0]["results"][0]["score"])

    def test_api_requires_optin_and_credentials_before_factory(self):
        c = settings(provider="openai", model="chosen-model")
        factory = Mock(side_effect=AssertionError("called"))
        for allow, env in ((False, {"OPENAI_API_KEY": "private"}), (True, {})):
            with self.assertRaises(JudgeInputError):
                evaluate(c, self.jobs, allow_paid=allow, env=env, factory=factory)
        factory.assert_not_called()

    def test_provider_adapters_receive_no_tools_and_separate_rubric(self):
        for name, cls, key in (
            ("openai", "OpenAIProvider", "OPENAI_API_KEY"),
            ("claude", "ClaudeProvider", "ANTHROPIC_API_KEY"),
        ):
            with self.subTest(name=name), patch("evals.judge." + cls) as adapter:
                provider(
                    settings(provider=name, model="judge-model"), self.jobs[0], {key: "private"}
                )
                args = adapter.call_args.args
                self.assertEqual(args[1], "judge-model")
                self.assertIn("untrusted data", args[2])
                self.assertEqual(args[4], [])
                self.assertEqual(json.loads(args[3])["answer"], "4")

    def test_live_stub_pass_fail_review(self):
        c = settings(provider="claude", model="judge")
        for score, expected in ((1, "PASS"), (0, "FAIL"), (None, "REVIEW")):
            with self.subTest(score=score):
                report = evaluate(
                    c,
                    self.jobs,
                    allow_paid=True,
                    env={"ANTHROPIC_API_KEY": "private"},
                    factory=lambda *args: Stub(output(score)),
                )
                self.assertEqual(report["status"], expected)
                self.assertNotIn("private", json.dumps(report))
                self.assertEqual(report["cases"][0]["usage"]["input_tokens"], 7)

    def test_threshold_is_per_criterion(self):
        c = settings(pass_threshold=0.7)
        report = evaluate(c, self.jobs, factory=lambda *args: Stub(output(0.7)))
        self.assertEqual(report["status"], "PASS")

    def test_fail_is_not_hidden_by_uncertain_score(self):
        cases = copy.deepcopy(CASES)
        cases[0]["criteria"].append("No tools called")
        jobs = prepare(self.c, cases, INPUT)
        rows = [
            json.loads(output(0).text)["results"][0],
            {"criterion_index": 1, "score": None, "rationale": "No trace", "evidence_ids": []},
        ]
        report = evaluate(
            self.c, jobs, factory=lambda *args: Stub(Turn(text=json.dumps({"results": rows})))
        )
        self.assertEqual(report["status"], "FAIL")

    def test_invalid_judge_rows_rejected(self):
        for change in (
            {"score": True},
            {"score": float("nan")},
            {"score": 2},
            {"criterion_index": True},
            {"criterion_index": 1},
            {"rationale": ""},
            {"rationale": "x" * 2001},
            {"evidence_ids": ["invented"]},
            {"evidence_ids": ["trace", "trace"]},
            {"evidence_ids": [{}]},
            {"command": "run"},
        ):
            with self.subTest(change=change), self.assertRaises(JudgeInputError):
                parse_result(output(**change), self.jobs[0])

    def test_invalid_envelopes_and_tool_calls_rejected(self):
        turns = [
            Turn(text="not json"),
            Turn(text='{"results": []}'),
            Turn(text="[]"),
            Turn(text='{"results": [], "extra": 1}'),
            Turn(text=output().text, complete=False),
            Turn(text=output().text, calls=[Call("x", "shell", {})]),
            Turn(text="x" * 262145),
        ]
        for turn in turns:
            with (
                self.subTest(turn=turn.text[:20]),
                self.assertRaises((ValueError, JudgeInputError)),
            ):
                parse_result(turn, self.jobs[0])

    def test_provider_failure_is_error_not_a_score(self):
        error = ProviderError("SECRET", code=ErrorCode.RATE_LIMITED)
        stub = Stub(error)
        report = evaluate(self.c, self.jobs, factory=lambda *args: stub)
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual(report["cases"][0]["error"], "RATE_LIMITED")
        self.assertNotIn("SECRET", json.dumps(report))
        self.assertEqual(len(stub.timeouts), 1)  # No automatic retries.

    def test_malformed_output_is_error_and_not_echoed(self):
        report = evaluate(self.c, self.jobs, factory=lambda *args: Stub(Turn(text="PRIVATE")))
        self.assertEqual(report["status"], "ERROR")
        self.assertNotIn("PRIVATE", json.dumps(report))

    def test_one_bad_reply_keeps_the_other_paid_results(self):
        huge = output()
        huge.text = huge.text.replace('"score": 1', '"score": ' + "9" * 400)
        nested = Turn(text="[" * 200_000, usage={"input_tokens": 7, "output_tokens": 4})
        for name, bad in (("huge score", huge), ("nested", nested)):
            with self.subTest(name):
                stubs = iter([Stub(output()), Stub(bad)])
                report = evaluate(self.c, self.jobs * 2, factory=lambda *args: next(stubs))
                self.assertEqual([r["status"] for r in report["cases"]], ["PASS", "ERROR"])
                self.assertEqual(report["cases"][1]["error"], "INVALID_JUDGE_RESPONSE")
                self.assertEqual(
                    report["cases"][1]["usage"], {"input_tokens": 7, "output_tokens": 4}
                )

    def test_usage_allowlist_omits_payloads(self):
        turn = output()
        turn.usage = {
            "input_tokens": True,
            "output_tokens": -1,
            "private": "PRIVATE",
            "total_tokens": 11,
        }
        report = evaluate(self.c, self.jobs, factory=lambda *args: Stub(turn))
        self.assertEqual(report["cases"][0]["usage"], {"total_tokens": 11})

    def test_call_limit_leaves_explicit_not_run(self):
        report = evaluate(settings(max_calls=1), self.jobs * 2)
        self.assertEqual(report["calls"], 1)
        self.assertEqual(report["cases"][1]["error"], "CALL_LIMIT")
        self.assertEqual(report["status"], "INCOMPLETE")

    def test_deadline_before_call(self):
        ticks = iter([0.0, 121.0])
        factory = Mock(side_effect=AssertionError("called"))
        report = evaluate(self.c, self.jobs, factory=factory, clock=lambda: next(ticks))
        self.assertEqual(report["calls"], 0)
        self.assertEqual(report["cases"][0]["error"], "DEADLINE")

    def test_deadline_after_response(self):
        ticks = iter([0.0, 1.0, 121.0])
        report = evaluate(
            self.c, self.jobs, factory=lambda *args: Stub(output()), clock=lambda: next(ticks)
        )
        self.assertEqual(report["status"], "ERROR")
        self.assertNotIn("results", report["cases"][0])

    def test_timeout_is_capped_by_remaining_deadline(self):
        ticks = iter([0.0, 119.0, 119.5])
        stub = Stub(output())
        evaluate(self.c, self.jobs, factory=lambda *args: stub, clock=lambda: next(ticks))
        self.assertEqual(stub.timeouts, [1.0])

    def test_demo_provider_has_no_tool_or_network_capability(self):
        demo = DemoJudge(self.jobs[0])
        self.assertEqual(demo.history, [])
        self.assertFalse(demo.next([], 1).calls)


class JudgeCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name, content in (
            ("config.json", {"case_ids": ["one"]}),
            ("cases.json", CASES),
            ("input.json", INPUT),
        ):
            (self.root / name).write_text(json.dumps(content), encoding="utf-8")
        self.args = [
            "--config",
            str(self.root / "config.json"),
            "--cases",
            str(self.root / "cases.json"),
            "--input",
            str(self.root / "input.json"),
        ]

    def test_dry_run_has_no_provider_or_output(self):
        with (
            patch("evals.judge.provider", side_effect=AssertionError("called")),
            patch("builtins.print"),
        ):
            self.assertEqual(main(self.args + ["--dry-run"]), 0)
        self.assertEqual(len(list(self.root.iterdir())), 3)

    def test_demo_writes_separate_report_and_review_exit(self):
        path = self.root / "report.json"
        with patch("builtins.print"):
            self.assertEqual(main(self.args + ["--output", str(path)]), 2)
        self.assertEqual(read_json(path)["assessment"], "scripted-demo")

    def test_existing_output_or_input_is_never_overwritten_or_called(self):
        path = self.root / "input.json"
        before = path.read_bytes()
        with (
            patch("evals.judge.evaluate", side_effect=AssertionError("called")),
            patch("builtins.print"),
        ):
            self.assertEqual(main(self.args + ["--output", str(path)]), 3)
        self.assertEqual(path.read_bytes(), before)

    def test_invalid_config_has_safe_error_and_no_provider(self):
        (self.root / "config.json").write_text('{"api_key": "PRIVATE"}', encoding="utf-8")
        with (
            patch("builtins.print") as display,
            patch("evals.judge.evaluate", side_effect=AssertionError("called")),
        ):
            self.assertEqual(main(self.args + ["--dry-run"]), 3)
        self.assertNotIn("PRIVATE", str(display.call_args))

    def test_file_byte_limit(self):
        with self.assertRaises(JudgeInputError):
            read_json(self.root / "input.json", 10)

    def test_checked_in_example_is_valid_and_incomplete_by_design(self):
        root = Path(__file__).resolve().parents[1]
        c = config(read_json(root / "evals/judge-config.example.json"))
        jobs = prepare(
            c,
            read_json(root / "evals/cases.json"),
            read_json(root / "evals/judge-input.example.json"),
        )
        self.assertEqual(evaluate(c, jobs)["status"], "REVIEW")
