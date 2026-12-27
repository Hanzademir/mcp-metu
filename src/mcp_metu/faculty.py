"""Faculty, Instructor & Teaching Assistant (Akademisyen & Asistan) tools for metu-mcp."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlencode, urljoin

import httpx
from bs4 import BeautifulSoup

from mcp_metu.http_security import validate_metu_url
from mcp_metu.planner import build_deadlines_ics
from mcp_metu.profile import Campus, freshness_meta, resolve_campus

AVESIS_SEARCH_URL = "https://avesis.metu.edu.tr/arama"

_SPACE_RE = re.compile(r"\s+")

_FACULTY_CALENDAR_KEYWORDS: tuple[str, ...] = (
    "not",
    "harf",
    "grade",
    "danışman",
    "danisman",
    "advisor",
    "onay",
    "approval",
    "mazeret",
    "make-up",
    "makeup",
    "bütünleme",
    "butunleme",
    "sınav",
    "sinav",
    "exam",
    "değerlendirme",
    "degerlendirme",
    "evaluation",
    "anket",
    "ders programı",
    "ekle",
    "bırak",
    "add-drop",
    "withdraw",
    "çekilme",
    "cekilme",
)


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def _fold_tr(text: str) -> str:
    """Accent-insensitive lowercase folding for Turkish/English name matching."""
    return (
        text.strip()
        .lower()
        .replace("ı", "i")
        .replace("İ", "i")
        .replace("ğ", "g")
        .replace("ü", "u")
        .replace("ş", "s")
        .replace("ö", "o")
        .replace("ç", "c")
    )


def filter_proctoring_duties(
    exams: list[dict[str, Any]],
    proctor_name: str,
) -> list[dict[str, Any]]:
    """Filter CET exam schedule entries where `proctor_name` appears in the proctors list."""
    tokens = [tok for tok in _fold_tr(proctor_name).split() if tok]
    if not tokens:
        raise ValueError("proctor_name cannot be empty.")

    matched: list[dict[str, Any]] = []
    for ex in exams:
        proctors = ex.get("proctors") or []
        for p in proctors:
            folded = _fold_tr(str(p))
            if all(tok in folded for tok in tokens):
                matched.append(
                    {
                        **ex,
                        "matched_proctor": str(p),
                    }
                )
                break
    return matched


def export_proctoring_ics(
    duties: list[dict[str, Any]],
    *,
    proctor_name: str,
) -> tuple[str, int]:
    """Export matched CET proctoring duties into an RFC 5545 .ics calendar string."""
    formatted: list[dict[str, Any]] = []
    for d in duties:
        formatted.append(
            {
                "course_code": d.get("course_code", ""),
                "exam_name": f"Gözetmenlik ({d.get('exam_name', 'Sınav')})",
                "date": d.get("date"),
                "time": d.get("time"),
                "classrooms": d.get("classrooms") or [],
            }
        )
    return build_deadlines_ics(
        exams=formatted,
        calendar_name=f"ODTÜ Gözetmenlik Takvimi — {proctor_name}",
    )


def filter_faculty_calendar_deadlines(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter academic calendar events relevant to faculty, instructors, and advisors."""
    matched: list[dict[str, Any]] = []
    for ev in events:
        hay = _fold_tr(f"{ev.get('term', '')} {ev.get('description', '')}")
        if any(_fold_tr(kw) in hay for kw in _FACULTY_CALENDAR_KEYWORDS):
            matched.append(ev)
    return matched


def build_instructor_worksheet_prompt(
    *,
    course: str,
    topic: str,
    include_solution_key: bool = True,
) -> str:
    """Build an unslopped minimal A4 prompt for instructors creating homework/quiz/exercise sheets."""
    sol_note = (
        "Generate TWO separate clean A4 PDFs: (1) Student Worksheet with generous dashed `ÇÖZÜM ALANI` boxes and no spoilers, "
        "and (2) Instructor Solution Key with concise step-by-step derivations and rubric point breakdown."
        if include_solution_key
        else "Generate ONE clean A4 Student Worksheet PDF with generous dashed `ÇÖZÜM ALANI` boxes."
    )
    return (
        f"Prepare an unslopped minimal A4 instructional worksheet/quiz draft for METU course '{course}' "
        f"covering '{topic}'.\n\n"
        "1. First read `metu://templates/study-workbook-style` and follow its quiet, print-ready A4 craft "
        "(pure white paper background, 1px neutral hairlines, tabular-nums, KaTeX math, zero gradients/glows/emojis).\n"
        "2. Inspect the course materials on ODTUClass (`get_course_contents`, `download_and_read_file`) and official "
        "catalog description (`lookup_course_catalog`) so notation and difficulty match the syllabus.\n"
        f"3. {sol_note}\n"
        "4. Include a compact header block with Course Code, Term, Topic, Total Points, and Name/Student ID line."
    )


class FacultyClient:
    """Searches AVESİS (avesis.metu.edu.tr) for METU faculty profiles and research outputs."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "metu-mcp/0.4.0"},
        )

    def close(self) -> None:
        self._http.close()

    def search_avesis(
        self,
        query: str,
        *,
        limit: int = 10,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """Search avesis.metu.edu.tr for METU faculty members, research areas, and publications."""
        q = query.strip()
        if not q:
            raise ValueError("Search query cannot be empty.")
        cap = max(1, min(limit, 25))
        resolved: Campus = resolve_campus(campus)

        url = validate_metu_url(AVESIS_SEARCH_URL)
        direct_url = f"{url}?{urlencode({'q': q})}"
        resp = self._http.get(url, params={"q": q})
        resp.raise_for_status()
        items = self.parse_avesis_html(resp.text, base_url=str(resp.url), query=q, limit=cap)
        return {
            "query": q,
            "count": len(items),
            "results": items,
            "avesis_search_url": direct_url,
            "note": (
                "AVESİS sonuçlarının bir kısmı istemci tarafında (JS) yüklendiği için tam liste "
                "için `avesis_search_url` bağlantısını açabilir veya `search_openmetu_theses` ile "
                "tez/yayın taraması yapabilirsiniz."
                if not items
                else None
            ),
            "_meta": freshness_meta(direct_url, campus=resolved),
        }

    @staticmethod
    def parse_avesis_html(
        html: str,
        *,
        base_url: str,
        query: str,
        limit: int = 10,
    ) -> list[dict[str, str]]:
        """Extract matching researcher/publication links from AVESİS HTML."""
        soup = BeautifulSoup(html, "html.parser")
        tokens = [tok for tok in _fold_tr(query).split() if len(tok) >= 2]
        results: list[dict[str, str]] = []
        seen: set[str] = set()

        for a in soup.find_all("a", href=True):
            href = str(a["href"]).strip()
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            title = _clean(a.get_text(" ", strip=True))
            if len(title) < 4:
                continue
            folded = _fold_tr(f"{title} {href}")
            if tokens and not any(tok in folded for tok in tokens):
                continue
            abs_url = urljoin(base_url, href)
            if not abs_url.startswith("https://avesis.metu.edu.tr/") or abs_url in seen:
                continue
            if abs_url.rstrip("/") == "https://avesis.metu.edu.tr":
                continue
            seen.add(abs_url)
            results.append({"title": title[:160], "url": abs_url})
            if len(results) >= limit:
                break
        return results
