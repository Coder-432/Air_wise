"""HTTP layer: routing, request checks, and the plan endpoint.

`App` holds shared state and the plan-generation logic. `Handler` is a thin
adapter that turns HTTP requests into calls on `App` and results into responses.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__, security
from .config import Settings
from .llm import LLMError, PlanModel, client_from_settings, extract_json
from .prompt import build_prompt
from .ratelimit import RateLimiter, TTLCache
from .static import StaticFiles
from .validate import ProfileError, normalize_plan, parse_profile

log = logging.getLogger("airwise")

PUBLIC = Path(__file__).resolve().parent.parent / "public"
PLAN_PATH = "/api/plan"
HEALTH_PATH = "/api/health"
MAX_BODY = 16 * 1024
SOCKET_TIMEOUT = 15  # seconds; stops slow clients tying up threads
RETRY_AFTER_RATE_LIMIT = "60"
RETRY_AFTER_BUSY = "5"


class BusyError(RuntimeError):
    """Every model slot is in use."""


class App:
    """Shared state for all requests: settings, the model, caches and limits."""

    def __init__(self, settings: Settings, client: PlanModel | None = None, public: Path = PUBLIC) -> None:
        self.settings = settings
        self.client = client
        self.static = StaticFiles(public)
        self.limiter = RateLimiter(settings.rate_per_minute)
        self.cache: TTLCache[dict[str, Any]] = TTLCache(settings.cache_ttl, settings.cache_size)
        self._slots = threading.BoundedSemaphore(settings.max_concurrent)
        self._demo: dict[str, Any] | None = None

    @property
    def demo(self) -> bool:
        """True when no model is configured and the bundled example plan is served."""
        return self.client is None

    @property
    def model_name(self) -> str:
        return self.client.name if self.client else self.settings.model

    def demo_plan(self) -> dict[str, Any]:
        if self._demo is None:
            data = json.loads((self.static.root / "example.json").read_text("utf-8"))
            self._demo = normalize_plan(data["plan"])
        return self._demo

    def generate(self, profile: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Return (plan, was_cached). Raises BusyError or LLMError."""
        if self.client is None:
            return self.demo_plan(), False
        prompt = build_prompt(profile)
        key = hashlib.sha256(f"{self.client.name}\n{prompt}".encode()).hexdigest()
        cached = self.cache.get(key)
        if cached is not None:
            return cached, True
        if not self._slots.acquire(blocking=False):
            raise BusyError
        try:
            plan = normalize_plan(extract_json(self.client.complete(prompt)))
        except ValueError as err:  # normalize_plan found nothing usable
            raise LLMError("The model reply was not in the expected shape. Try again.") from err
        finally:
            self._slots.release()
        self.cache.put(key, plan)
        return plan, False


def _printable(text: str) -> str:
    return "".join(ch if ch.isprintable() else "?" for ch in text)


