"""METU (ODTÜ) official academic calendar client for oidb.metu.edu.tr."""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from mcp_metu.http_security import validate_metu_url

OIDB_INDEX_URLS = {
    "tr": "https://oidb.metu.edu.tr/tr/akademik-takvim",
    "en": "https://oidb.metu.edu.tr/en/academic-calendar",
}

_YEAR_RE = re.compile(r"(20\d{2})\s*[-–]\s*(20\d{2})")
_SPACE_RE = re.compile(r"\s+")

_MONTHS: dict[str, int] = {
    # Turkish (ASCII + Unicode forms)
    "OCAK": 1,
    "ŞUBAT": 2,
    "SUBAT": 2,
    "MART": 3,
    "NİSAN": 4,
    "NISAN": 4,
    "MAYIS": 5,
    "HAZİRAN": 6,
    "HAZIRAN": 6,
    "TEMMUZ": 7,
    "AĞUSTOS": 8,
    "AGUSTOS": 8,
    "EYLÜL": 9,
    "EYLUL": 9,
    "EKİM": 10,
    "EKIM": 10,
    "KASIM": 11,
    "ARALIK": 12,
    # English
    "JANUARY": 1,
    "FEBRUARY": 2,
    "MARCH": 3,
    "APRIL": 4,
    "MAY": 5,
    "JUNE": 6,
    "JULY": 7,
    "AUGUST": 8,
    "SEPTEMBER": 9,
    "OCTOBER": 10,
    "NOVEMBER": 11,
    "DECEMBER": 12,
}

_MONTH_PATTERN = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))
_FULL_DATE_RE = re.compile(rf"(\d{{1,2}})\s+({_MONTH_PATTERN})\s+(20\d{{2}})", re.IGNORECASE)
_RANGE_SAME_MONTH_RE = re.compile(
    rf"(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s+({_MONTH_PATTERN})\s+(20\d{{2}})",
    re.IGNORECASE,
)
_RANGE_DIFF_MONTH_RE = re.compile(
    rf"(\d{{1,2}})\s+({_MONTH_PATTERN})(?:\s+(20\d{{2}}))?\s*[-–]\s*(\d{{1,2}})\s+({_MONTH_PATTERN})\s+(20\d{{2}})",
    re.IGNORECASE,
)


def _clean_text(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def _upper_tr(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


def _lookup_month(token: str) -> int | None:
    return _MONTHS.get(_upper_tr(token)) or _MONTHS.get(token.upper())


def parse_date_range(date_text: str) -> tuple[date | None, date | None]:
    """Parse METU academic calendar date strings into (start_date, end_date)."""
    cleaned = _upper_tr(_clean_text(date_text))

    m = _RANGE_DIFF_MONTH_RE.search(cleaned)
    if m:
        d1, mon1, y1, d2, mon2, y2 = m.groups()
        m1 = _lookup_month(mon1)
        m2 = _lookup_month(mon2)
        if m1 and m2:
            end_y = int(y2)
            start_y = int(y1) if y1 else (end_y - 1 if m1 > m2 else end_y)
            try:
                return date(start_y, m1, int(d1)), date(end_y, m2, int(d2))
            except ValueError:
                return None, None

    m = _RANGE_SAME_MONTH_RE.search(cleaned)
    if m:
        d1, d2, mon, year = m.groups()
        m_num = _lookup_month(mon)
        if m_num:
            try:
                return date(int(year), m_num, int(d1)), date(int(year), m_num, int(d2))
            except ValueError:
                return None, None

    m = _FULL_DATE_RE.search(cleaned)
    if m:
        d1, mon, year = m.groups()
        m_num = _lookup_month(mon)
        if m_num:
            try:
                parsed = date(int(year), m_num, int(d1))
                return parsed, parsed
            except ValueError:
                return None, None

    return None, None


class AcademicCalendarClient:
    """Fetches and parses official METU academic calendars from oidb.metu.edu.tr."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "mcp-metu/0.1.0"},
        )

    def close(self) -> None:
        self._http.close()

    def list_available_years(self, *, lang: str = "tr") -> list[dict[str, str]]:
        """Discover academic year calendar links from the OIDB index page."""
        lang_key = "en" if lang.lower().startswith("en") else "tr"
        index_url = validate_metu_url(OIDB_INDEX_URLS[lang_key])
        resp = self._http.get(index_url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        by_year: dict[str, dict[str, str]] = {}
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"]).strip()
            abs_url = urljoin(index_url, href)
            if not abs_url.startswith("https://oidb.metu.edu.tr/"):
                continue
            label = _clean_text(anchor.get_text(" ", strip=True))
            match = _YEAR_RE.search(abs_url) or _YEAR_RE.search(label)
            if not match:
                continue
            if "takvim" not in abs_url.lower() and "calendar" not in abs_url.lower():
                continue
            year_key = f"{match.group(1)}-{match.group(2)}"
            by_year[year_key] = {
                "academic_year": year_key,
                "title": label or year_key,
                "url": abs_url,
            }

        return sorted(by_year.values(), key=lambda x: x["academic_year"], reverse=True)

    def get_calendar(
        self,
        *,
        academic_year: str | None = None,
        term: str | None = None,
        query: str | None = None,
        upcoming_only: bool = False,
        lang: str = "tr",
        today: date | None = None,
    ) -> dict[str, Any]:
        """Fetch and filter events for a METU academic year calendar."""
        years = self.list_available_years(lang=lang)
        if not years:
            raise RuntimeError(
                "Could not find any METU academic calendar links on oidb.metu.edu.tr."
            )

        selected = years[0]
        if academic_year:
            target = academic_year.strip()
            matches = [y for y in years if target in y["academic_year"]]
            if not matches:
                avail = ", ".join(y["academic_year"] for y in years)
                raise ValueError(f"Academic year {target!r} not found. Available: {avail}")
            selected = matches[0]

        cal_url = validate_metu_url(selected["url"])
        resp = self._http.get(cal_url)
        resp.raise_for_status()

        events = self.parse_calendar_html(resp.text)
        ref_today = today or date.today()

        if term:
            term_q = term.strip().lower()
            events = [e for e in events if term_q in (e["term"] or "").lower()]

        if query:
            q = query.strip().lower()
            events = [
                e for e in events if q in e["description"].lower() or q in e["date_text"].lower()
            ]

        if upcoming_only:
            filtered: list[dict[str, Any]] = []
            for e in events:
                end_iso = e["end_date"] or e["start_date"]
                if end_iso and date.fromisoformat(end_iso) >= ref_today:
                    filtered.append(e)
            events = filtered

        return {
            "academic_year": selected["academic_year"],
            "source_url": cal_url,
            "count": len(events),
            "events": events,
        }

    @staticmethod
    def parse_calendar_html(html: str) -> list[dict[str, Any]]:
        """Parse OIDB academic calendar HTML tables into structured events."""
        soup = BeautifulSoup(html, "html.parser")
        events: list[dict[str, Any]] = []
        current_term = ""

        for table in soup.find_all("table"):
            for row in table.find_all("tr"):
                cells = [
                    _clean_text(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])
                ]
                cells = [c for c in cells if c]
                if not cells:
                    continue
                if len(cells) == 1:
                    current_term = cells[0]
                    continue
                date_text = cells[0]
                description = " ".join(cells[1:])
                start_d, end_d = parse_date_range(date_text)
                events.append(
                    {
                        "term": current_term,
                        "date_text": date_text,
                        "start_date": start_d.isoformat() if start_d else None,
                        "end_date": end_d.isoformat() if end_d else None,
                        "description": description,
                    }
                )
        return events
