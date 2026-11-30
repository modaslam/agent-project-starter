"""Exercise the public URL boundary and CLI registry without network traffic."""

import socket
import unittest
from unittest.mock import patch

from runtime.definitions import select_tools
from runtime.web_reader import MAX_TEXT, fetch, public_address, target


class WebReaderTests(unittest.TestCase):
    def test_rejects_nonpublic_url_forms_before_any_request(self):
        for url in (
            "http://example.com",
            "https://user@example.com",
            "https://example.com:8080",
            "https://127.0.0.1",
            "https://localhost",
            "https://example.com\\hidden",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                target(url)

    def test_rejects_mixed_public_and_private_dns_results(self):
        def address(ip):
            return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))

        with patch("runtime.web_reader.socket.getaddrinfo", return_value=[address("8.8.8.8")]):
            self.assertEqual(public_address("example.com"), "8.8.8.8")
        for ip in ("127.0.0.1", "192.168.0.42", "169.254.169.254", "224.0.0.1"):
            with (
                self.subTest(ip=ip),
                patch(
                    "runtime.web_reader.socket.getaddrinfo",
                    return_value=[address("8.8.8.8"), address(ip)],
                ),
                self.assertRaises(ValueError),
            ):
                public_address("example.com")

    def test_registered_tool_validates_and_bounds_text(self):
        tools = select_tools(["web-reading/read_webpage"])
        with patch(
            "runtime.web_reader.fetch", return_value=("a" * (MAX_TEXT + 1), "text/plain", False)
        ) as fetch:
            rejected = tools.dispatch("read_webpage", {"url": "http://example.com"})
            self.assertEqual(rejected["error"], "INVALID_ARGUMENTS")
            fetch.assert_not_called()
            result = tools.dispatch("read_webpage", {"url": "https://example.com"})
        self.assertTrue(result["ok"])
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["text"]), MAX_TEXT)

    def test_transport_uses_validated_address_and_refuses_redirects(self):
        with (
            patch("runtime.web_reader.public_address", return_value="8.8.8.8") as resolve,
            patch("runtime.web_reader.socket.create_connection") as connect,
            patch("runtime.web_reader.ssl.create_default_context") as create_context,
            patch("runtime.web_reader.http.client.HTTPSConnection") as https,
        ):
            connection = https.return_value
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = 302
            response.headers.get_content_type.return_value = "text/html"
            with self.assertRaises(ValueError):
                fetch("https://example.com/article", {"text/html"})

        resolve.assert_called_once_with("example.com")
        connect.assert_called_once_with(("8.8.8.8", 443), timeout=8)
        create_context.return_value.wrap_socket.assert_called_once_with(
            connect.return_value.__enter__.return_value, server_hostname="example.com"
        )
        connection.request.assert_called_once_with(
            "GET", "/article", headers={"User-Agent": "AgentStudio-WebReader/1"}
        )
        response.read1.assert_not_called()
