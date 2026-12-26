"""Shared pytest fixtures preventing tests from touching the real OS keyring."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_keyring(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Prevent unit tests from reading or writing the real OS credential store or local profile."""
    monkeypatch.setattr("mcp_metu.moodle_client.save_token", lambda _token: None)
    monkeypatch.setattr("mcp_metu.credentials._safe_get", lambda _key: None)
    monkeypatch.setattr("mcp_metu.credentials._safe_set", lambda _key, _val: None)
    monkeypatch.setenv("MCP_METU_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("METU_MCP_CAMPUS", raising=False)
    monkeypatch.delenv("MCP_METU_CAMPUS", raising=False)
