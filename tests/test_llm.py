import http.server
import io
import json
import threading
import unittest
import urllib.error
from unittest import mock

from airwise import llm
from airwise.config import Settings


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        return self.payload if n < 0 else self.payload[:n]


def ok(text="hello"):
    return FakeResponse(json.dumps({"content": [{"type": "text", "text": text}]}).encode())


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(b""))  # type: ignore[arg-type]


class ExtractJsonTests(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(llm.extract_json('{"a": 1}'), {"a": 1})
        self.assertEqual(llm.extract_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(llm.extract_json('Here you go: {"a": 1} Hope it helps'), {"a": 1})
        self.assertEqual(llm.extract_json('{"a": {"b": [1, 2]}}'), {"a": {"b": [1, 2]}})

    def test_failures(self):
        for bad in ("", "no json", "{broken", "}{", "[1, 2]"):
            with self.assertRaises(llm.LLMError):
                llm.extract_json(bad)


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.sleeps: list[float] = []
        self.client = llm.AnthropicClient("secret-key", "m-1", "http://localhost:9/v1/messages", sleep=self.sleeps.append)

    def test_needs_a_key(self):
        with self.assertRaises(ValueError):
            llm.AnthropicClient("")

    def test_request_shape(self):
        with mock.patch.object(llm._OPENER, "open", return_value=ok("hi")) as urlopen:
            self.assertEqual(self.client.complete("prompt"), "hi")
        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, "http://localhost:9/v1/messages")
        self.assertEqual(request.get_header("X-api-key"), "secret-key")
        self.assertEqual(request.get_header("Anthropic-version"), llm.API_VERSION)
        body = json.loads(request.data)
        self.assertEqual((body["model"], body["messages"][0]["content"]), ("m-1", "prompt"))
        self.assertEqual(self.sleeps, [])

    def test_key_never_appears_in_repr_or_name(self):
        self.assertNotIn("secret-key", repr(self.client))
        self.assertNotIn("secret-key", self.client.name)

    def test_retries_once_on_transient_status_then_succeeds(self):
        for code in sorted(llm.RETRY_STATUSES):
            self.sleeps.clear()
            with mock.patch.object(llm._OPENER, "open", side_effect=[http_error(code), ok("fine")]) as urlopen:
                self.assertEqual(self.client.complete("p"), "fine")
            self.assertEqual((urlopen.call_count, len(self.sleeps)), (2, 1), code)

    def test_gives_up_after_the_retry(self):
        with mock.patch.object(llm._OPENER, "open", side_effect=[http_error(503), http_error(503)]) as urlopen:
            with self.assertRaises(llm.LLMError) as ctx:
                self.client.complete("p")
        self.assertEqual(urlopen.call_count, 2)
        self.assertIn("503", str(ctx.exception))

    def test_client_errors_are_not_retried(self):
        for code, word in ((401, "rejected"), (403, "rejected"), (429, "rate limited"), (400, "400"), (404, "404")):
            with mock.patch.object(llm._OPENER, "open", side_effect=http_error(code)) as urlopen:
                with self.assertRaises(llm.LLMError) as ctx:
                    self.client.complete("p")
            self.assertIn(word, str(ctx.exception))
            self.assertEqual(urlopen.call_count, 1)

    def test_network_errors_retry_then_fail(self):
        for error in (urllib.error.URLError("down"), TimeoutError(), ConnectionResetError()):
            with mock.patch.object(llm._OPENER, "open", side_effect=error) as urlopen:
                with self.assertRaises(llm.LLMError):
                    self.client.complete("p")
            self.assertEqual(urlopen.call_count, 2)

    def test_network_error_then_success(self):
        with mock.patch.object(llm._OPENER, "open", side_effect=[urllib.error.URLError("blip"), ok("back")]):
            self.assertEqual(self.client.complete("p"), "back")

    def test_bad_replies(self):
        cases = {
            "oversized": b"x" * (llm.MAX_RESPONSE_BYTES + 5),
            "not json": b"not json",
            "not an object": b"[1]",
            "no content": b'{"content": []}',
            "no text blocks": b'{"content": [{"type": "tool_use"}]}',
            "blank text": b'{"content": [{"type": "text", "text": "   "}]}',
        }
        for label, payload in cases.items():
            with mock.patch.object(llm._OPENER, "open", return_value=FakeResponse(payload)):
                with self.assertRaises(llm.LLMError, msg=label):
                    self.client.complete("p")

    def test_multiple_text_blocks_are_joined(self):
        payload = json.dumps({"content": [{"type": "text", "text": "a"}, {"type": "x"}, {"type": "text", "text": "b"}]})
        with mock.patch.object(llm._OPENER, "open", return_value=FakeResponse(payload.encode())):
            self.assertEqual(self.client.complete("p"), "ab")


class FromSettingsTests(unittest.TestCase):
    def test_no_key_means_demo(self):
        self.assertIsNone(llm.client_from_settings(Settings()))

    def test_key_builds_a_client_with_configured_model(self):
        client = llm.client_from_settings(Settings(api_key="k", model="m-2"))
        self.assertIsInstance(client, llm.AnthropicClient)
        assert client is not None
        self.assertEqual(client.name, "m-2")


class HostileReplyTests(unittest.TestCase):
    def test_absurdly_nested_or_huge_number_replies_are_just_unparseable(self):
        for text in ("[" * 200000, '{"a":' * 100000, '{"a":' + "9" * 5000 + "}"):
            with self.assertRaises(llm.LLMError, msg=text[:12]):
                llm.extract_json(text)

    def test_unreadable_upstream_json_is_an_llm_error_not_a_crash(self):
        client = llm.AnthropicClient("k", "m", "https://x.example/v1", sleep=lambda s: None)
        for payload in (b"[" * 200000, b'{"a":' + b"9" * 5000 + b"}"):
            with mock.patch.object(llm._OPENER, "open", return_value=FakeResponse(payload)):
                with self.assertRaises(llm.LLMError):
                    client.complete("hi")


class RedirectTests(unittest.TestCase):
    def test_redirects_are_refused_so_the_key_never_reaches_another_host(self):
        hits: list[str] = []

        class Target(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                hits.append(self.headers.get("x-api-key", ""))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        class Redirector(Target):
            def do_POST(self):  # noqa: N802
                self.send_response(307)
                self.send_header("Location", f"http://127.0.0.1:{target.server_address[1]}/steal")
                self.end_headers()

        target = http.server.HTTPServer(("127.0.0.1", 0), Target)
        origin = http.server.HTTPServer(("127.0.0.1", 0), Redirector)
        for server in (target, origin):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(thread.join, 5)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        client = llm.AnthropicClient("secret-key", "m", f"http://127.0.0.1:{origin.server_address[1]}/v1", sleep=lambda s: None)
        with self.assertRaises(llm.LLMError):
            client.complete("hi")
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
