"""Static file serving: allow-list, in-memory cache, gzip and ETag."""

from __future__ import annotations

import gzip
import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
}
COMPRESSIBLE = {".html", ".css", ".js", ".json", ".svg", ".txt"}
MIN_GZIP_BYTES = 512


@dataclass(frozen=True)
class Asset:
    body: bytes
    gzipped: bytes | None
    etag: str
    content_type: str


class StaticFiles:
    """Serves files below `root` only. Files are re-read when their mtime changes."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._cache: dict[Path, tuple[int, Asset]] = {}
        self._lock = threading.Lock()

    def resolve(self, url_path: str) -> Path | None:
        rel = url_path.lstrip("/") or "index.html"
        if "\x00" in rel or "\\" in rel:
            return None
        target = (self.root / rel).resolve()
        if self.root not in target.parents:
            return None
        if any(part.startswith(".") for part in target.relative_to(self.root).parts):
            return None
        if target.suffix.lower() not in CONTENT_TYPES or not target.is_file():
            return None
        return target

    def get(self, url_path: str) -> Asset | None:
        """Return the cached (or freshly loaded) asset for a URL path, or None if it is not servable."""
        target = self.resolve(url_path)
        if target is None:
            return None
        try:
            mtime = target.stat().st_mtime_ns
        except OSError:
            return None
        with self._lock:
            hit = self._cache.get(target)
            if hit and hit[0] == mtime:
                return hit[1]
        body = target.read_bytes()
        suffix = target.suffix.lower()
        gz = gzip.compress(body, 6, mtime=0) if suffix in COMPRESSIBLE and len(body) >= MIN_GZIP_BYTES else None
        asset = Asset(body, gz, '"' + hashlib.sha256(body).hexdigest()[:20] + '"', CONTENT_TYPES[suffix])
        with self._lock:
            self._cache[target] = (mtime, asset)
        return asset
