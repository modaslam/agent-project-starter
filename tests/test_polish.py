"""Agent extension and safe provider-error regressions; never call real APIs."""

import http.client
import io
import json
import sys
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.agent import run
from runtime.definitions import get_definition
from runtime.errors import ErrorCode, ProviderError
from runtime.providers import ClaudeProvider, OpenAIProvider, post
from runtime.tools import InvalidArguments, Tool, ToolRegistry


class RegistryTests(unittest.TestCase):
    def test_text_agent_has_no_diagnostic_tools(self):
        definition = get_definition("text-assistant")
        self.assertEqual(definition.tools.schemas(), [])
        self.assertEqual(
            definition.tools.dispatch("get_service_status", {}),
            {"ok": False, "error": "TOOL_NOT_ALLOWED"},
        )

    def test_unknown_definition_fails_closed(self):
        with self.assertRaises(ValueError):
            get_definition("unregistered")

    def test_duplicate_tools_rejected(self):
        tool = Tool("one", "example", {}, lambda args: {}, lambda args: {"ok": True})
        with self.assertRaises(ValueError):
            ToolRegistry((tool, tool))

    def test_validation_prevents_execution(self):
        called = []

        def validate(args):
            raise InvalidArguments()

        def execute(args):
            called.append(args)
            return {"ok": True}

        registry = ToolRegistry((Tool("one", "example", {}, validate, execute),))
        self.assertEqual(registry.dispatch("one", {})["error"], "INVALID_ARGUMENTS")
        self.assertEqual(called, [])

    def test_schema_is_defensively_copied(self):
        registry = get_definition("diagnostics").tools
        exported = registry.schemas()
        exported[0]["schema"]["additionalProperties"] = True
        self.assertFalse(registry.schemas()[0]["schema"]["additionalProperties"])

    def test_write_tool_is_not_replay_safe(self):
        registry = ToolRegistry(
            (Tool("write", "example", {}, lambda args: {}, lambda args: {"ok": True}),)
        )
        self.assertEqual(registry.replay_safe_names(), [])


def headers(request_id=None):
    value = Message()
    if request_id:
        value["x-request-id"] = request_id
    return value


