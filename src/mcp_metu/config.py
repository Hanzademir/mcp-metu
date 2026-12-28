"""Configuration and local paths for mcp-metu."""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ODTUCLASS_URL = "https://odtuclass2026f.metu.edu.tr"
DEFAULT_TIMEOUT_SECONDS = 25.0
MAX_DOWNLOAD_BYTES = 40 * 1024 * 1024  # 40 MB
MAX_EXTRACTED_CHARS = 30_000


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


@dataclass(frozen=True)
class Settings:
    odtuclass_url: str
    data_dir: Path
    downloads_dir: Path
    state_file: Path
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_download_bytes: int = MAX_DOWNLOAD_BYTES
    odtuclass_writes_enabled: bool = True
    mail_writes_enabled: bool = True
    intranet_writes_enabled: bool = True


def get_settings(base_url_override: str | None = None) -> Settings:
    """Resolve runtime settings from environment variables and defaults."""
    raw_url = (
        (base_url_override or os.environ.get("METU_ODTUCLASS_URL") or DEFAULT_ODTUCLASS_URL)
        .strip()
        .rstrip("/")
    )

    data_root = Path(
        os.environ.get("MCP_METU_DATA_DIR") or (Path.home() / ".mcp-metu")
    ).expanduser()

    downloads_dir = data_root / "downloads"
    state_file = data_root / "state.json"

    timeout = DEFAULT_TIMEOUT_SECONDS
    if env_timeout := os.environ.get("MCP_METU_TIMEOUT"):
        with contextlib.suppress(ValueError):
            timeout = max(5.0, float(env_timeout))

    return Settings(
        odtuclass_url=raw_url,
        data_dir=data_root,
        downloads_dir=downloads_dir,
        state_file=state_file,
        timeout_seconds=timeout,
        odtuclass_writes_enabled=_env_flag("MCP_METU_ODTUCLASS_WRITES", True),
        mail_writes_enabled=_env_flag("MCP_METU_MAIL_WRITES", True),
        intranet_writes_enabled=_env_flag("MCP_METU_INTRANET_WRITES", True),
    )
