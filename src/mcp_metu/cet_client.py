"""METU NCC Course & Exam Timetabling (cet.ncc.metu.edu.tr) client via METU CAS."""

from __future__ import annotations

import logging
import os
import re
from datetime import date
from typing import Any

import httpx
from bs4 import BeautifulSoup

from mcp_metu.credentials import Credentials, load_credentials
from mcp_metu.http_security import normalize_odtuclass_url, validate_metu_url

DEFAULT_CET_URL = "https://cet.ncc.metu.edu.tr"

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_SPACE_RE = re.compile(r"\s+")
_COURSE_CODE_RE = re.compile(r"\b([A-Z]{2,5})\s*[- ]?\s*(\d{3,4})\b")
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_EXAM_TITLE_RE = re.compile(r"^(.+?)\s*\(([^)]+)\)\s*$")


class MetuCetError(RuntimeError):
    """Base error for METU NCC CET requests or authentication."""


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def normalize_course_code(raw: str) -> str:
    """Normalize a course code like 'MAT219' or 'mat 219' to 'MAT 219'."""
    m = _COURSE_CODE_RE.search(raw.upper())
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return _clean(raw).upper()


def extract_course_codes(courses: list[dict[str, Any]]) -> set[str]:
    """Extract normalized METU course codes (e.g. 'MAT 219') from ODTUClass course dicts."""
    codes: set[str] = set()
    for c in courses:
        text = f"{c.get('shortname', '')} {c.get('fullname', '')}".upper()
        for dept, num in _COURSE_CODE_RE.findall(text):
            codes.add(f"{dept} {num}")
    return codes


def parse_exam_table_html(html: str, *, exam_category: str) -> list[dict[str, Any]]:
    """Parse CET midterm/final exam schedule HTML tables into structured records."""
    soup = BeautifulSoup(html, "html.parser")
    exams: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) <= 1:
            continue
        header_cells = [
            _clean(c.get_text(" ", strip=True)).lower() for c in rows[0].find_all(["th", "td"])
        ]
        if not any("course" in h or "date" in h for h in header_cells):
            continue

        for row in rows[1:]:
            cols = [_clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])]
            if len(cols) < 3 or not cols[0]:
                continue

            raw_course_exam = cols[0]
            date_cell = cols[1]
            time_cell = cols[2]
            classrooms_cell = cols[3] if len(cols) > 3 else ""
            proctors_cell = cols[4] if len(cols) > 4 else ""

            m_title = _EXAM_TITLE_RE.match(raw_course_exam)
            if m_title:
                course_code = normalize_course_code(m_title.group(1))
                exam_label = _clean(m_title.group(2))
            else:
                course_code = normalize_course_code(raw_course_exam)
                exam_label = exam_category.title()

            m_date = _ISO_DATE_RE.search(date_cell)
            iso_date = m_date.group(1) if m_date else None
            day_name = _clean(date_cell.replace(iso_date, "")) if iso_date else ""

            classrooms = [c.strip() for c in classrooms_cell.split(",") if c.strip()]
            proctors = [p.strip() for p in proctors_cell.split(",") if p.strip()]

            exams.append(
                {
                    "category": exam_category,
                    "course_code": course_code,
                    "exam_name": exam_label,
                    "raw_title": raw_course_exam,
                    "date": iso_date,
                    "day": day_name,
                    "time": time_cell,
                    "classrooms": classrooms,
                    "proctors": proctors,
                }
            )

    exams.sort(key=lambda e: (e["date"] or "9999-99-99", e["time"], e["course_code"]))
    return exams


def parse_student_schedule_html(html: str) -> dict[str, list[dict[str, str]]]:
    """Parse CET student_schedule.php weekly grid into day -> list of class slots."""
    soup = BeautifulSoup(html, "html.parser")
    schedule: dict[str, list[dict[str, str]]] = {}

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) <= 1:
            continue
        headers = [_clean(c.get_text(" ", strip=True)) for c in rows[0].find_all(["th", "td"])]
        if len(headers) < 2 or "time" not in headers[0].lower():
            continue
        days = headers[1:]
        for d in days:
            schedule.setdefault(d, [])
        for row in rows[1:]:
            cols = [_clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])]
            if len(cols) < 2:
                continue
            slot_time = cols[0]
            for day_name, cell_text in zip(days, cols[1:], strict=False):
                if cell_text:
                    schedule[day_name].append({"time": slot_time, "course": cell_text})
        break

    return schedule


