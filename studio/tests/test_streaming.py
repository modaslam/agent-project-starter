"""Offline stream framing, provider event contracts, and cancellation."""

import http.client
import io
import threading
import unittest
from email.message import Message
from typing import Literal
from unittest.mock import patch

from runtime.errors import ErrorCode, ProviderError
from studio.backend.live import LiveExecution
from studio.backend.models import PlaygroundPlan
from studio.backend.playground import Prepared
from studio.backend.streaming import safe_text, sse_events, stream_text_turn


def prepared(provider: Literal["openai", "claude", "demo"] = "openai"):
    return Prepared(
        PlaygroundPlan(
            agent="text-assistant",
            provider=provider,
            model="fixture-model",
            ready=True,
            revision="a" * 64,
            max_output_tokens=128,
            max_context_bytes=65536,
            deadline_seconds=10,
            request_timeout_seconds=5,
        ),
        "Fixture instructions",
        "fixture-secret",
        ("fixture-secret",),
    )


class StreamingTests(unittest.TestCase):
    def test_sse_frames_and_transport_boundaries(self):
        class Response(io.BytesIO):
            headers = Message()

        response = Response(
            b': comment\r\nevent: output\r\ndata: {"type":\r\ndata: "hello"}\r\n\r\n'
        )
        response.headers["Content-Type"] = "text/event-stream"
        with patch("studio.backend.streaming.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = response
            self.assertEqual(
                list(sse_events("https://api.openai.com/v1/responses", {}, {}, 2, lambda: None)),
                [{"type": "hello"}],
            )
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.method, "POST")
            self.assertEqual(req.get_header("Accept"), "text/event-stream")
        self.assertTrue(response.closed)

    def test_dropped_stream_is_a_retryable_connection_error(self):
        for failure in (ConnectionResetError("PRIVATE"), http.client.IncompleteRead(b"PRIVATE")):
            with self.subTest(type(failure).__name__):
                with patch("studio.backend.streaming.urllib.request.build_opener") as opener:
                    opener.return_value.open.side_effect = failure
                    with self.assertRaises(ProviderError) as caught:
                        list(sse_events("https://api.openai.com", {}, {}, 2, lambda: None))
                self.assertEqual(caught.exception.code, ErrorCode.CONNECTION_ERROR)

    def test_openai_redaction_and_terminal_usage(self):
        previews = []

        def transport(url, headers, body, timeout, check):
            self.assertEqual(url, "https://api.openai.com/v1/responses")
            self.assertEqual(body["tools"], [])
            self.assertTrue(body["stream"])
            self.assertFalse(body["store"])
            yield {"type": "response.output_text.delta", "delta": "A fixture-"}
            yield {"type": "response.output_text.delta", "delta": "secret B"}
            yield {
                "type": "response.completed",
                "response": {"output": [], "usage": {"input_tokens": 12, "output_tokens": 4}},
            }

        result = stream_text_turn(
            prepared(),
            [{"role": "user", "content": "Hello"}],
            previews.append,
            lambda: False,
            transport,
        )
        self.assertEqual(previews, ["A ", "A [redacted] B"])
        self.assertEqual(
            result, ("COMPLETED", "A [redacted] B", {"input_tokens": 12, "output_tokens": 4})
        )
        self.assertEqual(safe_text("aaaa", ("aaaa",)), "[redacted]")

    def test_claude_text_and_cumulative_usage(self):
        def transport(url, headers, body, timeout, check):
            self.assertEqual(url, "https://api.anthropic.com/v1/messages")
            self.assertTrue(body["stream"])
            self.assertEqual(body["tools"], [])
            yield {
                "type": "message_start",
                "message": {"usage": {"input_tokens": 5, "output_tokens": 1}},
            }
            yield {"type": "content_block_start", "content_block": {"type": "text", "text": ""}}
            yield {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hi"}}
            yield {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn"},
                "usage": {"output_tokens": 2},
            }
            yield {"type": "message_stop"}

        result = stream_text_turn(
            prepared("claude"),
            [{"role": "user", "content": "Hello"}],
            lambda _: None,
            lambda: False,
            transport,
        )
        self.assertEqual(result, ("COMPLETED", "Hi", {"input_tokens": 5, "output_tokens": 2}))

    def test_interruption_tool_rejection_and_cancel(self):
        events = [{"type": "response.output_text.delta", "delta": "Partial"}]
        args = (prepared(), [{"role": "user", "content": "Hello"}])
        self.assertEqual(
            stream_text_turn(*args, lambda _: None, lambda: False, lambda *a: iter(events))[0],
            "INTERRUPTED",
        )
        tool = [{"type": "response.output_item.added", "item": {"type": "function_call"}}]
        self.assertEqual(
            stream_text_turn(*args, lambda _: None, lambda: False, lambda *a: iter(tool))[0],
            "INVALID_RESPONSE",
        )
        stopped = threading.Event()
        result = stream_text_turn(
            *args, lambda _: stopped.set(), stopped.is_set, lambda *a: iter(events)
        )
        self.assertEqual(result, ("CANCELLED", None, {}))

    def test_live_progress_is_scoped_and_cancellation_settles(self):
        live = LiveExecution()
        published = threading.Event()
        finish = threading.Event()
        results = []

        def execute(prepared, messages, publish, cancelled):
            publish("Partial")
            published.set()
            finish.wait(2)
            self.assertTrue(cancelled())
            return "COMPLETED", "Should be discarded", {}

        with patch("studio.backend.live.stream_text_turn", side_effect=execute):
            worker = threading.Thread(
                target=lambda: results.append(
                    live.execute(prepared(), [], "a" * 32, "conversation", "b" * 32)
                )
            )
            worker.start()
            try:
                self.assertTrue(published.wait(2))
                active = live.state().active
                assert active is not None
                self.assertEqual(active.response, "Partial")
                cancelled = live.cancel(active.run_id).active
                assert cancelled is not None
                self.assertEqual(cancelled.response, "")
                self.assertEqual(cancelled.status, "CANCELLING")
            finally:
                finish.set()
                worker.join(2)
        self.assertEqual(results, [("CANCELLED", None, {})])
        self.assertIsNone(live.state().active)
