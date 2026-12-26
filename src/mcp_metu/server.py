"""FastMCP server exposing ODTUClass tools for Cursor, Claude, and Antigravity."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_metu.academic_calendar import AcademicCalendarClient
from mcp_metu.cafeteria import CafeteriaClient
from mcp_metu.cet_client import MetuCetClient, extract_course_codes
from mcp_metu.config import get_settings
from mcp_metu.file_reader import extract_text_from_file
from mcp_metu.mail_client import MetuMailClient, MetuMailError, resolve_mail_footer
from mcp_metu.moodle_client import ODTUClassClient, ODTUClassError
from mcp_metu.state import diff_snapshots, load_snapshot, save_snapshot
from mcp_metu.study_template import STUDY_WORKBOOK_STYLE_GUIDE, build_study_workbook_prompt

mcp = FastMCP(
    "mcp-metu",
    instructions=(
        "MCP server for METU (ODTÜ) ODTUClass, Academic Calendar, METU Mail, Cafeteria, "
        "and METU NCC CET. Use these tools to inspect courses, materials, assignments, grades, "
        "announcements, exams, emails, and campus menus. Whenever the user asks to generate "
        "course study guides, exam prep sheets, or problem workbooks, read the "
        "`metu://templates/study-workbook-style` resource (or use the `course_study_workbook` "
        "prompt) and follow its unslopped A4 workbook layout strictly."
    ),
)

_client: ODTUClassClient | None = None
_calendar_client: AcademicCalendarClient | None = None
_mail_client: MetuMailClient | None = None
_cafeteria_client: CafeteriaClient | None = None
_cet_client: MetuCetClient | None = None


def get_cet_client() -> MetuCetClient:
    """Return a lazily initialized shared MetuCetClient instance."""
    global _cet_client
    if _cet_client is None:
        _cet_client = MetuCetClient()
    return _cet_client


def set_cet_client(client: MetuCetClient | None) -> None:
    """Override the shared METU NCC CET client (used in tests)."""
    global _cet_client
    _cet_client = client


def get_cafeteria_client() -> CafeteriaClient:
    """Return a lazily initialized shared CafeteriaClient instance."""
    global _cafeteria_client
    if _cafeteria_client is None:
        _cafeteria_client = CafeteriaClient()
    return _cafeteria_client


def set_cafeteria_client(client: CafeteriaClient | None) -> None:
    """Override the shared METU cafeteria client (used in tests)."""
    global _cafeteria_client
    _cafeteria_client = client


def get_mail_client() -> MetuMailClient:
    """Return a lazily initialized shared MetuMailClient instance."""
    global _mail_client
    if _mail_client is None:
        _mail_client = MetuMailClient()
    return _mail_client


def set_mail_client(client: MetuMailClient | None) -> None:
    """Override the shared METU mail client (used in tests)."""
    global _mail_client
    _mail_client = client


def get_calendar_client() -> AcademicCalendarClient:
    """Return a lazily initialized shared AcademicCalendarClient instance."""
    global _calendar_client
    if _calendar_client is None:
        _calendar_client = AcademicCalendarClient()
    return _calendar_client


def set_calendar_client(client: AcademicCalendarClient | None) -> None:
    """Override the shared academic calendar client (used in tests)."""
    global _calendar_client
    _calendar_client = client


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


def _require_odtuclass_writes() -> None:
    if not get_settings().odtuclass_writes_enabled:
        raise ODTUClassError("ODTUClass write tools are disabled (MCP_METU_ODTUCLASS_WRITES=0).")


@mcp.tool()
def submit_assignment(
    assign_id: int,
    file_path: str | None = None,
    online_text: str | None = None,
    submit_for_grading: bool = False,
    confirm: bool = False,
) -> dict[str, Any]:
    """Upload a file and/or online text to an ODTUClass assignment.

    Safety: defaults to dry-run (`confirm=False`) and draft mode (`submit_for_grading=False`).
    Always show the preview to the user and ask for confirmation before calling with `confirm=True`.

    Args:
        assign_id: Numeric assignment ID from `list_assignments`.
        file_path: Optional local file path to upload.
        online_text: Optional online text submission content.
        submit_for_grading: If True, finalizes submission for grading. Keep False to save as draft.
        confirm: Must be True to execute the upload/submission.
    """
    _require_odtuclass_writes()
    resolved_path = Path(file_path).expanduser() if file_path else None
    if resolved_path is None and not online_text:
        raise ODTUClassError("Provide at least file_path or online_text.")
    if resolved_path is not None and not resolved_path.is_file():
        raise ODTUClassError(f"File not found: {resolved_path}")

    preview = {
        "assign_id": assign_id,
        "file_path": str(resolved_path) if resolved_path else None,
        "file_size_bytes": resolved_path.stat().st_size if resolved_path else None,
        "online_text_preview": (online_text[:200] + "...")
        if online_text and len(online_text) > 200
        else online_text,
        "submit_for_grading": submit_for_grading,
    }
    if not confirm:
        return {
            "dry_run": True,
            "action": "submit_assignment",
            "preview": preview,
            "instruction": "Show this preview to the user and ask for confirmation before calling again with confirm=True.",
        }

    result = get_client().save_assignment_submission(
        assign_id,
        file_path=resolved_path,
        online_text=online_text,
        submit_for_grading=submit_for_grading,
    )
    return {"dry_run": False, "executed": True, **result}


@mcp.tool()
def reply_to_forum_post(
    post_id: int,
    subject: str,
    message: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """Reply to an ODTUClass forum post (dry-run unless confirm=True)."""
    _require_odtuclass_writes()
    preview = {"post_id": post_id, "subject": subject, "message": message}
    if not confirm:
        return {
            "dry_run": True,
            "action": "reply_to_forum_post",
            "preview": preview,
            "instruction": "Show this preview to the user and ask for confirmation before calling again with confirm=True.",
        }
    result = get_client().reply_to_forum_post(post_id, subject, message)
    return {"dry_run": False, "executed": True, **result}


@mcp.tool()
def create_forum_discussion(
    forum_id: int,
    subject: str,
    message: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """Create a new discussion thread in an ODTUClass forum (dry-run unless confirm=True)."""
    _require_odtuclass_writes()
    preview = {"forum_id": forum_id, "subject": subject, "message": message}
    if not confirm:
        return {
            "dry_run": True,
            "action": "create_forum_discussion",
            "preview": preview,
            "instruction": "Show this preview to the user and ask for confirmation before calling again with confirm=True.",
        }
    result = get_client().create_forum_discussion(forum_id, subject, message)
    return {"dry_run": False, "executed": True, **result}


@mcp.tool()
def set_activity_completion(
    cmid: int,
    completed: bool = True,
    confirm: bool = False,
) -> dict[str, Any]:
    """Mark an ODTUClass course activity (cmid) as completed or incomplete (dry-run unless confirm=True)."""
    _require_odtuclass_writes()
    preview = {"cmid": cmid, "completed": completed}
    if not confirm:
        return {
            "dry_run": True,
            "action": "set_activity_completion",
            "preview": preview,
            "instruction": "Show this preview to the user and ask for confirmation before calling again with confirm=True.",
        }
    result = get_client().set_activity_completion(cmid, completed=completed)
    return {"dry_run": False, "executed": True, **result}


@mcp.tool()
def list_academic_calendar_years(lang: str = "tr") -> list[dict[str, str]]:
    """List available METU academic calendar years published on oidb.metu.edu.tr.

    Args:
        lang: 'tr' (default) or 'en'.
    """
    return get_calendar_client().list_available_years(lang=lang)


@mcp.tool()
def get_academic_calendar(
    academic_year: str | None = None,
    term: str | None = None,
    query: str | None = None,
    upcoming_only: bool = False,
    lang: str = "tr",
) -> dict[str, Any]:
    """Fetch official METU academic calendar dates (registration, add-drop, withdraw, finals, holidays).

    Args:
        academic_year: Optional year like '2026-2027'. Defaults to the latest published year.
        term: Optional semester filter (e.g. 'Güz', 'Bahar', 'Fall', 'Spring', 'Yaz').
        query: Optional keyword search in event descriptions (e.g. 'ekle-bırak', 'final', 'kayıt').
        upcoming_only: If True, only returns events ending today or later.
        lang: 'tr' (default) or 'en'.
    """
    return get_calendar_client().get_calendar(
        academic_year=academic_year,
        term=term,
        query=query,
        upcoming_only=upcoming_only,
        lang=lang,
    )


def _require_mail_writes() -> None:
    if not get_settings().mail_writes_enabled:
        raise MetuMailError("METU mail write tools are disabled (MCP_METU_MAIL_WRITES=0).")


@mcp.tool()
def mail_list_folders() -> list[str]:
    """List mailbox folders in the student's METU email account."""
    return get_mail_client().list_folders()