class ErrorTests(unittest.TestCase):
    def invoke(self, failure):
        opener = Mock()
        opener.open.side_effect = failure
        with patch("urllib.request.build_opener", return_value=opener):
            with self.assertRaises(ProviderError) as caught:
                post(
                    "https://api.openai.com/v1/responses",
                    {"Authorization": "Bearer PRIVATE"},
                    {},
                    1,
                )
        self.assertNotIn("PRIVATE", str(caught.exception))
        self.assertNotIn("PRIVATE", json.dumps(caught.exception.public()))
        return caught.exception

    def test_authentication_error_has_safe_request_metadata(self):
        error = self.invoke(
            urllib.error.HTTPError(
                "https://example.invalid",
                401,
                "PRIVATE",
                headers("req_test"),
                io.BytesIO(b'{"error":{"message":"PRIVATE"}}'),
            )
        )
        self.assertEqual(error.code, ErrorCode.AUTHENTICATION)
        self.assertFalse(error.public()["retryable"])
        self.assertEqual(error.request_id, "req_test")

    def test_rate_limit_is_classified(self):
        error = self.invoke(
            urllib.error.HTTPError(
                "https://example.invalid", 429, "PRIVATE", headers(), io.BytesIO(b"{}")
            )
        )
        self.assertEqual(error.code, ErrorCode.RATE_LIMITED)
        self.assertTrue(error.public()["retryable"])

    def test_quota_is_not_marked_transient(self):
        error = self.invoke(
            urllib.error.HTTPError(
                "https://example.invalid",
                429,
                "PRIVATE",
                headers(),
                io.BytesIO(b'{"error":{"code":"insufficient_quota","message":"PRIVATE"}}'),
            )
        )
        self.assertEqual(error.code, ErrorCode.QUOTA_EXCEEDED)
        self.assertFalse(error.public()["retryable"])

    def test_service_failure(self):
        error = self.invoke(
            urllib.error.HTTPError(
                "https://example.invalid",
                503,
                "PRIVATE",
                headers(),
                io.BytesIO(b"not json PRIVATE"),
            )
        )
        self.assertEqual(error.code, ErrorCode.PROVIDER_UNAVAILABLE)

    def test_timeout_and_connection_are_distinct(self):
        self.assertEqual(self.invoke(TimeoutError("PRIVATE")).code, ErrorCode.TIMEOUT)
        self.assertEqual(
            self.invoke(urllib.error.URLError("PRIVATE")).code, ErrorCode.CONNECTION_ERROR
        )

    def test_dropped_and_garbled_responses_are_connection_errors(self):
        for failure in (
            http.client.IncompleteRead(b"PRIVATE", 10),
            http.client.BadStatusLine("PRIVATE"),
            ConnectionResetError("PRIVATE"),
        ):
            with self.subTest(type(failure).__name__):
                error = self.invoke(failure)
                self.assertEqual(error.code, ErrorCode.CONNECTION_ERROR)
                self.assertTrue(error.public()["retryable"])

    def test_deeply_nested_json_is_an_invalid_response(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"[" * 200_000
        self.assertEqual(self.invoke([response]).code, ErrorCode.INVALID_RESPONSE)

    def test_unreadable_error_body_keeps_the_http_status(self):
        for failure in (http.client.IncompleteRead(b"PRIVATE", 10), RecursionError()):
            with self.subTest(type(failure).__name__):
                body = Mock()
                body.read.side_effect = failure
                error = self.invoke(
                    urllib.error.HTTPError(
                        "https://example.invalid", 503, "PRIVATE", headers(), body
                    )
                )
                self.assertEqual(error.code, ErrorCode.PROVIDER_UNAVAILABLE)
                self.assertEqual(error.http_status, 503)

    def test_redirect_is_rejected(self):
        error = self.invoke(
            urllib.error.HTTPError(
                "https://example.invalid", 302, "PRIVATE", headers(), io.BytesIO(b"")
            )
        )
        self.assertEqual(error.code, ErrorCode.REDIRECT_REJECTED)

    def test_public_result_contains_classification_not_message(self):
        class Failed:
            def next(self, results, timeout):
                raise ProviderError("PRIVATE", code=ErrorCode.TIMEOUT)

        result = run(Failed())
        self.assertEqual(result["status"], "PROVIDER_ERROR")
        self.assertEqual(result["error"]["code"], "TIMEOUT")
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_missing_openai_envelope_is_rejected(self):
        provider = OpenAIProvider("fake", "model", "rules", "prompt", [], lambda *args: {})
        with self.assertRaises(ProviderError) as caught:
            provider.next([], 1)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_RESPONSE)

    def test_failed_openai_reply_is_a_provider_error_that_can_be_resumed(self):
        for error, code in (
            ({"code": "server_error", "message": "PRIVATE"}, "PROVIDER_UNAVAILABLE"),
            ({"code": "insufficient_quota", "message": "PRIVATE"}, "QUOTA_EXCEEDED"),
            (None, "PROVIDER_UNAVAILABLE"),
        ):
            with self.subTest(code=code, error=error):
                reply = {"status": "failed", "output": [], "error": error}
                states = []
                provider = OpenAIProvider(
                    "fake", "model", "rules", "prompt", [], lambda *args, reply=reply: reply
                )
                result = run(provider, checkpoint=lambda state: states.append(state["phase"]))
                self.assertEqual(result["status"], "PROVIDER_ERROR")
                self.assertEqual(result["error"]["code"], code)
                self.assertNotIn("PRIVATE", json.dumps(result))
                self.assertNotEqual(states[-1], "blocked")

    def test_missing_claude_envelope_is_rejected(self):
        provider = ClaudeProvider("fake", "model", "rules", "prompt", [], lambda *args: {})
        with self.assertRaises(ProviderError) as caught:
            provider.next([], 1)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_RESPONSE)

    def test_untrusted_request_id_is_not_echoed(self):
        error = ProviderError(request_id="PRIVATE")
        self.assertIsNone(error.request_id)
