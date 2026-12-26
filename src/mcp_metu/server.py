"""FastMCP server exposing ODTUClass tools for Cursor, Claude, and Antigravity."""

from __future__ import annotations

import time
from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_metu.config import get_settings
from mcp_metu.file_reader import extract_text_from_file
from mcp_metu.moodle_client import ODTUClassClient, ODTUClassError
from mcp_metu.state import diff_snapshots, load_snapshot, save_snapshot

mcp = FastMCP(
    "mcp-metu",
    instructions=(
        "MCP server for METU (ODTÜ) ODTUClass. Use these tools to inspect enrolled courses, "
        "course materials, assignments, submission statuses, grades, announcements, forums, "
        "quizzes, upcoming deadlines, and downloaded lecture files."
    ),
)

_client: ODTUClassClient | None = None


def get_client() -> ODTUClassClient:
    """Return a lazily initialized shared ODTUClassClient instance."""
    global _client
    if _client is None:
        _client = ODTUClassClient()
    return _client


def set_client(client: ODTUClassClient | None) -> None:
    """Override the shared client (used in tests)."""
    global _client
    _client = client


def _resolve_course_ids(client: ODTUClassClient, course: str | None) -> list[int] | None:
    if not course:
        return None
    resolved = client.resolve_course(course)
    return [int(resolved["id"])]


@mcp.tool()
def odtuclass_status() -> dict[str, Any]:
    """Check ODTUClass connectivity and return the authenticated student's site info."""
    client = get_client()
    info = client.get_site_info()
    return {
        "connected": True,
        "base_url": client.base_url,
        "sitename": info.get("sitename"),
        "moodle_release": info.get("release"),
        "userid": info.get("userid"),
        "username": info.get("username"),
        "fullname": info.get("fullname"),
    }


@mcp.tool()
def list_courses() -> list[dict[str, Any]]:
    """List all courses the student is currently enrolled in on ODTUClass."""
    return get_client().get_courses()


@mcp.tool()
def get_course_contents(course: str) -> dict[str, Any]:
    """Get all weekly sections, modules, and downloadable files for a course.

    Args:
        course: Course ID, shortname (e.g. 'EEE201'), or partial course name.
    """
    client = get_client()
    resolved = client.resolve_course(course)
    sections = client.get_course_contents(int(resolved["id"]))
    return {
        "course": resolved,
        "sections": sections,
    }


@mcp.tool()
def list_assignments(course: str | None = None, include_past: bool = False) -> list[dict[str, Any]]:
    """List assignments across all courses or a specific course, sorted by due date.

    Args:
        course: Optional course ID, shortname, or partial name to filter by.
        include_past: If False (default), only returns upcoming or undated assignments.
    """
    client = get_client()
    course_ids = _resolve_course_ids(client, course)
    assignments = client.get_assignments(course_ids=course_ids)
    if not include_past:
        now = int(time.time())
        assignments = [
            a for a in assignments if a["duedate_ts"] == 0 or a["duedate_ts"] >= now - 86400
        ]
    return assignments


@mcp.tool()
def get_assignment_status(assign_id: int) -> dict[str, Any]:
    """Check submission status (submitted/draft/new), grade, and feedback for an assignment.

    Args:
        assign_id: Numeric assignment ID from `list_assignments`.
    """
    return get_client().get_assignment_submission_status(assign_id)


@mcp.tool()
def get_grades(course: str | None = None) -> dict[str, Any]:
    """Get course grades overview, or detailed gradebook items for a specific course.

    Args:
        course: Optional course ID, shortname, or partial name. Omit for all courses overview.
    """
    client = get_client()
    if course:
        resolved = client.resolve_course(course)
        return {
            "course": resolved,
            "items": client.get_course_grades(int(resolved["id"])),
        }
    return {
        "overview": client.get_grades_overview(),
    }


@mcp.tool()
def list_announcements(
    course: str | None = None, limit_per_course: int = 5
) -> list[dict[str, Any]]:
    """List recent course announcements from ODTUClass news forums.

    Args:
        course: Optional course ID, shortname, or partial name.
        limit_per_course: Maximum announcements to fetch per course (default 5).
    """
    client = get_client()
    course_ids = _resolve_course_ids(client, course)
    return client.get_announcements(
        course_ids=course_ids,
        limit_per_course=max(1, min(limit_per_course, 20)),
    )


