"""Model access: a small client for the Anthropic Messages API, using only the standard library."""

from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

from .config import DEFAULT_API_URL, DEFAULT_MODEL, Settings

API_VERSION = "2023-06-01"
MAX_RESPONSE_BYTES = 1_000_000
RETRY_STATUSES = frozenset({500, 502, 503, 504, 529})
ATTEMPTS = 2  # one try plus one retry


class LLMError(RuntimeError):
    """Upstream failure. The message is safe to show to the user."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so the API key is only ever sent to the configured address."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class PlanModel(Protocol):
    """Anything that can turn a prompt into reply text. Tests supply fakes."""

    @property
    def name(self) -> str: ...

    def complete(self, prompt: str) -> str: ...


def _parse_object(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):  # not JSON, a 4300+ digit integer, or absurd nesting
        return None
    return value if isinstance(value, dict) else None


def extract_json(text: str) -> dict[str, Any]:
    """Parse a JSON object from a reply, tolerating a code fence or stray prose."""
    text = text.strip()
    found = _parse_object(text)
    if found is None and "{" in text and "}" in text:
        found = _parse_object(text[text.find("{") : text.rfind("}") + 1])
    if found is None:
        raise LLMError("The model reply was not valid JSON. Try again.")
    return found


class AnthropicClient:
    """Calls the Messages API. The key is held privately and only ever sent as a header."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        url: str = DEFAULT_API_URL,
        *,
        timeout: float = 90.0,
        max_tokens: int = 4096,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise ValueError("An API key is required.")
        self._key = api_key
        self._model = model
        self._url = url
        self._timeout = timeout
        self._max_tokens = max_tokens
        self._sleep = sleep

    def __repr__(self) -> str:
        return f"AnthropicClient(model={self._model!r})"

    @property
    def name(self) -> str:
        return self._model

    def complete(self, prompt: str) -> str:
        body = json.dumps({
            "model": self._model,
            "max_tokens": self._max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        return self._reply_text(self._send_with_retry(body))

    def _send_with_retry(self, body: bytes) -> dict[str, Any]:
        for attempt in range(1, ATTEMPTS + 1):
            last_try = attempt == ATTEMPTS
            try:
                return self._send(body)
            except urllib.error.HTTPError as err:
                if err.code in RETRY_STATUSES and not last_try:
                    self._sleep(1.0 + random.random())
                    continue
                raise LLMError(self._http_message(err.code)) from err
            except (urllib.error.URLError, TimeoutError, OSError) as err:
                if last_try:
                    raise LLMError("Could not reach the model service.") from err
                self._sleep(1.0 + random.random())
            except (ValueError, RecursionError) as err:
                raise LLMError("The model service sent an unreadable reply.") from err
        raise LLMError("Could not reach the model service.")  # pragma: no cover

    def _send(self, body: bytes) -> dict[str, Any]:
        headers = {"content-type": "application/json", "x-api-key": self._key, "anthropic-version": API_VERSION}
        request = urllib.request.Request(self._url, data=body, method="POST", headers=headers)
        with _OPENER.open(request, timeout=self._timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise LLMError("The model reply was too large.")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise LLMError("The model service sent an unexpected reply.")
        return data

    @staticmethod
    def _http_message(status: int) -> str:
        if status in (401, 403):
            return "The API key was rejected. Check ANTHROPIC_API_KEY."
        if status == 429:
            return "The model is rate limited right now. Try again shortly."
        return f"The model service returned an error ({status})."

    @staticmethod
    def _reply_text(data: dict[str, Any]) -> str:
        blocks = data.get("content", [])
        parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        text = "".join(p for p in parts if isinstance(p, str)).strip()
        if not text:
            raise LLMError("The model returned an empty reply.")
        return text


def client_from_settings(settings: Settings) -> AnthropicClient | None:
    """A live client when a key is configured, otherwise None (demo mode)."""
    if not settings.api_key:
        return None
    return AnthropicClient(settings.api_key, settings.model, settings.api_url)
