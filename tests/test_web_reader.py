"""Exercise the public URL boundary and CLI registry without network traffic."""

import socket
import threading
import time
import unittest
from unittest.mock import patch

from runtime.definitions import select_tools
from runtime.web_reader import MAX_TEXT, fetch, public_address, read_page, target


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

    def test_unclosed_hidden_elements_do_not_swallow_the_page(self):
        for html, expected in (
            ("<nav>Menu</nav><p>Article</p>", "Article"),
            ("<nav>Menu<svg><path></nav><p>Article</p>", "Article"),
            ("<nav>Menu<p>Article</p>", "Menu\nArticle"),
            ("<nav>Menu<noscript>Hidden</noscript><p>Article</p>", "Menu\nArticle"),
            ("<p>Article</p><template>Hidden", "Article"),
        ):
            with (
                self.subTest(html=html),
                patch("runtime.web_reader.fetch", return_value=(html, "text/html", False)),
            ):
                self.assertEqual(read_page("https://example.com")["text"], expected)

    def serve(self, chunks, delay):
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)

        def respond():
            try:
                with server.accept()[0] as client:
                    client.recv(4096)
                    for chunk in chunks:
                        client.sendall(chunk)
                        time.sleep(delay)
            except OSError:
                pass

        thread = threading.Thread(target=respond, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        connection = socket.create_connection(server.getsockname())
        self.addCleanup(connection.close)
        return connection

    def fetch_local(self, connection):
        with (
            patch("runtime.web_reader.public_address", return_value="8.8.8.8"),
            patch("runtime.web_reader.socket.create_connection", return_value=connection),
            patch("runtime.web_reader.ssl.create_default_context") as context,
        ):
            context.return_value.wrap_socket.return_value = connection
            return fetch("https://example.com", {"text/html"})

    def test_reads_a_response_through_the_deadline_socket(self):
        head = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 11\r\n\r\n"
        result = self.fetch_local(self.serve([head, b"<p>Hi", b"</p>!!"], 0.01))
        self.assertEqual(result, ("<p>Hi</p>!!", "text/html", False))

    def test_reads_whole_bodies_that_end_when_the_server_closes(self):
        body = b"a" * 40_000
        start = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
        for name, header in (
            ("connection close", b"Connection: close\r\nContent-Length: 40000\r\n\r\n"),
            ("no length", b"\r\n"),
        ):
            with self.subTest(name):
                text, _, truncated = self.fetch_local(self.serve([start + header, body], 0.01))
                self.assertEqual(len(text), len(body))
                self.assertFalse(truncated)

    def test_slow_headers_cannot_extend_the_deadline(self):
        chunks = [b"HTTP/1.1 200 OK\r\n", *[b"X-Slow: 1\r\n"] * 20]
        connection = self.serve(chunks, 0.1)
        started = time.monotonic()
        with patch("runtime.web_reader.READ_SECONDS", 0.4), self.assertRaises(TimeoutError):
            self.fetch_local(connection)
        self.assertLess(time.monotonic() - started, 1.5)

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
