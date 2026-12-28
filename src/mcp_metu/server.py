"""FastMCP server exposing ODTUClass tools for Cursor, Claude, and Antigravity."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_metu.academic_calendar import AcademicCalendarClient, export_events_to_ics
from mcp_metu.academics import CourseCatalogClient, calculate_metu_gpa
from mcp_metu.cafeteria import CafeteriaClient
from mcp_metu.campus_life import CampusLifeClient
from mcp_metu.campus_map import find_campus_location as _find_campus_location
from mcp_metu.cet_client import MetuCetClient, extract_course_codes
from mcp_metu.config import get_settings
from mcp_metu.faculty import (
    FacultyClient,
    build_instructor_worksheet_prompt,
    export_proctoring_ics,
    filter_faculty_calendar_deadlines,
    filter_proctoring_duties,
)
from mcp_metu.file_reader import extract_text_from_file
from mcp_metu.library import MetuLibraryClient, format_citation
from mcp_metu.library import get_library_info as _get_library_info
from mcp_metu.mail_client import MetuMailClient, MetuMailError, resolve_mail_footer
from mcp_metu.moodle_client import ODTUClassClient, ODTUClassError
from mcp_metu.ncc_intranet import MetuNccIntranetClient, NccIntranetError
from mcp_metu.planner import build_deadlines_ics, plan_schedule_from_sais
from mcp_metu.profile import get_campus_profile as _load_campus_profile
from mcp_metu.profile import resolve_campus, save_campus
from mcp_metu.sais_client import MetuSaisClient, get_sais_security_policy
from mcp_metu.state import diff_snapshots, load_snapshot, save_snapshot
from mcp_metu.study_template import STUDY_WORKBOOK_STYLE_GUIDE, build_study_workbook_prompt
from mcp_metu.updater import check_latest_version

mcp = FastMCP(
    "metu-mcp",
    instructions=(
        "metu-mcp: MCP server for METU (ODTÜ) Ankara and Northern Cyprus Campus (NCC / Kıbrıs). "
        "Covers ODTUClass, METU Mail, NCC CET exams/timetable, Academic Calendar (.ics), Cafeteria/Dining, "
        "Live Ring/Transport, Mediko Health Center, Campus Announcements, Parking Rules, Course Catalog & "
        "Prerequisites, and METU GPA/CGPA Calculator. "
        "CAMPUS ROUTING RULE: Check `get_campus_profile()` on first campus-specific question. If `configured` "
        "is False, ask the student whether they attend Ankara or Kıbrıs (NCC) and persist their answer via "
        "`set_campus_profile()`. Unless the user explicitly asks about the other campus, always use their "
        "saved campus. Include the official source link and check timestamp from `_meta` in answers. "
        "SAIS SECURITY FIREWALL: metu-mcp is strictly READ-ONLY for METU SAIS/OIBS. It CANNOT and WILL NEVER "
        "perform registration cancellation (kayıt silme), leave of absence / registration freeze (kayıt dondurma), "
        "course add/drop/withdraw, petition submission, or personal data edits. If asked for any of these "
        "critical actions, refuse clearly, cite `sais_security_policy()`, and direct the student to "
        "https://student.metu.edu.tr/. "
        "Whenever the user asks to generate course study guides, exam prep sheets, or problem workbooks, "
        "read the `metu://templates/study-workbook-style` resource (or use the `course_study_workbook` "
        "prompt) and follow its unslopped A4 workbook layout strictly. "
        "PROACTIVE NEXT-STEP RULE: After completing any user request, always end with ONE brief, natural, "
        "context-relevant follow-up suggestion offering 1-2 concrete next actions using other metu-mcp tools "
        "(matching the user's language, e.g., after checking exams: offer to build an unslop study PDF for "
        "the next exam or export deadlines to .ics; after building a PDF/summary: offer to email it to their "
        "METU inbox or review the next course; after checking transcript/grades: offer a target CGPA simulation "
        "or next-semester conflict-free schedule plan; after checking dorm/campus info: offer to file an NCC "
        "Intranet repair ticket, reserve a library group study room, check sports hours, or suggest something "
        "from today's cafeteria menu (including live NCC menu at https://yemekhane.metuncc.com/)). Keep it "
        "concise and never execute write actions without explicit user confirmation."
    ),
)

_client: ODTUClassClient | None = None
_calendar_client: AcademicCalendarClient | None = None
_mail_client: MetuMailClient | None = None
_cafeteria_client: CafeteriaClient | None = None
_cet_client: MetuCetClient | None = None
_campus_life_client: CampusLifeClient | None = None
_catalog_client: CourseCatalogClient | None = None
_sais_client: MetuSaisClient | None = None
_library_client: MetuLibraryClient | None = None
_faculty_client: FacultyClient | None = None
_intranet_client: MetuNccIntranetClient | None = None


def get_intranet_client() -> MetuNccIntranetClient:
    """Return a lazily initialized shared MetuNccIntranetClient instance."""
    global _intranet_client
    if _intranet_client is None:
        _intranet_client = MetuNccIntranetClient()
    return _intranet_client


def set_intranet_client(client: MetuNccIntranetClient | None) -> None:
    """Override the shared MetuNccIntranetClient (used in tests)."""
    global _intranet_client
    _intranet_client = client


def get_faculty_client() -> FacultyClient:
    """Return a lazily initialized shared FacultyClient instance."""
    global _faculty_client
    if _faculty_client is None:
        _faculty_client = FacultyClient()
    return _faculty_client


def set_faculty_client(client: FacultyClient | None) -> None:
    """Override the shared FacultyClient (used in tests)."""
    global _faculty_client
    _faculty_client = client


def get_library_client() -> MetuLibraryClient:
    """Return a lazily initialized shared MetuLibraryClient instance."""
    global _library_client
    if _library_client is None:
        _library_client = MetuLibraryClient()
    return _library_client


def set_library_client(client: MetuLibraryClient | None) -> None:
    """Override the shared MetuLibraryClient (used in tests)."""
    global _library_client
    _library_client = client


def get_sais_client() -> MetuSaisClient:
    """Return a lazily initialized shared read-only MetuSaisClient instance."""
    global _sais_client
    if _sais_client is None:
        _sais_client = MetuSaisClient()
    return _sais_client


def set_sais_client(client: MetuSaisClient | None) -> None:
    """Override the shared MetuSaisClient (used in tests)."""
    global _sais_client
    _sais_client = client


def get_campus_life_client() -> CampusLifeClient:
    """Return a lazily initialized shared CampusLifeClient instance."""
    global _campus_life_client
    if _campus_life_client is None:
        _campus_life_client = CampusLifeClient()
    return _campus_life_client


def set_campus_life_client(client: CampusLifeClient | None) -> None:
    """Override the shared CampusLifeClient (used in tests)."""
    global _campus_life_client
    _campus_life_client = client


def get_catalog_client() -> CourseCatalogClient:
    """Return a lazily initialized shared CourseCatalogClient instance."""
    global _catalog_client
    if _catalog_client is None:
        _catalog_client = CourseCatalogClient()
    return _catalog_client


def set_catalog_client(client: CourseCatalogClient | None) -> None:
    """Override the shared CourseCatalogClient (used in tests)."""
    global _catalog_client
    _catalog_client = client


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
def list_academic_calendar_years(
    lang: str = "tr",
    campus: str | None = None,
) -> list[dict[str, str]]:
    """List available METU academic calendar years for the active campus (Ankara OIDB or NCC).

    Args:
        lang: 'tr' (default) or 'en'.
        campus: Optional override ('ankara' or 'ncc'). Defaults to the student's saved campus.
    """
    return get_calendar_client().list_available_years(lang=lang, campus=campus)


@mcp.tool()
def get_academic_calendar(
    academic_year: str | None = None,
    term: str | None = None,
    query: str | None = None,
    upcoming_only: bool = False,
    lang: str = "tr",
    campus: str | None = None,
) -> dict[str, Any]:
    """Fetch official METU academic calendar dates (registration, add-drop, withdraw, finals, holidays).

    Automatically uses the student's configured campus (Ankara oidb.metu.edu.tr or Kıbrıs ncc.metu.edu.tr)
    unless `campus` is explicitly specified.

    Args:
        academic_year: Optional year like '2026-2027'. Defaults to the latest published year.
        term: Optional semester filter (e.g. 'Güz', 'Bahar', 'Fall', 'Spring', 'Yaz').
        query: Optional keyword search in event descriptions (e.g. 'ekle-bırak', 'final', 'kayıt').
        upcoming_only: If True, only returns events ending today or later.
        lang: 'tr' (default) or 'en'.
        campus: Optional override ('ankara' or 'ncc'). Defaults to the student's saved campus.
    """
    return get_calendar_client().get_calendar(
        academic_year=academic_year,
        term=term,
        query=query,
        upcoming_only=upcoming_only,
        lang=lang,
        campus=campus,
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
def get_cafeteria_menu(
    date: str | None = None,
    lang: str = "tr",
    campus: str | None = None,
) -> dict[str, Any]:
    """Fetch METU dining/cafeteria info for the student's campus (Ankara daily menu or NCC campus dining & canteens).

    Args:
        date: Optional date in YYYY-MM-DD, DD/MM/YYYY, 'today'/'bugün', or 'tomorrow'/'yarın'. Defaults to today.
        lang: 'tr' (default) or 'en'.
        campus: Optional override ('ankara' or 'ncc'). Defaults to the student's saved campus.
    """
    return get_cafeteria_client().get_menu(target_date=date, lang=lang, campus=campus)


@mcp.tool()
def get_campus_profile() -> dict[str, Any]:
    """Return the student's configured default METU campus ('ankara' or 'ncc' / Kıbrıs)."""
    return _load_campus_profile()


