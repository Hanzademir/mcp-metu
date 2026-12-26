"""Campus profile management (Ankara vs. Kuzey Kıbrıs Kampüsü / NCC) for pratik-odtu."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from mcp_metu.config import get_settings

Campus = Literal["ankara", "ncc"]
VALID_CAMPUSES: tuple[Campus, ...] = ("ankara", "ncc")

CAMPUS_LABELS: dict[Campus, dict[str, str]] = {
    "ankara": {
        "tr": "ODTÜ Ankara Kampüsü",
        "en": "METU Ankara Campus",
    },
    "ncc": {
        "tr": "ODTÜ Kuzey Kıbrıs Kampüsü (KKK / NCC)",
        "en": "METU Northern Cyprus Campus (NCC)",
    },
}

_CAMPUS_ALIASES: dict[str, Campus] = {
    "ankara": "ankara",
    "ank": "ankara",
    "main": "ankara",
    "merkez": "ankara",
    "1": "ankara",
    "ncc": "ncc",
    "kkk": "ncc",
    "kibris": "ncc",
    "kıbrıs": "ncc",
    "cyprus": "ncc",
    "guzelyurt": "ncc",
    "güzelyurt": "ncc",
    "kalkanli": "ncc",
    "kalkanlı": "ncc",
    "2": "ncc",
}

_TR_TZ = timezone(timedelta(hours=3))


def normalize_campus(raw: str | None) -> Campus:
    """Normalize user input into 'ankara' or 'ncc'."""
    if not raw or not raw.strip():
        raise ValueError("Campus cannot be empty. Choose 'ankara' or 'ncc' (Kıbrıs).")
    key = raw.strip().lower().replace("ı", "i").replace("İ", "i")
    # Handle Turkish 'kıbrıs' -> 'kibris'
    key = (
        key.replace("ğ", "g")
        .replace("ü", "u")
        .replace("ş", "s")
        .replace("ö", "o")
        .replace("ç", "c")
    )
    if key in _CAMPUS_ALIASES:
        return _CAMPUS_ALIASES[key]
    raise ValueError(f"Unknown campus {raw!r}. Use 'ankara' or 'ncc' (Kıbrıs / KKK).")


def _profile_path(data_dir: Path | None = None) -> Path:
    root = data_dir or get_settings().data_dir
    return root / "profile.json"


def load_profile(*, data_dir: Path | None = None) -> dict[str, Any]:
    """Load the saved local student profile (campus preference, etc.)."""
    path = _profile_path(data_dir)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return dict(data) if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def save_campus(campus: str, *, data_dir: Path | None = None) -> dict[str, Any]:
    """Persist the student's default campus ('ankara' or 'ncc') locally."""
    norm = normalize_campus(campus)
    path = _profile_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = load_profile(data_dir=data_dir)
    profile["campus"] = norm
    profile["updated_at"] = datetime.now(tz=_TR_TZ).isoformat(timespec="seconds")
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "campus": norm,
        "label_tr": CAMPUS_LABELS[norm]["tr"],
        "label_en": CAMPUS_LABELS[norm]["en"],
        "profile_path": str(path),
    }


def resolve_campus(
    override: str | None = None,
    *,
    data_dir: Path | None = None,
) -> Campus:
    """Resolve effective campus: explicit override > env var > saved profile > 'ankara'."""
    if override and override.strip():
        return normalize_campus(override)
    env_val = os.environ.get("METU_MCP_CAMPUS") or os.environ.get("MCP_METU_CAMPUS")
    if env_val and env_val.strip():
        return normalize_campus(env_val)
    saved = load_profile(data_dir=data_dir).get("campus")
    if isinstance(saved, str) and saved.strip():
        return normalize_campus(saved)
    return "ankara"


def get_campus_profile(*, data_dir: Path | None = None) -> dict[str, Any]:
    """Return the active campus profile and whether the user explicitly configured it."""
    saved = load_profile(data_dir=data_dir)
    env_val = os.environ.get("METU_MCP_CAMPUS") or os.environ.get("MCP_METU_CAMPUS")
    campus = resolve_campus(data_dir=data_dir)
    configured = bool(saved.get("campus") or env_val)
    return {
        "campus": campus,
        "label_tr": CAMPUS_LABELS[campus]["tr"],
        "label_en": CAMPUS_LABELS[campus]["en"],
        "configured": configured,
        "source": "env" if env_val else ("profile" if saved.get("campus") else "default"),
        "available_campuses": ["ankara", "ncc"],
    }


def freshness_meta(source_url: str, *, campus: Campus, note: str | None = None) -> dict[str, Any]:
    """Build standard source-attribution and freshness metadata for public campus tools."""
    checked = datetime.now(tz=_TR_TZ).strftime("%Y-%m-%d %H:%M (TRT/UTC+3)")
    meta: dict[str, Any] = {
        "campus": campus,
        "campus_label": CAMPUS_LABELS[campus]["tr"],
        "source_url": source_url,
        "checked_at": checked,
        "attribution": f"Kaynak: {source_url} · son kontrol {checked}",
        "disclaimer": (
            "Resmi olmayan öğrenci aracıdır (metu-mcp). Kritik tarih ve kuralları "
            "kaynak bağlantısından teyit edin."
        ),
    }
    if note:
        meta["note"] = note
    return meta
