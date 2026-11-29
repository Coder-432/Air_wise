"""Pure helpers for request security decisions. No I/O, so they are easy to test."""

from __future__ import annotations

from collections.abc import Collection
from urllib.parse import urlparse

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), interest-cohort=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
HSTS = "max-age=31536000; includeSubDomains"
MAX_CLIENT_KEY = 64


def is_same_origin(origin: str | None, sec_fetch_site: str | None, host: str, allowed: Collection[str]) -> bool:
    """Browsers label cross-site requests with Origin and Sec-Fetch-Site. Refuse those.

    Requests without either header (curl, server to server) are allowed: they are
    not a browser being steered by another site.
    """
    if sec_fetch_site is not None and sec_fetch_site not in ("same-origin", "none"):
        return False
    if origin is None:
        return True
    origin = origin.rstrip("/")
    if origin in allowed:
        return True
    parsed = urlparse(origin)
    return bool(host) and parsed.scheme in ("http", "https") and parsed.netloc == host


def accepts_gzip(header: str) -> bool:
    """True if an Accept-Encoding header allows gzip (q=0 means refused)."""
    for part in header.split(","):
        name, _, params = part.strip().partition(";")
        if name.strip().lower() not in ("gzip", "x-gzip"):
            continue
        quality = 1.0
        for param in params.split(";"):
            key, _, value = param.strip().partition("=")
            if key.strip().lower() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        return quality > 0
    return False


def client_key(peer: str, forwarded_for: str, trust_proxy: bool) -> str:
    """The identity used for rate limiting. X-Forwarded-For counts only behind a trusted proxy."""
    if trust_proxy:
        last = forwarded_for.split(",")[-1].strip()
        if last:
            return last[:MAX_CLIENT_KEY]
    return peer