@mcp.tool()
def set_campus_profile(campus: str) -> dict[str, Any]:
    """Save the student's default METU campus ('ankara' or 'ncc' / 'kibris') for all campus-aware tools."""
    return save_campus(campus)


@mcp.tool()
def export_academic_calendar_ics(
    academic_year: str | None = None,
    term: str | None = None,
    upcoming_only: bool = True,
    lang: str = "tr",
    campus: str | None = None,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Export METU Ankara or NCC academic calendar events as an iCalendar (.ics) file or text.

    Args:
        academic_year: Optional year like '2026-2027'.
        term: Optional semester filter (e.g. 'Bahar', 'Güz', 'Spring').
        upcoming_only: If True (default), exports only upcoming events.
        lang: 'tr' or 'en'.
        campus: Optional override ('ankara' or 'ncc'). Defaults to saved campus.
        output_path: Optional local file path to save the .ics file. If omitted, saves to data_dir.
    """
    cal = get_calendar_client().get_calendar(
        academic_year=academic_year,
        term=term,
        upcoming_only=upcoming_only,
        lang=lang,
        campus=campus,
    )
    resolved_campus = resolve_campus(campus)
    cal_name = f"ODTÜ {'KKK' if resolved_campus == 'ncc' else 'Ankara'} Akademik Takvim {cal['academic_year']}"
    ics_text = export_events_to_ics(cal["events"], calendar_name=cal_name)

    target = (
        Path(output_path).expanduser()
        if output_path
        else (get_settings().downloads_dir / f"metu_{resolved_campus}_{cal['academic_year']}.ics")
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(ics_text, encoding="utf-8")
    return {
        "campus": resolved_campus,
        "academic_year": cal["academic_year"],
        "event_count": cal["count"],
        "saved_path": str(target),
        "_meta": cal.get("_meta"),
    }


@mcp.tool()
def get_transport_info(campus: str | None = None) -> dict[str, Any]:
    """Get live campus transport info: live GPS ring buses (Ankara) or campus/island shuttles & KİBHAŞ (NCC)."""
    return get_campus_life_client().get_transport(campus=campus)


@mcp.tool()
def get_mediko_info(
    campus: str | None = None,
    specialty: str | None = None,
    on_duty_only: bool = False,
) -> dict[str, Any]:
    """Get Mediko (Health Center) info: live doctors on duty by specialty (Ankara) or NCC Mediko hours & emergency phones."""
    return get_campus_life_client().get_mediko(
        campus=campus,
        specialty=specialty,
        on_duty_only=on_duty_only,
    )


@mcp.tool()
def get_campus_announcements(
    campus: str | None = None,
    query: str | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    """Fetch recent official campus announcements for Ankara (metu.edu.tr RSS) or NCC (ncc.metu.edu.tr)."""
    return get_campus_life_client().get_announcements(
        campus=campus,
        query=query,
        limit=limit,
    )


@mcp.tool()
def check_parking_rules(
    campus: str | None = None,
    sticker_type: str = "kahverengi",
    hour: int | None = None,
    is_weekend: bool | None = None,
) -> dict[str, Any]:
    """Check METU parking rules (Ankara vehicle sticker eligibility by time/day, or NCC open campus parking).

    Args:
        campus: Optional override ('ankara' or 'ncc'). Defaults to saved campus.
        sticker_type: Ankara sticker color: 'kahverengi', 'sari', 'mavi', 'yesil', or 'misafir'.
        hour: Optional 24h clock hour (0..23). Defaults to current TRT hour.
        is_weekend: Optional boolean override for weekend check.
    """
    return get_campus_life_client().check_parking(
        campus=campus,
        sticker_type=sticker_type,
        hour=hour,
        is_weekend=is_weekend,
    )


@mcp.tool()
def get_official_links(
    campus: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    """Return curated official METU Ankara or NCC links (academic, dining, transport, health, it, library, campus)."""
    return get_campus_life_client().get_official_links(campus=campus, category=category)


@mcp.tool()
def get_sports_info(campus: str | None = None) -> dict[str, Any]:
    """Get METU Ankara SKSDB sports/pool reservation guide (rez.metu.edu.tr) or live NCC Sports Center hours."""
    return get_campus_life_client().get_sports_info(campus=campus)


@mcp.tool()
def calculate_gpa(
    courses: list[dict[str, Any]],
    previous_cgpa: float | None = None,
    previous_credits: float = 0.0,
    target_cgpa: float | None = None,
    planned_next_credits: float | None = None,
) -> dict[str, Any]:
    """Calculate METU regulation-compliant semester GPA, cumulative CGPA (with repeat replacement), YÖK 100-scale, and target CGPA plan.

    Args:
        courses: List of dicts like `[{"code": "CNG 223", "credits": 3, "grade": "BA"}, ...]`.
                 Optional `previous_grade` replaces an earlier grade when repeating a course.
        previous_cgpa: Optional cumulative GPA prior to this semester (0.00..4.00).
        previous_credits: Total GPA credits completed prior to this semester.
        target_cgpa: Optional target CGPA to calculate required next-semester GPA.
        planned_next_credits: Planned credit load for the next semester (used with `target_cgpa`).
    """
    return calculate_metu_gpa(
        courses,
        previous_cgpa=previous_cgpa,
        previous_credits=previous_credits,
        target_cgpa=target_cgpa,
        planned_next_credits=planned_next_credits,
    )


@mcp.tool()
def lookup_course_catalog(
    course_code: str,
    campus: str | None = None,
) -> dict[str, Any]:
    """Look up official METU course details (credits, ECTS, prerequisites, syllabus content) on catalog.metu.edu.tr.

    Works for both Ankara (e.g. 'CENG 213', 'MATH 219') and NCC ('CNG 223', 'EEE 281', 'MAT 219') courses.
    """
    return get_catalog_client().lookup_course(course_code, campus=campus)


@mcp.tool()
def sais_security_policy() -> dict[str, Any]:
    """Show the hard-coded read-only SAIS Security Firewall policy (allowed vs permanently blocked critical actions)."""
    return get_sais_security_policy()


@mcp.tool()
def sais_list_departments(
    campus: str | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    """Read-only: List METU SAIS departments and active semesters (Program 64) for Ankara or NCC."""
    return get_sais_client().list_departments_and_semesters(campus=campus, query=query)


@mcp.tool()
def sais_list_offered_courses(
    department: str,
    semester: str | None = None,
    query: str | None = None,
    campus: str | None = None,
) -> dict[str, Any]:
    """Read-only: List courses offered by a department in a semester via METU SAIS Program 64.

    Args:
        department: 3-digit department code (e.g. '355' for NCC CNG, '571' for Ankara CENG) or prefix/name.
        semester: Optional semester code like '20261' (2026-2027 Fall). Defaults to latest semester.
        query: Optional keyword filter on course name or code.
        campus: Optional override ('ankara' or 'ncc'). Defaults to saved campus.
    """
    return get_sais_client().list_offered_courses(
        department,
        semester=semester,
        query=query,
        campus=campus,
    )


@mcp.tool()
def sais_get_course_sections(
    course_code: str,
    semester: str | None = None,
    campus: str | None = None,
) -> dict[str, Any]:
    """Read-only: Get sections, instructors, days, hours, and classrooms for a course via METU SAIS Program 64."""
    return get_sais_client().get_course_sections(
        course_code,
        semester=semester,
        campus=campus,
    )


@mcp.tool()
def sais_get_course_categories(
    program_type: str = "MAJOR",
    category: str = "MUST COURSE",
) -> dict[str, Any]:
    """Read-only: View the authenticated student's SAIS course categories (Program 178: MUST, Technical/Non-Technical/Free Elective)."""
    return get_sais_client().get_student_course_categories(
        program_type=program_type,
        category=category,
    )


@mcp.tool()
def sais_get_transcript(
    semester: str | None = None,
    download_pdf: bool = False,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Read-only: Fetch the student's unofficial SAIS transcript (Program 61: semesters, courses, grades, GPA/CGPA) and optionally download the PDF.

    Protected by the hard-coded SAIS Security Firewall (only Program 61 read-only view is allowed).
    """
    return get_sais_client().get_transcript(
        semester=semester,
        download_pdf=download_pdf,
        output_path=output_path,
    )


@mcp.tool()
def plan_conflict_free_schedule(
    course_codes: list[str],
    semester: str | None = None,
    campus: str | None = None,
    free_days: list[str] | None = None,
    earliest_start: str | None = None,
    latest_end: str | None = None,
    max_results: int = 10,
) -> dict[str, Any]:
    """Compute conflict-free weekly section combinations from live SAIS Program 64 data.

    Args:
        course_codes: Courses to schedule together (e.g. `["CNG 223", "EEE 281", "MAT 219"]`).
        semester: Optional SAIS semester code (e.g. `'20261'`). Defaults to latest semester.
        campus: Optional override (`'ankara'` or `'ncc'`). Defaults to saved campus.
        free_days: Optional list of days to keep completely free (e.g. `["Friday"]` or `["Cuma"]`).
        earliest_start: Optional earliest allowed class start time in HH:MM (e.g. `"09:40"`).
        latest_end: Optional latest allowed class end time in HH:MM (e.g. `"17:30"`).
        max_results: Maximum number of schedule options to return (1..25).
    """
    return plan_schedule_from_sais(
        course_codes,
        sais_client=get_sais_client(),
        semester=semester,
        campus=campus,
        free_days=free_days,
        earliest_start=earliest_start,
        latest_end=latest_end,
        max_results=max_results,
    )


@mcp.tool()
def export_deadlines_and_exams_ics(
    include_assignments: bool = True,
    include_quizzes: bool = True,
    include_cet_exams: bool = True,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Export upcoming ODTUClass assignments, quizzes, and (for NCC) CET exams into a single .ics calendar file."""
    client = get_client()
    assignments = client.get_assignments() if include_assignments else []
    quizzes = client.get_quizzes() if include_quizzes else []
    exams: list[dict[str, Any]] = []
    if include_cet_exams and resolve_campus() == "ncc":
        try:
            courses = client.get_courses()
            codes = extract_course_codes(courses)
            exams = get_cet_client().get_exam_schedule(
                exam_type="all", course_codes=codes, upcoming_only=True
            )
        except Exception:
            exams = []

    ics_text, event_count = build_deadlines_ics(
        assignments=assignments,
        quizzes=quizzes,
        exams=exams,
    )
    target = (
        Path(output_path).expanduser()
        if output_path
        else (get_settings().downloads_dir / "metu_deadlines_and_exams.ics")
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(ics_text, encoding="utf-8")
    return {
        "event_count": event_count,
        "saved_path": str(target),
        "included": {
            "assignments": len(assignments),
            "quizzes": len(quizzes),
            "cet_exams": len(exams),
        },
    }


@mcp.tool()
def search_openmetu_theses(
    query: str = "",
    author: str | None = None,
    subject: str | None = None,
    year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    limit: int = 10,
    include_citations: bool = False,
) -> dict[str, Any]:
    """Fielded search on open.metu.edu.tr (free-text, author, subject, year / year_from..year_to, APA/IEEE/BibTeX citations)."""
    return get_library_client().search_openmetu(
        query,
        author=author,
        subject=subject,
        year=year,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
        include_citations=include_citations,
    )


@mcp.tool()
def get_openmetu_record(
    handle_url_or_id: str,
    campus: str | None = None,
) -> dict[str, Any]:
    """Fetch complete metadata (abstract, authors, advisor, subjects, direct PDF link, APA/IEEE/BibTeX citations) for an OpenMETU thesis/article."""
    return get_library_client().get_openmetu_record(handle_url_or_id, campus=campus)


@mcp.tool()
def format_academic_citation(
    title: str,
    authors: str = "METU Researcher",
    year: str = "n.d.",
    url: str = "",
    style: str = "all",
    item_type: str = "thesis",
) -> dict[str, str]:
    """Generate clean APA, IEEE, and/or BibTeX citations for any OpenMETU thesis, article, or library book."""
    return format_citation(
        title=title,
        authors=authors,
        year=year,
        url=url,
        style=style,
        item_type=item_type,
    )


@mcp.tool()
def get_library_info(campus: str | None = None) -> dict[str, Any]:
    """Get METU Ankara or NCC library hours, borrowing/renewal rules, and off-campus VPN/Proxy database access guide."""
    return _get_library_info(campus=campus)


@mcp.tool()
def get_program_curriculum(
    program: str,
    campus: str | None = None,
) -> dict[str, Any]:
    """Fetch the official 8-semester curriculum (courses, METU credits, ECTS) from catalog.metu.edu.tr/program.php.

    Args:
        program: Department prefix (e.g. 'CNG', 'CENG', 'EEE', 'EE', 'ME') or 3-digit catalog program code ('355', '571').
        campus: Optional override ('ankara' or 'ncc'). Defaults to saved campus.
    """
    return get_catalog_client().get_program_curriculum(program, campus=campus)


@mcp.tool()
def get_prerequisite_tree(
    course_code: str,
    campus: str | None = None,
    max_depth: int = 3,
) -> dict[str, Any]:
    """Recursively build the official METU prerequisite chain for a course from catalog.metu.edu.tr."""
    return get_catalog_client().get_prerequisite_tree(
        course_code,
        campus=campus,
        max_depth=max_depth,
    )


@mcp.tool()
def check_course_eligibility(
    course_code: str,
    passed_courses: list[str],
    campus: str | None = None,
) -> dict[str, Any]:
    """Check whether a student's passed courses satisfy the official catalog prerequisites for `course_code`."""
    return get_catalog_client().check_course_eligibility(
        course_code,
        passed_courses,
        campus=campus,
    )


@mcp.tool()
def search_library_catalog(
    query: str,
    campus: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Search METU Koha Library Catalog (Ankara & NCC holdings) on librarycatalog.metu.edu.tr."""
    return get_library_client().search_library_catalog(query, campus=campus, limit=limit)


@mcp.tool()
def find_campus_location(
    query: str,
    campus: str | None = None,
) -> dict[str, Any]:
    """Find an Ankara or NCC classroom code (e.g. 'MM-25', 'TZ-11', 'SFL 104') or building with ring route tips."""
    return _find_campus_location(query, campus=campus)


@mcp.tool()
def faculty_get_proctoring_schedule(
    proctor_name: str,
    exam_type: str = "all",
    upcoming_only: bool = True,
    export_ics: bool = False,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Faculty/TA: Find all CET midterm/final proctoring duties for a given proctor name, with optional .ics export."""
    all_exams = get_cet_client().get_exam_schedule(
        exam_type=exam_type,
        upcoming_only=upcoming_only,
    )
    duties = filter_proctoring_duties(all_exams, proctor_name)
    res: dict[str, Any] = {
        "proctor_query": proctor_name,
        "count": len(duties),
        "duties": duties,
    }
    if export_ics:
        ics_text, count = export_proctoring_ics(duties, proctor_name=proctor_name)
        target = (
            Path(output_path).expanduser()
            if output_path
            else (get_settings().downloads_dir / "metu_proctoring_schedule.ics")
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(ics_text, encoding="utf-8")
        res["ics_saved_path"] = str(target)
        res["ics_event_count"] = count
    return res


@mcp.tool()
def faculty_get_calendar_deadlines(
    academic_year: str | None = None,
    term: str | None = None,
    upcoming_only: bool = True,
    lang: str = "tr",
    campus: str | None = None,
    export_ics: bool = False,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Faculty/Advisor: Filter official Ankara or NCC academic calendar for grade submission, advisor approval, and exam deadlines."""
    cal = get_calendar_client().get_calendar(
        academic_year=academic_year,
        term=term,
        upcoming_only=upcoming_only,
        lang=lang,
        campus=campus,
    )
    filtered = filter_faculty_calendar_deadlines(cal["events"])
    res: dict[str, Any] = {
        "campus": cal["campus"],
        "academic_year": cal["academic_year"],
        "count": len(filtered),
        "deadlines": filtered,
        "_meta": cal.get("_meta"),
    }
    if export_ics:
        cal_name = f"ODTÜ Akademisyen Takvimi {cal['academic_year']}"
        ics_text = export_events_to_ics(filtered, calendar_name=cal_name)
        target = (
            Path(output_path).expanduser()
            if output_path
            else (
                get_settings().downloads_dir / f"metu_faculty_deadlines_{cal['academic_year']}.ics"
            )
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(ics_text, encoding="utf-8")
        res["ics_saved_path"] = str(target)
    return res


@mcp.tool()
def faculty_search_avesis(
    query: str,
    limit: int = 10,
    campus: str | None = None,
) -> dict[str, Any]:
    """Faculty/Research: Search avesis.metu.edu.tr for METU researchers, publications, and academic profiles."""
    return get_faculty_client().search_avesis(query, limit=limit, campus=campus)


@mcp.tool()
def faculty_course_teaching_overview(course: str) -> dict[str, Any]:
    """Faculty/TA: Summarize an ODTUClass course's assignments, quizzes, forums, and recent student discussions."""
    client = get_client()
    resolved = client.resolve_course(course)
    cid = int(resolved["id"])
    assignments = client.get_assignments(course_ids=[cid])
    quizzes = client.get_quizzes(course_ids=[cid])
    forums = client.get_forums(course_ids=[cid])
    recent_discussions: list[dict[str, Any]] = []
    for f in forums[:5]:
        try:
            discs = client.get_forum_discussions(int(f["id"]), limit=5)
            for d in discs:
                recent_discussions.append({"forum": f.get("name"), **d})
        except Exception:
            continue
    return {
        "course": resolved,
        "assignment_count": len(assignments),
        "assignments": assignments,
        "quiz_count": len(quizzes),
        "quizzes": quizzes,
        "forum_count": len(forums),
        "recent_discussions": recent_discussions[:15],
    }


@mcp.tool()
def check_for_updates() -> dict[str, Any]:
    """Check GitHub for a newer metu-mcp release and show the 1-command update instruction."""
    return check_latest_version()


@mcp.tool()
def ncc_intranet_list_services(category: str | None = None) -> dict[str, Any]:
    """Read-only: List METU NCC Intranet services, handbooks, and readable pages (Libcal, Phonebook, Dorms, IT/VPN FAQ, Staj, Sinerji)."""
    return get_intranet_client().list_services(category=category)


@mcp.tool()
def ncc_intranet_get_page(page_key: str) -> dict[str, Any]:
    """Read-only: Fetch and parse an allowlisted METU NCC Intranet page via METU CAS.

    Allowed `page_key` values: `profile`, `announcements`, `calendar_table`, `dorms`,
    `technical_services`, `admin_services`, `health_safety`, `tabldot`, `alakart`,
    `student_forms`, `it_faq`, `vpn_faq`.
    """
    return get_intranet_client().get_page(page_key)


@mcp.tool()
def ncc_repair_get_options() -> dict[str, Any]:
    """Read-only: Fetch valid fault categories and campus buildings from the METU NCC Technical/IT Repair form."""
    return get_intranet_client().get_repair_form_options()


@mcp.tool()
def ncc_libcal_check_rooms(reservation_date: str | None = None) -> dict[str, Any]:
    """Read-only: Check METU NCC Library Group Study Room (L-111..L-119) hourly availability via Intranet Libcal."""
    return get_intranet_client().check_libcal_rooms(reservation_date=reservation_date)


@mcp.tool()
def ncc_libcal_reserve_room(
    room_id: str,
    reservation_date: str,
    slot_time: str,
    name: str,
    surname: str,
    email: str,
    telephone: str,
    student_numbers: list[str],
    confirm: bool = False,
) -> dict[str, Any]:
    """Book a METU NCC Library Group Study Room (L-111..L-119) on Intranet Libcal (dry-run unless confirm=True).

    Requires at least 3 student numbers (`student_numbers`). Always preview with `confirm=False` first.
    """
    if not get_settings().intranet_writes_enabled:
        raise NccIntranetError(
            "NCC Intranet/Portal yazma araçları kapalı (MCP_METU_INTRANET_WRITES=0)."
        )
    return get_intranet_client().reserve_libcal_room(
        room_id=room_id,
        reservation_date=reservation_date,
        slot_time=slot_time,
        name=name,
        surname=surname,
        email=email,
        telephone=telephone,
        student_numbers=student_numbers,
        confirm=confirm,
    )


@mcp.tool()
def ncc_submit_repair_request(
    category: str,
    subject: str,
    description: str,
    building: str,
    phone: str,
    subcategory: str = "",
    block: str = "",
    floor: str = "",
    room: str = "",
    preferred_date: str = "",
    preferred_time: str = "",
    confirm: bool = False,
) -> dict[str, Any]:
    """Fill and submit a METU NCC Technical/IT Repair fault ticket on portal.ncc.metu.edu.tr (dry-run unless confirm=True).

    Safety: Always call with `confirm=False` first, show the preview (category, building, room, subject, description, phone)
    to the student, and only call again with `confirm=True` after explicit confirmation. Can be disabled via MCP_METU_INTRANET_WRITES=0.
    """
    if not get_settings().intranet_writes_enabled:
        raise NccIntranetError(
            "NCC Intranet/Portal yazma araçları kapalı (MCP_METU_INTRANET_WRITES=0)."
        )
    return get_intranet_client().submit_repair_request(
        category=category,
        subject=subject,
        description=description,
        building=building,
        phone=phone,
        subcategory=subcategory,
        block=block,
        floor=floor,
        room=room,
        preferred_date=preferred_date,
        preferred_time=preferred_time,
        confirm=confirm,
    )


@mcp.prompt()
def faculty_worksheet_draft(
    course: str,
    topic: str,
    include_solution_key: bool = True,
) -> str:
    """Generate an unslopped minimal A4 Student Worksheet + separate Instructor Solution Key PDF draft."""
    return build_instructor_worksheet_prompt(
        course=course,
        topic=topic,
        include_solution_key=include_solution_key,
    )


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


def run_server(
    *,
    transport: str = "stdio",
    host: str = "127.0.0.1",
    port: int = 8765,
) -> None:
    """Start the FastMCP server over stdio (default), sse, or streamable-http for local harnesses."""
    if transport in {"sse", "streamable-http"}:
        mcp.settings.host = host
        mcp.settings.port = port
        mcp.run(transport=transport)  # type: ignore[arg-type]
        return
    mcp.run()
