"""METU (ODTÜ) GPA/CGPA calculator (regulation-compliant) and live Academic Catalog lookup."""

from __future__ import annotations

import contextlib
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from mcp_metu.http_security import validate_metu_url
from mcp_metu.profile import Campus, freshness_meta, resolve_campus

CATALOG_COURSE_URL = "https://catalog.metu.edu.tr/course.php"
CATALOG_PROGRAM_URL = "https://catalog.metu.edu.tr/program.php"

# Official METU 4.00 grading scale (ODTÜ Lisans Eğitim-Öğretim Yönetmeliği)
METU_GRADE_POINTS: dict[str, float] = {
    "AA": 4.0,
    "BA": 3.5,
    "BB": 3.0,
    "CB": 2.5,
    "CC": 2.0,
    "DC": 1.5,
    "DD": 1.0,
    "FD": 0.5,
    "FF": 0.0,
    "NA": 0.0,
}

NON_GPA_GRADES: frozenset[str] = frozenset({"S", "U", "W", "EX", "I", "P", "NP", "NC"})

# Fast prefix -> 3-digit METU Academic Catalog department codes (Ankara & NCC)
DEPT_CATALOG_CODES: dict[str, tuple[str, ...]] = {
    # Ankara Engineering & Sciences & Social Sciences
    "CENG": ("571",),
    "EE": ("567",),
    "ME": ("569",),
    "CE": ("562",),
    "CHE": ("563",),
    "IE": ("568",),
    "AEE": ("572",),
    "METE": ("570",),
    "ENVE": ("560",),
    "FDE": ("573",),
    "GEOE": ("564",),
    "MINE": ("565",),
    "PETE": ("566",),
    "ES": ("561",),
    "MATH": ("236",),
    "PHYS": ("230",),
    "CHEM": ("234",),
    "STAT": ("237",),
    "BIO": ("238",),
    "GENE": ("238",),
    "PSY": ("233", "371"),
    "SOC": ("232",),
    "PHIL": ("241",),
    "HIST": ("240", "641"),
    "ECON": ("311",),
    "BA": ("312",),
    "IR": ("310",),
    "ADM": ("313",),
    "ARCH": ("120",),
    "CRP": ("121",),
    "ID": ("125",),
    "ENG": ("639",),
    "TURK": ("642",),
    # METU NCC (Kuzey Kıbrıs Kampüsü)
    "CNG": ("355",),
    "EEE": ("356",),
    "MECH": ("365",),
    "CVE": ("364",),
    "CHME": ("367",),
    "ASE": ("384",),
    "INE": ("388",),
    "SNG": ("389",),
    "CYB": ("392",),
    "PNGE": ("374",),
    "MAT": ("236", "357"),
    "BUS": ("353",),
    "ECO": ("352",),
    "PSIR": ("354",),
    "GPC": ("378",),
    "EFL": ("366",),
    "CTE": ("376",),
}

_COURSE_CODE_RE = re.compile(r"^\s*([A-Za-z]{2,5})\s*[- ]?\s*(\d{3,4})\s*$")
_SPACE_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def yok_4_to_100(gpa: float) -> float:
    """Convert a 4.00 METU GPA to the official YÖK 100-point equivalent (linear formula)."""
    clamped = max(0.0, min(4.0, gpa))
    if clamped < 1.0:
        return round(clamped * 30.0, 2)
    # Standard YÖK conversion table (1.00 -> 30.00, 2.00 -> 53.33, 3.00 -> 76.66, 4.00 -> 100.00)
    return round(30.0 + (clamped - 1.0) * (70.0 / 3.0), 2)


def classify_standing(gpa: float) -> str:
    """Classify METU academic standing based on semester/cumulative GPA."""
    if gpa >= 3.50:
        return "High Honor (Yüksek Şeref)"
    if gpa >= 3.00:
        return "Honor (Şeref)"
    if gpa >= 2.00:
        return "Satisfactory (Başarılı)"
    return "Probation / Unsatisfactory (Sınamalı / Başarısız)"


