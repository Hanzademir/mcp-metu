"""Strict HTTPS and host validation to keep METU credentials scoped to metu.edu.tr."""

from __future__ import annotations

from urllib.parse import urlsplit


class SecurityError(ValueError):
    """Raised when a URL violates the METU host or HTTPS policy."""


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