@mcp.tool()
def mail_list_messages(
    folder: str = "INBOX",
    limit: int = 20,
    unread_only: bool = False,
    query: str | None = None,
) -> list[dict[str, Any]]:
    """List or search recent emails in the student's METU mailbox.

    Args:
        folder: Mailbox folder name (default 'INBOX').
        limit: Maximum number of emails to return (1..50).
        unread_only: If True, only returns unread messages.
        query: Optional text search filter.
    """
    return get_mail_client().list_messages(
        folder=folder,
        limit=limit,
        unread_only=unread_only,
        query=query,
    )


@mcp.tool()
def mail_read_message(uid: str, folder: str = "INBOX") -> dict[str, Any]:
    """Read the full body and attachment list of a METU email by UID (does not mark as read)."""
    return get_mail_client().read_message(uid, folder=folder)


@mcp.tool()
def mail_send_email(
    to: list[str],
    subject: str,
    body: str,
    cc: list[str] | None = None,
    attachments: list[str] | None = None,
    lang: str | None = None,
    confirm: bool = False,
) -> dict[str, Any]:
    """Send an email from the student's METU account (dry-run unless confirm=True).

    Automatically appends a tiny footer ('metu-mcp ile gönderildi' for Turkish or
    'sent with metu-mcp' for English). Supports optional local file `attachments`.

    Safety: always show recipients, subject, body, and attachments to the user and ask
    for explicit confirmation before calling again with `confirm=True`.
    """
    _require_mail_writes()
    footer = resolve_mail_footer(subject, body, lang=lang)
    preview = {
        "from": get_mail_client().sender_address,
        "to": to,
        "cc": cc or [],
        "subject": subject,
        "body": body,
        "attachments": attachments or [],
        "footer": footer,
    }
    if not confirm:
        return {
            "dry_run": True,
            "action": "mail_send_email",
            "preview": preview,
            "instruction": "Show this email preview to the user and ask for explicit confirmation before calling again with confirm=True.",
        }
    result = get_mail_client().send_email(
        to=to,
        subject=subject,
        body=body,
        cc=cc,
        attachments=attachments,
        lang=lang,
    )
    return {"dry_run": False, "executed": True, **result}


