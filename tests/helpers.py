"""Shared test fixtures: a real server on a free port, a fake model and a small HTTP client."""

from __future__ import annotations

import http.client
import json
import threading
import unittest
from typing import Any

from airwise.app import create_server
from airwise.config import Settings
from airwise.llm import PlanModel

PLAN_REPLY = json.dumps({
    "headline": "h",
    "context": [],
    "items": [{"id": "a", "category": "air", "title": "Open a window"}],
})


class FakeModel:
    """A stand-in for the model. Records prompts, and can fail or wait on demand."""

    name = "fake-model"

    def __init__(self, reply: str = PLAN_REPLY) -> None:
        self.reply = reply
        self.error: Exception | None = None
        self.prompts: list[str] = []
        self.started = threading.Event()
        self.release: threading.Event | None = None

    def reset(self) -> None:
        """Forget earlier calls, so a test that waits for `started` is not satisfied by a previous test."""
        self.prompts.clear()
        self.started.clear()
        self.release = None
        self.error = None

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        self.started.set()  # tests that wait on this must call reset() first
        if self.release is not None:
            self.release.wait(10)
        if self.error is not None:
            raise self.error
        return self.reply


class ServerCase(unittest.TestCase):
    """Starts one server per test class. Subclasses set `overrides` (Settings) and `model`."""

    overrides: dict[str, Any] = {}
    model: PlanModel | None = None
    port = 0

    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(Settings(port=0, **cls.overrides), client=cls.model)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join(timeout=5)

    def request(
        self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        send = dict(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            send.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=data, headers=send)
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, raw
        finally:
            conn.close()

    def post_plan(self, profile: Any, headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
        status, _, raw = self.request("POST", "/api/plan", profile, headers)
        return status, json.loads(raw)
