"""Conflict-free METU Schedule Planner (SAIS Program 64) & Unified Deadlines/Exams .ics Exporter."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

from mcp_metu.sais_client import MetuSaisClient

_TR_TZ = timezone(timedelta(hours=3))
_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")

_DAY_ALIASES: dict[str, str] = {
    "monday": "Monday",
    "mon": "Monday",
    "pazartesi": "Monday",
    "pzt": "Monday",
    "tuesday": "Tuesday",
    "tue": "Tuesday",
    "sali": "Tuesday",
    "salı": "Tuesday",
    "wednesday": "Wednesday",
    "wed": "Wednesday",
    "carsamba": "Wednesday",
    "çarşamba": "Wednesday",
    "thursday": "Thursday",
    "thu": "Thursday",
    "persembe": "Thursday",
    "perşembe": "Thursday",
    "friday": "Friday",
    "fri": "Friday",
    "cuma": "Friday",
    "saturday": "Saturday",
    "sat": "Saturday",
    "cumartesi": "Saturday",
    "sunday": "Sunday",
    "sun": "Sunday",
    "pazar": "Sunday",
}


def normalize_day_name(raw: str) -> str:
    """Normalize Turkish or English weekday names to standard English ('Monday'..'Sunday')."""
    key = (
        raw.strip()
        .lower()
        .replace("ı", "i")
        .replace("ş", "s")
        .replace("ç", "c")
        .replace("ğ", "g")
        .replace("ü", "u")
        .replace("ö", "o")
    )
    return _DAY_ALIASES.get(key, raw.strip().title())


def parse_hhmm(raw: str) -> int | None:
    """Convert 'HH:MM' to minutes since midnight, or None if invalid."""
    m = _TIME_RE.match(raw.strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if 0 <= h <= 23 and 0 <= mi <= 59:
        return h * 60 + mi
    return None


def slots_overlap(a: dict[str, str], b: dict[str, str]) -> bool:
    """Return True if two weekly schedule slots overlap on the same day."""
    if normalize_day_name(a.get("day", "")) != normalize_day_name(b.get("day", "")):
        return False
    a_start = parse_hhmm(a.get("start", ""))
    a_end = parse_hhmm(a.get("end", ""))
    b_start = parse_hhmm(b.get("start", ""))
    b_end = parse_hhmm(b.get("end", ""))
    if None in (a_start, a_end, b_start, b_end):
        return False
    assert a_start is not None and a_end is not None and b_start is not None and b_end is not None
    return a_start < b_end and b_start < a_end


def solve_conflict_free_schedules(
    course_sections: list[dict[str, Any]],
    *,
    free_days: list[str] | None = None,
    earliest_start: str | None = None,
    latest_end: str | None = None,
    max_results: int = 10,
) -> list[dict[str, Any]]:
    """Backtracking solver finding conflict-free section combinations across courses."""
    blocked_days = {normalize_day_name(d) for d in (free_days or []) if d.strip()}
    min_start = parse_hhmm(earliest_start) if earliest_start else None
    max_end = parse_hhmm(latest_end) if latest_end else None
    cap = max(1, min(max_results, 25))

    # Filter each course's candidate sections by time/day constraints first
    filtered_courses: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for course in course_sections:
        valid_secs: list[dict[str, Any]] = []
        for sec in course.get("sections", []):
            ok = True
            for slot in sec.get("schedule", []):
                day = normalize_day_name(slot.get("day", ""))
                if day in blocked_days:
                    ok = False
                    break
                st = parse_hhmm(slot.get("start", ""))
                en = parse_hhmm(slot.get("end", ""))
                if min_start is not None and st is not None and st < min_start:
                    ok = False
                    break
                if max_end is not None and en is not None and en > max_end:
                    ok = False
                    break
            if ok:
                valid_secs.append(sec)
        if not valid_secs:
            return []
        filtered_courses.append((course, valid_secs))

    solutions: list[dict[str, Any]] = []
    chosen: list[dict[str, Any]] = []
    used_slots: list[dict[str, str]] = []

    def _backtrack(idx: int) -> None:
        if len(solutions) >= cap:
            return
        if idx == len(filtered_courses):
            days_used = sorted(
                {normalize_day_name(s.get("day", "")) for s in used_slots if s.get("day")}
            )
            solutions.append(
                {
                    "option": len(solutions) + 1,
                    "days_on_campus": len(days_used),
                    "days": days_used,
                    "selections": list(chosen),
                }
            )
            return

        course, secs = filtered_courses[idx]
        for sec in secs:
            sec_slots = sec.get("schedule", [])
            if any(slots_overlap(s1, s2) for s1 in sec_slots for s2 in used_slots):
                continue
            chosen.append(
                {
                    "course_code": course.get("query_code") or course.get("catalog_code"),
                    "course_name": course.get("course_name", ""),
                    "section": sec.get("section", ""),
                    "instructor": sec.get("instructor_1", ""),
                    "schedule": sec_slots,
                }
            )
            used_slots.extend(sec_slots)
            _backtrack(idx + 1)
            for _ in sec_slots:
                used_slots.pop()
            chosen.pop()
            if len(solutions) >= cap:
                return

    _backtrack(0)
    solutions.sort(key=lambda s: (s["days_on_campus"], s["option"]))
    for idx, sol in enumerate(solutions, start=1):
        sol["option"] = idx
    return solutions


def plan_schedule_from_sais(
    course_codes: list[str],
    *,
    sais_client: MetuSaisClient,
    semester: str | None = None,
    campus: str | None = None,
    free_days: list[str] | None = None,
    earliest_start: str | None = None,
    latest_end: str | None = None,
    max_results: int = 10,
) -> dict[str, Any]:
    """Fetch live sections from SAIS Program 64 and compute conflict-free schedule options."""
    if not course_codes:
        raise ValueError("course_codes list cannot be empty.")

    fetched: list[dict[str, Any]] = []
    for code in course_codes:
        detail = sais_client.get_course_sections(code, semester=semester, campus=campus)
        detail["query_code"] = code.strip().upper()
        fetched.append(detail)

    combos = solve_conflict_free_schedules(
        fetched,
        free_days=free_days,
        earliest_start=earliest_start,
        latest_end=latest_end,
        max_results=max_results,
    )
    return {
        "requested_courses": [c.strip().upper() for c in course_codes],
        "constraints": {
            "free_days": free_days or [],
            "earliest_start": earliest_start,
            "latest_end": latest_end,
        },
        "solution_count": len(combos),
        "schedules": combos,
    }


def _ics_escape(val: str) -> str:
    return val.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_deadlines_ics(
    *,
    assignments: list[dict[str, Any]] | None = None,
    quizzes: list[dict[str, Any]] | None = None,
    exams: list[dict[str, Any]] | None = None,
    calendar_name: str = "ODTÜ Ödev, Quiz ve Sınav Takvimi",
) -> tuple[str, int]:
    """Build a unified RFC 5545 .ics calendar combining ODTUClass deadlines and CET exams."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//metu-mcp//METU Deadlines and Exams//TR",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_ics_escape(calendar_name)}",
    ]
    count = 0

    for a in assignments or []:
        due_ts = a.get("due_timestamp") or a.get("duedate")
        if not due_ts:
            continue
        dt_end = datetime.fromtimestamp(int(due_ts), tz=UTC)
        dt_start = dt_end - timedelta(hours=1)
        count += 1
        title = f"[Ödev] {a.get('course_shortname', '')} — {a.get('name', 'Assignment')}".strip(
            " —"
        )
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:metu-mcp-assign-{a.get('id', count)}@metu.edu.tr",
                f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{_ics_escape(title)}",
                f"DESCRIPTION:{_ics_escape(a.get('course_fullname', ''))}",
                "END:VEVENT",
            ]
        )

    for q in quizzes or []:
        close_ts = q.get("timeclose") or q.get("close_timestamp")
        if not close_ts:
            continue
        dt_end = datetime.fromtimestamp(int(close_ts), tz=UTC)
        open_ts = q.get("timeopen") or q.get("open_timestamp")
        dt_start = (
            datetime.fromtimestamp(int(open_ts), tz=UTC)
            if open_ts and int(open_ts) < int(close_ts)
            else dt_end - timedelta(hours=1)
        )
        count += 1
        title = f"[Quiz] {q.get('course_shortname', '')} — {q.get('name', 'Quiz')}".strip(" —")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:metu-mcp-quiz-{q.get('id', count)}@metu.edu.tr",
                f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{_ics_escape(title)}",
                "END:VEVENT",
            ]
        )

    for ex in exams or []:
        iso_date = ex.get("date")
        if not iso_date:
            continue
        count += 1
        title = f"[Sınav] {ex.get('course_code', '')} — {ex.get('exam_name', 'Exam')}".strip(" —")
        rooms = ", ".join(ex.get("classrooms") or [])
        time_str = str(ex.get("time") or "")
        m = re.search(r"(\d{1,2}:\d{2})\s*[-–]\s*(\d{1,2}:\d{2})", time_str)
        if m:
            d = date.fromisoformat(iso_date)
            s_min = parse_hhmm(m.group(1)) or 9 * 60
            e_min = parse_hhmm(m.group(2)) or (s_min + 120)
            dt_s = datetime(
                d.year, d.month, d.day, s_min // 60, s_min % 60, tzinfo=_TR_TZ
            ).astimezone(UTC)
            dt_e = datetime(
                d.year, d.month, d.day, e_min // 60, e_min % 60, tzinfo=_TR_TZ
            ).astimezone(UTC)
            dt_lines = [
                f"DTSTART:{dt_s.strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{dt_e.strftime('%Y%m%dT%H%M%SZ')}",
            ]
        else:
            d = date.fromisoformat(iso_date)
            d_next = d + timedelta(days=1)
            dt_lines = [
                f"DTSTART;VALUE=DATE:{d.strftime('%Y%m%d')}",
                f"DTEND;VALUE=DATE:{d_next.strftime('%Y%m%d')}",
            ]
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:metu-mcp-exam-{iso_date}-{count}@metu.edu.tr",
                *dt_lines,
                f"SUMMARY:{_ics_escape(title)}",
                f"LOCATION:{_ics_escape(rooms)}",
                f"DESCRIPTION:{_ics_escape(f'Derslik: {rooms}' if rooms else 'ODTÜ Sınavı')}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n", count