def calculate_metu_gpa(
    courses: list[dict[str, Any]],
    *,
    previous_cgpa: float | None = None,
    previous_credits: float = 0.0,
    target_cgpa: float | None = None,
    planned_next_credits: float | None = None,
) -> dict[str, Any]:
    """Calculate METU semester GPA, cumulative CGPA (with repeat replacement), and optional target plan.

    Each item in `courses` expects:
      - `name` or `code` (str, optional)
      - `credits` (float > 0)
      - `grade` (str: AA, BA, BB, CB, CC, DC, DD, FD, FF, NA, or non-GPA S/U/W/EX/I)
      - `previous_grade` (str, optional): if repeating a course from a previous semester,
        subtracts the old grade points from cumulative CGPA without double-counting credits.
    """
    if not courses:
        raise ValueError("courses list cannot be empty.")

    sem_points = 0.0
    sem_credits = 0.0
    repeat_old_points = 0.0
    repeat_credits = 0.0
    breakdown: list[dict[str, Any]] = []

    for idx, item in enumerate(courses, start=1):
        label = str(item.get("code") or item.get("name") or f"Course {idx}")
        credits = float(item.get("credits", 0))
        if credits <= 0:
            raise ValueError(f"{label}: credits must be positive (got {credits}).")

        grade_raw = str(item.get("grade", "")).strip().upper()
        if grade_raw in NON_GPA_GRADES:
            breakdown.append(
                {
                    "course": label,
                    "credits": credits,
                    "grade": grade_raw,
                    "points": None,
                    "counted_in_gpa": False,
                }
            )
            continue

        if grade_raw not in METU_GRADE_POINTS:
            valid = ", ".join((*METU_GRADE_POINTS.keys(), *sorted(NON_GPA_GRADES)))
            raise ValueError(f"{label}: invalid METU grade {grade_raw!r}. Valid: {valid}")

        gp = METU_GRADE_POINTS[grade_raw]
        sem_points += gp * credits
        sem_credits += credits

        prev_grade_raw = item.get("previous_grade")
        prev_gp: float | None = None
        if prev_grade_raw:
            pg = str(prev_grade_raw).strip().upper()
            if pg in METU_GRADE_POINTS:
                prev_gp = METU_GRADE_POINTS[pg]
                repeat_old_points += prev_gp * credits
                repeat_credits += credits

        breakdown.append(
            {
                "course": label,
                "credits": credits,
                "grade": grade_raw,
                "points": gp,
                "weighted_points": round(gp * credits, 2),
                "previous_grade": str(prev_grade_raw).upper() if prev_grade_raw else None,
                "counted_in_gpa": True,
            }
        )

    semester_gpa = round(sem_points / sem_credits, 2) if sem_credits > 0 else 0.0
    result: dict[str, Any] = {
        "semester_credits": round(sem_credits, 2),
        "semester_points": round(sem_points, 2),
        "semester_gpa": semester_gpa,
        "semester_yok_100": yok_4_to_100(semester_gpa),
        "semester_standing": classify_standing(semester_gpa),
        "courses": breakdown,
    }

    if previous_cgpa is not None and previous_credits > 0:
        if not (0.0 <= previous_cgpa <= 4.0):
            raise ValueError("previous_cgpa must be between 0.00 and 4.00.")
        cum_credits = previous_credits + sem_credits - repeat_credits
        cum_points = (previous_cgpa * previous_credits) - repeat_old_points + sem_points
        new_cgpa = round(cum_points / cum_credits, 2) if cum_credits > 0 else semester_gpa
        result["cumulative"] = {
            "previous_cgpa": round(previous_cgpa, 2),
            "previous_credits": round(previous_credits, 2),
            "repeated_credits_replaced": round(repeat_credits, 2),
            "total_credits": round(cum_credits, 2),
            "new_cgpa": new_cgpa,
            "new_yok_100": yok_4_to_100(new_cgpa),
            "standing": classify_standing(new_cgpa),
        }
        base_cgpa = new_cgpa
        base_credits = cum_credits
    else:
        base_cgpa = semester_gpa
        base_credits = sem_credits

    if target_cgpa is not None and planned_next_credits and planned_next_credits > 0:
        needed_points = target_cgpa * (base_credits + planned_next_credits) - (
            base_cgpa * base_credits
        )
        needed_gpa = round(needed_points / planned_next_credits, 2)
        result["target_plan"] = {
            "target_cgpa": round(target_cgpa, 2),
            "planned_next_credits": round(planned_next_credits, 2),
            "required_next_semester_gpa": needed_gpa,
            "achievable": 0.0 <= needed_gpa <= 4.0,
        }

    return result


