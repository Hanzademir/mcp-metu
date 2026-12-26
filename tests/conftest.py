"""Shared pytest fixtures preventing tests from touching the real OS keyring."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent unit tests from reading or writing the real OS credential store."""
    monkeypatch.setattr("mcp_metu.moodle_client.save_token", lambda _token: None)
    monkeypatch.setattr("mcp_metu.credentials._safe_get", lambda _key: None)
    monkeypatch.setattr("mcp_metu.credentials._safe_set", lambda _key, _val: None)