@mcp.tool()
def get_cafeteria_menu(date: str | None = None, lang: str = "tr") -> dict[str, Any]:
    """Fetch the METU cafeteria daily menu (breakfast, lunch, dinner, vegetarian options) from kafeterya.metu.edu.tr.

    Args:
        date: Optional date in YYYY-MM-DD, DD/MM/YYYY, 'today'/'bugün', or 'tomorrow'/'yarın'. Defaults to today.
        lang: 'tr' (default) or 'en'.
    """
    return get_cafeteria_client().get_menu(target_date=date, lang=lang)


@mcp.tool()
def cet_get_exam_schedule(
    exam_type: str = "final",
    course: str | None = None,
    upcoming_only: bool = False,
) -> list[dict[str, Any]]:
    """Fetch METU NCC (Cyprus) exam dates, times, and classrooms from cet.ncc.metu.edu.tr.

    Args:
        exam_type: 'final' (default), 'midterm', or 'all'.
        course: Optional course code filter (e.g. 'MAT 219', 'CNG213').
        upcoming_only: If True, only returns exams on or after today.
    """
    return get_cet_client().get_exam_schedule(
        exam_type=exam_type,
        course=course,
        upcoming_only=upcoming_only,
    )


@mcp.tool()
def cet_get_my_exams(
    exam_type: str = "all",
    upcoming_only: bool = True,
) -> dict[str, Any]:
    """Fetch METU NCC CET exam dates automatically filtered to the student's enrolled ODTUClass courses.

    Args:
        exam_type: 'all' (default), 'final', or 'midterm'.
        upcoming_only: If True (default), only returns upcoming exams.
    """
    courses = get_client().get_courses()
    codes = extract_course_codes(courses)
    exams = get_cet_client().get_exam_schedule(
        exam_type=exam_type,
        course_codes=codes,
        upcoming_only=upcoming_only,
    )
    return {
        "matched_course_codes": sorted(codes),
        "count": len(exams),
        "exams": exams,
    }


@mcp.tool()
def cet_get_student_schedule() -> dict[str, list[dict[str, str]]]:
    """Fetch the student's personal weekly timetable from METU NCC CET (student_schedule.php)."""
    return get_cet_client().get_student_schedule()


@mcp.resource("metu://templates/study-workbook-style")
def study_workbook_style_resource() -> str:
    """Unslopped A4 course study workbook design specification (BÖLÜM 0 + 2x3 shuffled BÖLÜM 1)."""
    return STUDY_WORKBOOK_STYLE_GUIDE


@mcp.prompt()
def course_study_workbook(course: str, scope: str = "final") -> str:
    """Generate an unslopped A4 mixed study workbook (HTML + PDF) from ODTUClass materials.

    Args:
        course: Course code or name (e.g. 'MAT 219', 'CNG 213').
        scope: Exam or topic scope (e.g. 'final', 'midterm 2 sonrası', 'chapter 6').
    """
    return build_study_workbook_prompt(course=course, scope=scope)


def run_server() -> None:
    """Start the FastMCP stdio server."""
    mcp.run()