class Handler(BaseHTTPRequestHandler):
    """Serves the static site and the JSON API. Bound to an `App` by `make_handler`."""

    app: App
    server_version = "Airwise"
    sys_version = ""
    timeout = SOCKET_TIMEOUT

    # --- plumbing ------------------------------------------------------------------
    def version_string(self) -> str:
        return "Airwise"

    def log_message(self, format: str, *args: Any) -> None:
        log.info("%s %s", self.client_key(), _printable(format % args))

    def client_key(self) -> str:
        return security.client_key(
            str(self.client_address[0]), self._header("X-Forwarded-For"), self.app.settings.trust_proxy
        )

    def _header(self, name: str) -> str:
        """A request header, or "" when the request line itself was malformed and no headers exist."""
        headers = getattr(self, "headers", None)
        return headers.get(name, "") if headers is not None else ""

    def _path(self) -> str:
        """The URL path without query or fragment."""
        return self.path.split("?", 1)[0].split("#", 1)[0]

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Replace the library's HTML error page so even protocol errors carry the security headers."""
        self.close_connection = True
        known = code in {status.value for status in HTTPStatus}
        self._error(code, message or (HTTPStatus(code).phrase if known else "Error"))

    def _send(
        self, status: int, body: bytes, ctype: str, headers: dict[str, str] | None = None
    ) -> None:
        head = self.command == "HEAD"  # same headers as GET, no body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for name, value in security.SECURITY_HEADERS.items():
            self.send_header(name, value)
        if self.app.settings.trust_proxy and self._header("X-Forwarded-Proto") == "https":
            self.send_header("Strict-Transport-Security", security.HSTS)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if not head and status not in (204, 304):
            self.wfile.write(body)

    def _json(
        self, status: int, payload: dict[str, Any], headers: dict[str, str] | None = None
    ) -> None:
        merged = {"Cache-Control": "no-store", **(headers or {})}
        self._send(status, json.dumps(payload).encode(), "application/json; charset=utf-8", merged)

    def _error(self, status: int, message: str, headers: dict[str, str] | None = None) -> None:
        self._json(status, {"error": message}, headers)

    # --- GET / HEAD ------------------------------------------------------------------
    def _serve(self) -> None:
        path = self._path()
        if path == HEALTH_PATH:
            health = {"ok": True, "version": __version__, "demo": self.app.demo, "model": self.app.model_name}
            return self._json(200, health)
        if path == PLAN_PATH:
            return self._error(405, "Use POST.", {"Allow": "POST"})
        asset = self.app.static.get(path)
        if asset is None:
            return self._error(404, "Not found.")
        use_gzip = asset.gzipped is not None and security.accepts_gzip(self.headers.get("Accept-Encoding", ""))
        etag = asset.etag[:-1] + '-gz"' if use_gzip else asset.etag
        headers = {"ETag": etag, "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        if etag in self.headers.get("If-None-Match", ""):
            return self._send(304, b"", asset.content_type, headers)
        if use_gzip and asset.gzipped is not None:
            return self._send(200, asset.gzipped, asset.content_type, {**headers, "Content-Encoding": "gzip"})
        self._send(200, asset.body, asset.content_type, headers)

    def do_GET(self) -> None:
        self._serve()

    def do_HEAD(self) -> None:
        self._serve()

    # --- POST /api/plan ----------------------------------------------------------------
    def do_POST(self) -> None:
        try:
            self._plan()
        except (BrokenPipeError, ConnectionResetError):
            return
        except TimeoutError:  # a client that stalls while sending its body
            self.close_connection = True
            self._error(408, "The request took too long to arrive.")
        except Exception:  # never leak internals to the client
            log.exception("unhandled error")
            self._error(500, "Something went wrong on the server.")

    def _plan(self) -> None:
        if self._path() != PLAN_PATH:
            return self._error(404, "Not found.")
        if not self._request_allowed():
            return
        profile = self._read_profile()
        if profile is None:
            return
        try:
            plan, cached = self.app.generate(profile)
        except BusyError:
            return self._error(503, "The server is busy. Try again in a moment.", {"Retry-After": RETRY_AFTER_BUSY})
        except LLMError as err:
            return self._error(502, str(err))
        self._json(200, {"plan": plan, "demo": self.app.demo, "cached": cached})

    def _request_allowed(self) -> bool:
        """Origin, content type and rate limit checks. Sends the error response when refusing."""
        settings = self.app.settings
        origin, site = self.headers.get("Origin"), self.headers.get("Sec-Fetch-Site")
        if not security.is_same_origin(origin, site, self.headers.get("Host", ""), settings.allowed_origins):
            self._error(403, "Cross-site requests are not allowed.")
        elif self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            self._error(415, "Send Content-Type: application/json.")
        elif not self.app.limiter.allow(self.client_key()):
            self._error(429, "Too many requests. Wait a minute and try again.", {"Retry-After": RETRY_AFTER_RATE_LIMIT})
        else:
            return True
        return False

    def _read_profile(self) -> dict[str, Any] | None:
        """Read and validate the body. Sends the error response and returns None when invalid."""
        raw_length = self.headers.get("Content-Length", "")
        if not (raw_length.isascii() and raw_length.isdigit()):
            self._error(411, "Content-Length is required.")
            return None
        length = int(raw_length)
        if length <= 0 or length > MAX_BODY:
            self._error(413, "Request body is empty or too large.")
            return None
        try:
            return parse_profile(json.loads(self.rfile.read(length).decode("utf-8")))
        except ProfileError as err:  # before ValueError, which it subclasses
            self._error(400, str(err))
        except (ValueError, RecursionError):  # bad JSON or encoding, a 4300+ digit integer, absurd nesting
            self._error(400, "Send valid JSON.")
        return None

    # --- everything else ---------------------------------------------------------------
    def _not_allowed(self) -> None:
        self._error(405, "Method not allowed.", {"Allow": "GET, HEAD, POST"})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _not_allowed


def make_handler(app: App) -> type[Handler]:
    """A Handler subclass bound to one App instance."""
    return type("BoundHandler", (Handler,), {"app": app})


def create_server(
    settings: Settings | None = None, client: PlanModel | None = None, public: Path = PUBLIC
) -> ThreadingHTTPServer:
    """Build the server. With no `client`, one is created from `settings` if an API key is set."""
    settings = settings or Settings()
    if client is None:
        client = client_from_settings(settings)
    server = ThreadingHTTPServer((settings.host, settings.port), make_handler(App(settings, client, public)))
    server.daemon_threads = True
    server.request_queue_size = 64
    return server
