"""Server settings, read once from the environment and validated."""

from __future__ import annotations

import os
from urllib.parse import urlparse
from collections.abc import Mapping
from dataclasses import dataclass, field

DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_API_URL = "https://api.anthropic.com/v1/messages"


class ConfigError(ValueError):
    """An environment variable has an unusable value."""


def _api_url(raw: str) -> str:
    """The model endpoint. Must be https, or http to this machine only, so the key never travels in clear text."""
    url = raw.strip()
    if not url:
        return DEFAULT_API_URL
    parts = urlparse(url)
    local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise ConfigError("AIRWISE_API_URL must start with https:// (http:// is allowed for localhost only)")
    if not parts.hostname:
        raise ConfigError("AIRWISE_API_URL has no host name")
    return url


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as err:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from err
    if not low <= value <= high:
        raise ConfigError(f"{name} must be between {low} and {high}, got {value}")
    return value


def _flag(env: Mapping[str, str], name: str) -> bool:
    return env.get(name, "").strip().lower() in ("1", "true", "yes")


def _origins(raw: str) -> frozenset[str]:
    return frozenset(o.strip().rstrip("/") for o in raw.split(",") if o.strip())


@dataclass(frozen=True)
class Settings:
    """Everything the server needs. Built from the environment, or directly in tests."""

    host: str = "127.0.0.1"
    port: int = 8000
    rate_per_minute: int = 10
    max_concurrent: int = 4
    cache_ttl: int = 600  # seconds a generated plan is reused for an identical profile
    cache_size: int = 256
    trust_proxy: bool = False  # take the client address from the last X-Forwarded-For entry
    allowed_origins: frozenset[str] = field(default_factory=frozenset)
    api_key: str = field(default="", repr=False)  # never printed or logged
    model: str = DEFAULT_MODEL
    api_url: str = DEFAULT_API_URL

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Read settings from ``env`` (default: the process environment), validating every value."""
        env = os.environ if env is None else env
        return cls(
            host=env.get("HOST", "").strip() or "127.0.0.1",
            port=_int(env, "PORT", 8000, 0, 65535),
            rate_per_minute=_int(env, "AIRWISE_RATE_PER_MIN", 10, 1, 10_000),
            max_concurrent=_int(env, "AIRWISE_MAX_CONCURRENT", 4, 1, 256),
            cache_ttl=_int(env, "AIRWISE_CACHE_TTL", 600, 0, 86_400),
            trust_proxy=_flag(env, "AIRWISE_TRUST_PROXY"),
            allowed_origins=_origins(env.get("AIRWISE_ALLOWED_ORIGINS", "")),
            api_key=env.get("ANTHROPIC_API_KEY", "").strip(),
            model=env.get("AIRWISE_MODEL", "").strip() or DEFAULT_MODEL,
            api_url=_api_url(env.get("AIRWISE_API_URL", "")),
        )
