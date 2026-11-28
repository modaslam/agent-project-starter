"""Offline model catalog transport, pagination, cache and rotation regressions."""

import http.client
import io
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from runtime.errors import ErrorCode, ProviderError
from runtime.providers import NoRedirect, get
from studio.backend.discovery import Catalog, discover
from studio.backend.management import ManagementError


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = Catalog(self.root)
        env = patch.dict("os.environ", {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def credentials(self, value: str = "fixture-key") -> None:
        (self.root / ".env").write_text(
            f"OPENAI_API_KEY={value}\nANTHROPIC_API_KEY=fixture-claude\n"
        )

    def test_openai_wire_and_cache_redaction(self):
        self.credentials()
        with patch("studio.backend.discovery.get") as transport:
            self.assertEqual(self.catalog.view("openai").status, "not_loaded")
            transport.assert_not_called()
            transport.return_value = {
                "data": [
                    {"id": "gpt-fixture"},
                    {"id": "gpt-fixture"},
                    {"id": "ft:example"},
                    {"id": "fixture-key"},
                    {"id": "fixture-claude"},
                    {"id": "sk-secret"},
                    {"id": "invalid model"},
                ]
            }
            result = self.catalog.refresh("openai")
            self.assertEqual(result.models, ["ft:example", "gpt-fixture"])
            self.assertEqual(result.status, "ready")
            self.assertIsNotNone(result.fetched_at)
            url, headers, timeout = transport.call_args.args
            self.assertEqual(url, "https://api.openai.com/v1/models")
            self.assertEqual(headers, {"Authorization": "Bearer fixture-key"})
            self.assertLessEqual(timeout, 10)
            self.assertEqual(self.catalog.view("openai"), result)
            transport.assert_called_once()
            self.assertNotIn("fixture-key", result.model_dump_json())
            self.assertEqual(Catalog(self.root).view("openai").status, "not_loaded")

    def test_claude_pagination_and_malformed_cursor(self):
        with patch("studio.backend.discovery.get") as transport:
            transport.side_effect = [
                {"data": [{"id": "claude-a"}], "has_more": True, "last_id": "claude-a"},
                {"data": [{"id": "claude-b"}], "has_more": False, "last_id": "claude-b"},
            ]
            self.assertEqual(discover("claude", "fixture", {}), (["claude-a", "claude-b"], False))
            self.assertEqual(
                transport.call_args_list[0].args[0], "https://api.anthropic.com/v1/models?limit=100"
            )
            self.assertEqual(
                transport.call_args_list[1].args[0],
                "https://api.anthropic.com/v1/models?limit=100&after_id=claude-a",
            )
            self.assertEqual(
                transport.call_args_list[0].args[1],
                {"x-api-key": "fixture", "anthropic-version": "2023-06-01"},
            )
            transport.side_effect = None
            transport.return_value = {
                "data": [{"id": "claude-a"}],
                "has_more": True,
                "last_id": "claude-a",
            }
            with self.assertRaises(ProviderError) as caught:
                discover("claude", "fixture", {})
            self.assertEqual(caught.exception.code, ErrorCode.INVALID_RESPONSE)

    def test_missing_key_rotation_and_exported_precedence(self):
        with patch(
            "studio.backend.discovery.get", return_value={"data": [{"id": "model-a"}]}
        ) as transport:
            self.assertEqual(self.catalog.refresh("openai").status, "missing_key")
            transport.assert_not_called()
            self.credentials()
            self.catalog.refresh("openai")
            self.credentials("rotated-key")
            self.assertEqual(self.catalog.view("openai").status, "not_loaded")
            self.assertEqual(self.catalog.view("openai").models, [])
            with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
                self.assertEqual(self.catalog.refresh("openai").status, "missing_key")
            transport.assert_called_once()

    def test_credential_change_during_request_discards_result(self):
        self.credentials()

        def rotate(*args):
            self.credentials("new-key")
            return {"data": [{"id": "private-model"}]}

        with patch("studio.backend.discovery.get", side_effect=rotate):
            result = self.catalog.refresh("openai")
        self.assertEqual(result.status, "not_loaded")
        self.assertEqual(result.models, [])

    def test_concurrent_refresh_for_same_provider_is_blocked(self):
        self.credentials()
        entered = threading.Event()
        release = threading.Event()

        def delayed(*args):
            entered.set()
            release.wait(2)
            return {"data": [{"id": "model-a"}]}

        with patch("studio.backend.discovery.get", side_effect=delayed) as transport:
            thread = threading.Thread(target=self.catalog.refresh, args=("openai",))
            thread.start()
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(self.catalog.view("openai").status, "not_loaded")
                with self.assertRaises(ManagementError):
                    self.catalog.refresh("openai")
            finally:
                release.set()
                thread.join(2)
            self.assertFalse(thread.is_alive())
            transport.assert_called_once()
            self.assertEqual(self.catalog.view("openai").models, ["model-a"])

    def test_expiry_and_retryable_error_stale_but_auth_error_clears(self):
        self.credentials()
        with patch(
            "studio.backend.discovery.get", return_value={"data": [{"id": "gpt-fixture"}]}
        ) as transport:
            with patch("studio.backend.discovery.time.monotonic", return_value=100):
                self.catalog.refresh("openai")
            with patch("studio.backend.discovery.time.monotonic", return_value=1001):
                self.assertEqual(self.catalog.view("openai").status, "stale")
            transport.side_effect = ProviderError(code=ErrorCode.RATE_LIMITED)
            stale = self.catalog.refresh("openai")
            self.assertEqual(stale.status, "stale")
            self.assertEqual(stale.models, ["gpt-fixture"])
            self.assertEqual(stale.error_code, "RATE_LIMITED")
            transport.side_effect = ProviderError(code=ErrorCode.AUTHENTICATION)
            rejected = self.catalog.refresh("openai")
            self.assertEqual(rejected.status, "error")
            self.assertEqual(rejected.models, [])

    def test_catalog_limits_and_invalid_payload(self):
        with (
            patch("studio.backend.discovery.MAX_MODELS", 2),
            patch("studio.backend.discovery.get") as transport,
        ):
            transport.return_value = {"data": [{"id": "c"}, {"id": "a"}, {"id": "b"}]}
            self.assertEqual(discover("openai", "fixture", {}), (["a", "b"], True))
            transport.return_value = {"data": [{"owner": "invalid"}]}
            with self.assertRaises(ProviderError):
                discover("openai", "fixture", {})
        with (
            patch("studio.backend.discovery.MAX_PAGES", 1),
            patch(
                "studio.backend.discovery.get",
                return_value={"data": [{"id": "a"}], "has_more": True, "last_id": "a"},
            ),
        ):
            self.assertEqual(discover("claude", "fixture", {}), (["a"], True))

    def test_get_transport_is_get_only_and_refuses_redirects(self):
        with patch("runtime.providers.urllib.request.build_opener") as builder:
            opener = builder.return_value
            opener.open.return_value.__enter__.return_value.read.return_value = b'{"data":[]}'
            self.assertEqual(
                get("https://api.openai.com/v1/models", {"Authorization": "Bearer fixture"}, 2),
                {"data": []},
            )
            request = opener.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertIsNone(request.data)
            self.assertIsInstance(builder.call_args.args[0], NoRedirect)
            opener.open.side_effect = urllib.error.HTTPError(
                "https://api.openai.com/v1/models",
                302,
                "redirect",
                http.client.HTTPMessage(),
                io.BytesIO(b"{}"),
            )
            with self.assertRaises(ProviderError) as caught:
                get("https://api.openai.com/v1/models", {"Authorization": "Bearer fixture"}, 2)
            self.assertEqual(caught.exception.code, ErrorCode.REDIRECT_REJECTED)