@mcp.tool()
def list_forums(course: str | None = None) -> list[dict[str, Any]]:
    """List forums in a course (or across all enrolled courses)."""
    client = get_client()
    course_ids = _resolve_course_ids(client, course)
    return client.get_forums(course_ids=course_ids)


@mcp.tool()
def get_forum_discussions(forum_id: int, limit: int = 15) -> list[dict[str, Any]]:
    """List recent discussions in a specific ODTUClass forum."""
    return get_client().get_forum_discussions(forum_id, limit=limit)


@mcp.tool()
def get_discussion_posts(discussion_id: int) -> list[dict[str, Any]]:
    """Read all posts and replies inside a specific forum discussion."""
    return get_client().get_discussion_posts(discussion_id)


@mcp.tool()
def list_quizzes(course: str | None = None) -> list[dict[str, Any]]:
    """List quizzes and their open/close times for a course or all courses."""
    client = get_client()
    course_ids = _resolve_course_ids(client, course)
    return client.get_quizzes(course_ids=course_ids)


@mcp.tool()
def get_upcoming_events(days: int = 14) -> list[dict[str, Any]]:
    """Get upcoming ODTUClass calendar action events within the next N days."""
    return get_client().get_upcoming_events(days=days)


@mcp.tool()
def download_and_read_file(
    file_url: str,
    course_id: int | None = None,
    filename: str | None = None,
    extract_text: bool = True,
) -> dict[str, Any]:
    """Download a course file from ODTUClass and optionally extract its text content.

    Supports PDF, DOCX, HTML, and plain-text/code files. Only downloads from *.metu.edu.tr.

    Args:
        file_url: Moodle pluginfile.php URL returned by `get_course_contents` or `list_assignments`.
        course_id: Optional course ID to organize downloads.
        filename: Optional local filename override.
        extract_text: If True (default), extracts readable text for summarization/analysis.
    """
    client = get_client()
    path = client.download_file(file_url, course_id=course_id, filename=filename)
    if not extract_text:
        return {"downloaded": True, "path": str(path)}
    extracted = extract_text_from_file(path)
    return {"downloaded": True, **extracted}


@mcp.tool()
def get_week_overview(days: int = 7) -> dict[str, Any]:
    """Single-call overview of everything due in the next N days: assignments (with submission status), quizzes, and calendar events."""
    client = get_client()
    now = int(time.time())
    horizon = now + max(1, days) * 86400

    upcoming_assignments: list[dict[str, Any]] = []
    for a in client.get_assignments():
        due = a["duedate_ts"]
        if now - 3600 <= due <= horizon:
            try:
                status = client.get_assignment_submission_status(int(a["id"]))
                a = {**a, "submission_status": status["submission_status"]}
            except ODTUClassError:
                a = {**a, "submission_status": "unknown"}
            upcoming_assignments.append(a)

    upcoming_quizzes = [
        q for q in client.get_quizzes() if now - 3600 <= q["timeclose_ts"] <= horizon
    ]
    events = client.get_upcoming_events(days=days)

    return {
        "window_days": days,
        "upcoming_assignments": upcoming_assignments,
        "upcoming_quizzes": upcoming_quizzes,
        "calendar_events": events,
    }


@mcp.tool()
def get_digest() -> dict[str, Any]:
    """Single-call 'what changed since last check?' comparing assignments, announcements, and grades against the last local snapshot."""
    client = get_client()
    settings = get_settings(base_url_override=client.base_url)

    assignments = client.get_assignments()
    announcements = client.get_announcements(limit_per_course=5)
    grades = client.get_grades_overview()

    current = {
        "assignments": assignments,
        "announcements": announcements,
        "grades": grades,
    }
    previous = load_snapshot(settings.state_file)
    diff = diff_snapshots(previous, current)
    save_snapshot(settings.state_file, current)
    return diff


def run_server() -> None:
    """Start the FastMCP stdio server."""
    mcp.run()