class MetuCetClient:
    """Authenticated client for METU NCC CET (cet.ncc.metu.edu.tr) using METU CAS."""

    def __init__(
        self,
        *,
        credentials: Credentials | None = None,
        base_url: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._credentials = credentials or load_credentials()
        raw_url = base_url or os.environ.get("METU_CET_URL") or DEFAULT_CET_URL
        self.base_url = normalize_odtuclass_url(raw_url)
        self._authenticated = False
        self._http = http_client or httpx.Client(
            timeout=25.0,
            follow_redirects=True,
            headers={"User-Agent": "mcp-metu/0.1.0"},
        )

    def close(self) -> None:
        self._http.close()

    def _cas_login(self) -> None:
        """Authenticate against METU CAS (login.metu.edu.tr) to establish a CET session."""
        if not self._credentials.has_login:
            raise MetuCetError(
                "METU credentials are not configured. Run `mcp-metu setup` or set "
                "METU_USERNAME and METU_PASSWORD."
            )

        landing_url = validate_metu_url(f"{self.base_url}/")
        resp = self._http.get(landing_url)
        resp.raise_for_status()

        if "login.metu.edu.tr" not in str(resp.url):
            self._authenticated = True
            return

        cas_url = validate_metu_url(str(resp.url))
        soup = BeautifulSoup(resp.text, "html.parser")
        form = soup.find("form", id="fm1") or soup.find("form")
        if form is None:
            raise MetuCetError("Could not locate METU CAS login form.")

        payload: dict[str, str] = {}
        for inp in form.find_all("input"):
            name = inp.get("name")
            if name:
                payload[str(name)] = str(inp.get("value") or "")
        payload["username"] = str(self._credentials.username)
        payload["password"] = str(self._credentials.password)

        post_resp = self._http.post(cas_url, data=payload)
        post_resp.raise_for_status()
        if "login.metu.edu.tr" in str(post_resp.url):
            raise MetuCetError("METU CAS login failed for CET. Check your METU username/password.")
        self._authenticated = True

    def _get_page(self, path: str) -> str:
        """Fetch an authenticated CET page, re-authenticating once if redirected to CAS."""
        if not self._authenticated:
            self._cas_login()

        url = validate_metu_url(f"{self.base_url}/{path.lstrip('/')}")
        resp = self._http.get(url)
        resp.raise_for_status()

        if "login.metu.edu.tr" in str(resp.url):
            self._authenticated = False
            self._cas_login()
            resp = self._http.get(url)
            resp.raise_for_status()
            if "login.metu.edu.tr" in str(resp.url):
                raise MetuCetError("CET session expired and re-authentication failed.")

        return resp.text

    def get_exam_schedule(
        self,
        *,
        exam_type: str = "final",
        course: str | None = None,
        course_codes: set[str] | None = None,
        upcoming_only: bool = False,
        today: date | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch midterm, final, or all exam schedules from METU NCC CET."""
        kind = exam_type.strip().lower()
        pages: list[tuple[str, str]] = []
        if kind in {"final", "finals", "all"}:
            pages.append(("final", "view_final_exam_schedule.php"))
        if kind in {"midterm", "midterms", "quiz", "all"}:
            pages.append(("midterm", "view_midterm_exam_schedule.php"))
        if not pages:
            raise MetuCetError("exam_type must be 'final', 'midterm', or 'all'.")

        exams: list[dict[str, Any]] = []
        for cat, path in pages:
            html = self._get_page(path)
            exams.extend(parse_exam_table_html(html, exam_category=cat))

        if course:
            q_norm = normalize_course_code(course)
            q_raw = course.strip().lower()
            exams = [
                e for e in exams if q_norm in e["course_code"] or q_raw in e["raw_title"].lower()
            ]

        if course_codes is not None:
            norm_set = {normalize_course_code(c) for c in course_codes}
            exams = [e for e in exams if e["course_code"] in norm_set]

        if upcoming_only:
            ref = today or date.today()
            exams = [e for e in exams if e["date"] and date.fromisoformat(e["date"]) >= ref]

        exams.sort(key=lambda e: (e["date"] or "9999-99-99", e["time"], e["course_code"]))
        return exams

    def get_student_schedule(self) -> dict[str, list[dict[str, str]]]:
        """Fetch the student's personal weekly class schedule from CET."""
        html = self._get_page("student_schedule.php")
        return parse_student_schedule_html(html)