def resolve_catalog_codes(course_code: str, *, campus: Campus = "ankara") -> list[str]:
    """Resolve a human course code (e.g. 'CENG 213' or 'CNG 223') or 7-digit catalog code to candidate 7-digit codes."""
    raw = course_code.strip()
    if re.fullmatch(r"\d{7}", raw):
        return [raw]
    m = _COURSE_CODE_RE.match(raw)
    if not m:
        raise ValueError(
            f"Invalid course code {course_code!r}. Use formats like 'CENG 213', 'CNG 223', 'EEE 281', or 7-digit '5710213'."
        )
    prefix = m.group(1).upper()
    num = m.group(2).zfill(4)

    # Campus-aware priority when prefix exists in both campuses (e.g., PSY)
    depts = list(DEPT_CATALOG_CODES.get(prefix, ()))
    if prefix == "PSY" and campus == "ncc":
        depts = ["371", "233"]
    if not depts:
        raise ValueError(
            f"Department prefix {prefix!r} is not in the quick catalog map. "
            "Pass the 7-digit METU catalog code directly (e.g. '5710213') or check catalog.metu.edu.tr."
        )
    return [f"{d}{num}" for d in depts]


class CourseCatalogClient:
    """Fetches official METU course details and prerequisites from catalog.metu.edu.tr."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "pratik-odtu/0.2.0"},
        )

    def close(self) -> None:
        self._http.close()

    def lookup_course(
        self,
        course_code: str,
        *,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """Look up a course in catalog.metu.edu.tr (works for both Ankara and NCC courses)."""
        resolved_campus: Campus = resolve_campus(campus)
        candidates = resolve_catalog_codes(course_code, campus=resolved_campus)

        last_url = ""
        for code7 in candidates:
            url = validate_metu_url(f"{CATALOG_COURSE_URL}?course_code={code7}")
            last_url = url
            resp = self._http.get(url)
            resp.raise_for_status()
            parsed = self.parse_course_html(resp.text, catalog_code=code7, source_url=str(resp.url))
            if parsed.get("title"):
                parsed["campus"] = resolved_campus
                parsed["_meta"] = freshness_meta(str(resp.url), campus=resolved_campus)
                return parsed

        raise LookupError(
            f"Course {course_code!r} was not found in METU Academic Catalog (checked: {last_url})."
        )

    @staticmethod
    def parse_course_html(
        html: str,
        *,
        catalog_code: str,
        source_url: str,
    ) -> dict[str, Any]:
        """Parse catalog.metu.edu.tr/course.php HTML into structured course metadata."""
        soup = BeautifulSoup(html, "html.parser")
        main = soup.find("div", class_="field-body") or soup.find("div", id="content") or soup.body
        lines = [_clean(ln) for ln in (main.get_text("\n") if main else "").splitlines()]
        lines = [ln for ln in lines if ln]

        title = ""
        for i, ln in enumerate(lines):
            if ln == "Courses" and i + 1 < len(lines):
                title = lines[i + 1]
                break

        def _after(label: str) -> str:
            for i, ln in enumerate(lines):
                if ln.lower().startswith(label.lower()) and i + 1 < len(lines):
                    return lines[i + 1]
            return ""

        prereqs: list[str] = []
        in_prereq = False
        description = ""
        for i, ln in enumerate(lines):
            low = ln.lower()
            if low.startswith("prerequisite:"):
                in_prereq = True
                continue
            if low == "course content":
                in_prereq = False
                if i + 1 < len(lines):
                    description = lines[i + 1]
                continue
            if in_prereq:
                if low.startswith("the course set above") or low.startswith("offered"):
                    in_prereq = False
                elif ln not in {"Set 1:", "Set 2:", "and", "or"}:
                    prereqs.append(ln)

        return {
            "catalog_code": catalog_code,
            "title": title,
            "metu_credit": _after("METU Credit"),
            "ects_credit": _after("ECTS Credit"),
            "department": _after("Department:"),
            "language": _after("Language of Instruction:"),
            "level": _after("Level of Study:"),
            "offered_semester": _after("Offered Semester:"),
            "prerequisites": prereqs,
            "description": description,
            "source_url": source_url,
        }

    def get_program_curriculum(
        self,
        program: str,
        *,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """Fetch the 8-semester official curriculum from catalog.metu.edu.tr/program.php."""
        resolved: Campus = resolve_campus(campus)
        raw = program.strip()
        if re.fullmatch(r"\d{3}", raw):
            prog_code = raw
        else:
            candidates = resolve_catalog_codes(f"{raw} 100", campus=resolved)
            prog_code = candidates[0][:3]

        url = validate_metu_url(f"{CATALOG_PROGRAM_URL}?fac_prog={prog_code}")
        resp = self._http.get(url)
        resp.raise_for_status()
        semesters = self.parse_curriculum_html(resp.text)
        total_courses = sum(len(s["courses"]) for s in semesters)
        return {
            "campus": resolved,
            "program_code": prog_code,
            "semester_count": len(semesters),
            "total_courses": total_courses,
            "semesters": semesters,
            "_meta": freshness_meta(str(resp.url), campus=resolved),
        }

    @staticmethod
    def parse_curriculum_html(html: str) -> list[dict[str, Any]]:
        """Parse semester-by-semester curriculum tables from catalog.metu.edu.tr/program.php."""
        soup = BeautifulSoup(html, "html.parser")
        semesters: list[dict[str, Any]] = []
        sem_idx = 0

        for table in soup.find_all("table"):
            rows = table.find_all("tr")
            if len(rows) <= 1:
                continue
            headers = [
                _clean(c.get_text(" ", strip=True)).lower() for c in rows[0].find_all(["th", "td"])
            ]
            if not ("course code" in headers and "course name" in headers):
                continue
            sem_idx += 1
            courses: list[dict[str, str]] = []
            for row in rows[1:]:
                cols = [_clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])]
                if len(cols) >= 2 and cols[0] and cols[1]:
                    if cols[0].lower().startswith("total"):
                        continue
                    courses.append(
                        {
                            "code": cols[0],
                            "name": cols[1],
                            "metu_credit": cols[2] if len(cols) > 2 else "",
                            "ects": cols[5] if len(cols) > 5 else "",
                        }
                    )
            if courses:
                semesters.append({"semester": sem_idx, "courses": courses})
        return semesters

    def get_prerequisite_tree(
        self,
        course_code: str,
        *,
        campus: str | None = None,
        max_depth: int = 3,
    ) -> dict[str, Any]:
        """Recursively build the official prerequisite tree for a course (cycle-safe)."""
        resolved: Campus = resolve_campus(campus)
        visited: set[str] = set()

        def _walk(code: str, depth: int) -> dict[str, Any]:
            try:
                info = self.lookup_course(code, campus=resolved)
            except Exception:
                return {"code": code, "title": "", "prerequisites": []}
            cat_code = info["catalog_code"]
            node: dict[str, Any] = {
                "catalog_code": cat_code,
                "title": info.get("title", ""),
                "metu_credit": info.get("metu_credit", ""),
                "ects_credit": info.get("ects_credit", ""),
                "prerequisites": [],
            }
            if depth >= max_depth or cat_code in visited:
                return node
            visited.add(cat_code)
            for p_raw in info.get("prerequisites", []):
                m = re.search(r"\b\d{7}\b", str(p_raw))
                if m:
                    node["prerequisites"].append(_walk(m.group(0), depth + 1))
                else:
                    node["prerequisites"].append({"raw": str(p_raw), "prerequisites": []})
            return node

        tree = _walk(course_code, 0)
        return {
            "campus": resolved,
            "query": course_code,
            "tree": tree,
            "_meta": freshness_meta(CATALOG_COURSE_URL, campus=resolved),
        }

    def check_course_eligibility(
        self,
        course_code: str,
        passed_courses: list[str],
        *,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """Check whether a student's passed courses satisfy the official prerequisites for `course_code`."""
        resolved: Campus = resolve_campus(campus)
        info = self.lookup_course(course_code, campus=resolved)

        passed_codes7: set[str] = set()
        for pc in passed_courses:
            with contextlib.suppress(ValueError):
                passed_codes7.update(resolve_catalog_codes(pc, campus=resolved))

        required_codes: list[str] = []
        for p_raw in info.get("prerequisites", []):
            required_codes.extend(re.findall(r"\b\d{7}\b", str(p_raw)))

        satisfied = [c for c in required_codes if c in passed_codes7]
        missing = [c for c in required_codes if c not in passed_codes7]
        return {
            "campus": resolved,
            "course": info.get("title") or course_code,
            "catalog_code": info.get("catalog_code"),
            "eligible": len(missing) == 0,
            "required_prerequisites": required_codes,
            "satisfied": satisfied,
            "missing": missing,
            "note": (
                "Önkoşul kontrolü resmi catalog.metu.edu.tr kaydına göredir; eşdeğer/consent "
                "istisnaları için danışmanınıza ve SAIS ekranına teyit edin."
            ),
            "_meta": info.get("_meta"),
        }
