"""Secure credential storage using the OS keychain with env-var fallback."""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass

import keyring
from keyring.errors import KeyringError

KEYRING_SERVICE = "mcp-metu"
_KEY_USERNAME = "odtuclass_username"
_KEY_PASSWORD = "odtuclass_password"
_KEY_TOKEN = "odtuclass_token"
_KEY_BASE_URL = "odtuclass_base_url"


@dataclass(frozen=True)
class Credentials:
    username: str | None = None
    password: str | None = None
    token: str | None = None
    base_url: str | None = None

    @property
    def has_login(self) -> bool:
        return bool(self.username and self.password)

    @property
    def has_any_auth(self) -> bool:
        return bool(self.token or self.has_login)


def normalize_metu_username(raw: str) -> str:
    """Strip @metu.edu.tr suffix if provided; ODTUClass expects the plain username (e.g. e123456)."""
    return raw.strip().split("@", 1)[0].strip()


def _safe_get(key: str) -> str | None:
    try:
        val = keyring.get_password(KEYRING_SERVICE, key)
        return val.strip() if val and val.strip() else None
    except KeyringError:
        return None


def _safe_set(key: str, value: str | None) -> None:
    if value is None or not value.strip():
        with contextlib.suppress(KeyringError):
            keyring.delete_password(KEYRING_SERVICE, key)
    else:
        keyring.set_password(KEYRING_SERVICE, key, value.strip())


def load_credentials() -> Credentials:
    """Load credentials from environment variables first, then OS keyring."""
    env_user = os.environ.get("METU_USERNAME")
    env_pass = os.environ.get("METU_PASSWORD")
    env_token = os.environ.get("METU_ODTUCLASS_TOKEN")
    env_url = os.environ.get("METU_ODTUCLASS_URL")

    username = env_user.strip() if env_user and env_user.strip() else _safe_get(_KEY_USERNAME)
    password = env_pass.strip() if env_pass and env_pass.strip() else _safe_get(_KEY_PASSWORD)
    token = env_token.strip() if env_token and env_token.strip() else _safe_get(_KEY_TOKEN)
    base_url = env_url.strip() if env_url and env_url.strip() else _safe_get(_KEY_BASE_URL)

    if username:
        username = normalize_metu_username(username)

    return Credentials(
        username=username,
        password=password,
        token=token,
        base_url=base_url,
    )


def save_credentials(
    *,
    username: str | None = None,
    password: str | None = None,
    token: str | None = None,
    base_url: str | None = None,
) -> None:
    """Save provided credentials to the OS keyring."""
    if username is not None:
        _safe_set(_KEY_USERNAME, normalize_metu_username(username))
    if password is not None:
        _safe_set(_KEY_PASSWORD, password)
    if token is not None:
        _safe_set(_KEY_TOKEN, token)
    if base_url is not None:
        _safe_set(_KEY_BASE_URL, base_url.rstrip("/"))


def save_token(token: str) -> None:
    """Cache an ODTUClass Moodle web service token in the OS keyring."""
    with contextlib.suppress(KeyringError):
        _safe_set(_KEY_TOKEN, token)


def clear_credentials() -> None:
    """Remove all stored mcp-metu credentials from the OS keyring."""
    for key in (_KEY_USERNAME, _KEY_PASSWORD, _KEY_TOKEN, _KEY_BASE_URL):
        with contextlib.suppress(KeyringError):
            keyring.delete_password(KEYRING_SERVICE, key)
