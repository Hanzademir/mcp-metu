"""Strict HTTPS/host validation and polite rate limiting for metu.edu.tr requests."""

from __future__ import annotations

import os
import threading
import time
from urllib.parse import urlsplit


class SecurityError(ValueError):
    """Raised when a URL violates the METU host or HTTPS policy."""


class RateLimiter:
    """Thread-safe minimum-interval rate limiter to avoid overloading METU servers."""

    def __init__(self, requests_per_second: float | None = None) -> None:
        if requests_per_second is None:
            raw = os.environ.get("METU_MCP_RATE_LIMIT", "4.0").strip()
            try:
                rps = float(raw)
            except ValueError:
                rps = 4.0
        else:
            rps = float(requests_per_second)
        self._min_interval = (1.0 / rps) if rps > 0 else 0.0
        self._lock = threading.Lock()
        self._last_ts = 0.0

    @property
    def min_interval(self) -> float:
        return self._min_interval

    def wait(self) -> None:
        """Sleep briefly if needed to respect the configured requests-per-second cap."""
        if self._min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            remaining = self._min_interval - (now - self._last_ts)
            if remaining > 0:
                time.sleep(remaining)
            self._last_ts = time.monotonic()


_SHARED_LIMITER = RateLimiter()


def wait_for_rate_limit() -> None:
    """Wait on the shared METU request rate limiter."""
    _SHARED_LIMITER.wait()


def validate_metu_url(url: str, *, allowed_suffix: str = ".metu.edu.tr") -> str:
    """Validate that a URL uses HTTPS and belongs to the METU domain."""
    parsed = urlsplit(url.strip())
    if parsed.scheme != "https":
        raise SecurityError(f"Only HTTPS URLs are allowed, got scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if not host or (host != "metu.edu.tr" and not host.endswith(allowed_suffix)):
        raise SecurityError(
            f"Refusing to send METU credentials or tokens to non-METU host: {host!r}"
        )
    return url.strip()


def normalize_odtuclass_url(url: str) -> str:
    """Validate and normalize an ODTUClass base URL (scheme + host only)."""
    cleaned = validate_metu_url(url)
    parsed = urlsplit(cleaned)
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
