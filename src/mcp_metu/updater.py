"""Self-update helper (`metu-mcp update`) and GitHub latest-version check."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

import httpx

from mcp_metu import __version__

GITHUB_PYPROJECT_URL = "https://raw.githubusercontent.com/Hanzademir/mcp-metu/main/pyproject.toml"
_VERSION_RE = re.compile(r'^\s*version\s*=\s*"([^"]+)"', re.MULTILINE)


def _parse_semver(ver: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", ver)
    return tuple(int(n) for n in nums) if nums else (0,)


def check_latest_version(
    *,
    current_version: str = __version__,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Check GitHub main branch pyproject.toml for a newer metu-mcp release (non-blocking)."""
    client = http_client or httpx.Client(timeout=4.0, follow_redirects=True)
    owns = http_client is None
    try:
        resp = client.get(GITHUB_PYPROJECT_URL)
        resp.raise_for_status()
        m = _VERSION_RE.search(resp.text)
        latest = m.group(1).strip() if m else current_version
        has_update = _parse_semver(latest) > _parse_semver(current_version)
        return {
            "current_version": current_version,
            "latest_version": latest,
            "update_available": has_update,
            "update_command": "uv run metu-mcp update",
            "note": (
                f"Yeni sürüm mevcut: v{latest} (sizdeki: v{current_version}). "
                "Şifre ve kampüs ayarlarınız silinmeden güncellemek için `uv run metu-mcp update` çalıştırın."
                if has_update
                else f"Güncelsiniz (v{current_version})."
            ),
        }
    except Exception as exc:
        return {
            "current_version": current_version,
            "latest_version": None,
            "update_available": False,
            "update_command": "uv run metu-mcp update",
            "error": str(exc),
        }
    finally:
        if owns:
            client.close()


def _find_repo_root() -> Path | None:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists() and (parent / "pyproject.toml").exists():
            return parent
    return None


def run_self_update(*, repo_root: Path | None = None) -> dict[str, Any]:
    """Update a git-cloned metu-mcp installation via `git pull --ff-only` and `uv sync`."""
    root = repo_root or _find_repo_root()
    if not root:
        return {
            "updated": False,
            "error": (
                "Git deposu bulunamadı. Eğer `uv tool` ile kurduysanız "
                "`uv tool upgrade metu-mcp` komutunu kullanın."
            ),
        }

    pull = subprocess.run(
        ["git", "pull", "--ff-only"],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    if pull.returncode != 0:
        return {
            "updated": False,
            "repo_root": str(root),
            "error": (pull.stderr or pull.stdout).strip(),
        }

    sync = subprocess.run(
        ["uv", "sync"],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    if sync.returncode != 0:
        return {
            "updated": False,
            "repo_root": str(root),
            "error": (sync.stderr or sync.stdout).strip(),
        }

    new_ver = __version__
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        m = _VERSION_RE.search(pyproject.read_text(encoding="utf-8"))
        if m:
            new_ver = m.group(1)

    return {
        "updated": True,
        "repo_root": str(root),
        "previous_version": __version__,
        "current_version": new_ver,
        "git_output": pull.stdout.strip(),
        "next_step": "Değişikliklerin etkinleşmesi için Cursor, Claude veya Antigravity uygulamanızı yeniden başlatın.",
    }
