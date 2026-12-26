"""Local snapshot state for tracking ODTUClass changes between digest checks."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def load_snapshot(state_file: Path) -> dict[str, Any]:
    """Load the previously saved ODTUClass snapshot, or return an empty dict."""
    if not state_file.exists():
        return {}
    try:
        return dict(json.loads(state_file.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def save_snapshot(state_file: Path, snapshot: dict[str, Any]) -> None:
    """Persist the latest ODTUClass snapshot to disk."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(tz=UTC).isoformat(),
        **snapshot,
    }
    state_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def diff_snapshots(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compute new assignments, new announcements, and grade changes since last check."""
    if not previous:
        return {
            "first_run": True,
            "previous_check": None,
            "new_assignments": current.get("assignments", []),
            "new_announcements": current.get("announcements", [])[:10],
            "grade_changes": [],
        }

    prev_assign_ids = {a["id"] for a in previous.get("assignments", [])}
    new_assignments = [a for a in current.get("assignments", []) if a["id"] not in prev_assign_ids]

    prev_ann_ids = {a["discussion_id"] for a in previous.get("announcements", [])}
    new_announcements = [
        a for a in current.get("announcements", []) if a["discussion_id"] not in prev_ann_ids
    ]

    prev_grades = {g["course_id"]: g.get("grade") for g in previous.get("grades", [])}
    grade_changes: list[dict[str, Any]] = []
    for g in current.get("grades", []):
        cid = g["course_id"]
        old_val = prev_grades.get(cid)
        new_val = g.get("grade")
        if old_val != new_val and new_val not in (None, "", "-"):
            grade_changes.append(
                {
                    "course_id": cid,
                    "course_shortname": g.get("course_shortname"),
                    "course_fullname": g.get("course_fullname"),
                    "previous_grade": old_val,
                    "new_grade": new_val,
                }
            )

    return {
        "first_run": False,
        "previous_check": previous.get("updated_at"),
        "new_assignments": new_assignments,
        "new_announcements": new_announcements,
        "grade_changes": grade_changes,
    }
