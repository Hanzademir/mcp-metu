"""Read-only METU SAIS / OIBS client (oibs2.metu.edu.tr) with a strict hard-coded security firewall.

SECURITY FIREWALL GUARANTEE:
This module enforces a strict ALLOWLIST of read-only SAIS programs (64, 178) and a
DENYLIST of destructive actions. It CANNOT and WILL NEVER perform registration
cancellation (kayıt silme / Program 269), leave of absence / registration freeze
(kayıt dondurma), course add/drop/withdraw, petition submission, or personal data edits.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from mcp_metu.academics import resolve_catalog_codes
from mcp_metu.credentials import Credentials, load_credentials
from mcp_metu.http_security import SecurityError, validate_metu_url
from mcp_metu.profile import Campus, freshness_meta, resolve_campus

OIBS2_BASE_URL = "https://oibs2.metu.edu.tr"
STUDENT_PORTAL_BASE_URL = "https://student.metu.edu.tr"

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# STRICT READ-ONLY ALLOWLIST — only these SAIS paths may ever be requested
ALLOWED_SAIS_PATHS: dict[str, frozenset[str]] = {
    "oibs2.metu.edu.tr": frozenset(
        {
            "/View_Program_Course_Details_64/",
            "/View_Program_Course_Details_64/main.php",
            "/View_Student_Course_Categories_178/",
            "/View_Student_Course_Categories_178/main.php",
        }
    ),
    "student.metu.edu.tr": frozenset(
        {
            "/sso/backend/request/user/signin",
            "/portal/backend/request/route/get_content",
            "/portal/content.php",
            "/proxy/Student_Information/main.php",
            "/proxy//Student_Information/main.php",
            "/proxy/Student_Information/get.php",
        }
    ),
}

# Only Program 61 (Student Information / Unofficial Transcript) may be opened via Student Portal SSO
ALLOWED_PORTAL_APP_CODES: frozenset[int] = frozenset({61})

# Explicit registry of forbidden/critical SAIS operations for clear user refusal messages
FORBIDDEN_SAIS_OPERATIONS: dict[str, str] = {
    "269": "Kayıt Silme / İptal (Registration Cancellation)",
    "60": "Etkileşimli Ders Kayıt / Ekle-Sil / Çekilme (Interactive Registration / Drop / Withdraw)",
    "243": "Çift Anadal / Yandal Başvurusu (Double Major / Minor Application)",
    "247": "Yatay Geçiş Başvurusu (Transfer Application)",
    "167": "Burs Başvurusu (Scholarship Application)",
    "19": "Adres / Kişisel Bilgi Güncelleme (Address & Personal Info Update)",
    "71": "Danışman Atama / Değiştirme (Advisor Assignment)",
    "92": "Resmi Transkript Başvurusu (Official Transcript Application)",
    "93": "Resmi Öğrenci Belgesi Başvurusu (Official Student Certificate Application)",
    "205": "İkamet İzni Başvurusu (Residence Permit Application)",
    "168": "Ders Değerlendirme Anketi Gönderimi (Course Evaluation Submission)",
    "640": "Değişim Öğrencisi Kaydı (Exchange Registration)",
}

_FORBIDDEN_KEYWORDS_RE = re.compile(
    r"(?:cancel|delete|remove|drop|withdraw|freeze|suspend|dondur|sil|iptal|cekil|çekil|"
    r"kayit_sil|kayit_dondur|registration_cancel|update_address|submit_application)",
    re.IGNORECASE,
)

_SPACE_RE = re.compile(r"\s+")


class SaisError(RuntimeError):
    """Base error for METU SAIS / OIBS requests."""


class SaisFirewallError(SecurityError):
    """Raised whenever a request attempts to touch a forbidden or non-allowlisted SAIS operation."""


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def enforce_sais_firewall(url: str, *, payload: dict[str, Any] | None = None) -> str:
    """Enforce the strict read-only SAIS firewall BEFORE any HTTP request is made.

    Raises:
        SaisFirewallError: If the host, path, or payload violates the read-only allowlist.
    """
    try:
        validated = validate_metu_url(url)
    except SecurityError as exc:
        raise SaisFirewallError(f"SAIS Güvenlik Duvarı engelledi: {exc}") from exc
    parsed = urlparse(validated)
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_SAIS_PATHS:
        raise SaisFirewallError(
            f"SAIS Güvenlik Duvarı engelledi: yalnızca oibs2.metu.edu.tr ve student.metu.edu.tr izinli (gelen: {host})."
        )

    path = parsed.path or "/"
    # Explicit check for known critical/destructive SAIS programs
    for prog_id, label in FORBIDDEN_SAIS_OPERATIONS.items():
        if f"_{prog_id}" in path or f"/{prog_id}" in path:
            raise SaisFirewallError(
                f"SAIS Güvenlik Duvarı engelledi: '{label}' (Program {prog_id}) kritik bir işlemdir. "
                "metu-mcp asla kayıt silme, kayıt dondurma, ders ekleme/bırakma veya başvuru işlemi yapmaz. "
                "Bu işlemi yalnızca kendin https://student.metu.edu.tr/ üzerinden yapabilirsin."
            )

    if path not in ALLOWED_SAIS_PATHS[host]:
        raise SaisFirewallError(
            f"SAIS Güvenlik Duvarı engelledi: '{path}' salt-okunur izin listesinde (allowlist) değil. "
            "metu-mcp yalnızca güvenli okuma ekranlarına (Program 61, 64 ve 178) erişebilir."
        )

    if host == "student.metu.edu.tr" and path == "/portal/backend/request/route/get_content":
        app_code = payload.get("app") if payload else None
        if app_code not in ALLOWED_PORTAL_APP_CODES:
            label = FORBIDDEN_SAIS_OPERATIONS.get(str(app_code), f"Program {app_code}")
            raise SaisFirewallError(
                f"SAIS Güvenlik Duvarı engelledi: '{label}' (app={app_code}) izinli değil. "
                "Student Portal üzerinden yalnızca salt-okunur Program 61 (Transkript / Öğrenci Bilgisi) açılabilir."
            )

    if payload:
        for k, v in payload.items():
            key_s = str(k)
            val_s = str(v)
            if _FORBIDDEN_KEYWORDS_RE.search(key_s) or _FORBIDDEN_KEYWORDS_RE.search(val_s):
                raise SaisFirewallError(
                    f"SAIS Güvenlik Duvarı engelledi: istek parametresi ('{key_s}') "
                    "yasaklı/değişiklik içeren bir işlem anahtar kelimesi barındırıyor."
                )

    return validated


def get_sais_security_policy() -> dict[str, Any]:
    """Return a transparent summary of the SAIS read-only security firewall."""
    return {
        "mode": "STRICT_READ_ONLY",
        "allowed_operations": [
            "Program 61 (Student Information — Transkript): Öğrencinin dönemlik ders notları, GPA/CGPA özeti ve gayriresmi transkript PDF indirme.",
            "Program 64 (View Program Course Details): Dönemlik açılan dersler, şubeler, hocalar, ders saatleri ve önkoşullar (Ankara + Kıbrıs / NCC).",
            "Program 178 (View Student Course Categories): Öğrencinin aldığı/alması gereken MUST, Technical Elective, Non-Technical Elective ve Free Elective ders kategorileri.",
        ],
        "permanently_blocked_operations": [
            "Kayıt dondurma (Leave of absence / registration freeze)",
            "Kayıt silme / iptal (Program 269 — Registration Cancellation)",
            "Ders ekleme, bırakma, dersten çekilme (Interactive Registration / Add-Drop / Withdraw)",
            "Yatay geçiş, ÇAP/Yandal, burs veya resmi belge başvurusu gönderme",
            "Adres, telefon, şifre, danışman veya kişisel bilgi değiştirme",
        ],
        "manual_portal_url": "https://student.metu.edu.tr/",
        "note": (
            "Bu kısıtlama kod seviyesinde sabit bir güvenlik duvarı (allowlist + denylist) olarak "
            "uygulanır; herhangi bir prompt veya parametre ile devre dışı bırakılamaz."
        ),
    }


def parse_program64_options_html(html: str) -> dict[str, list[dict[str, str]]]:
    """Parse departments and semesters from SAIS Program 64 landing page."""
    soup = BeautifulSoup(html, "html.parser")
    departments: list[dict[str, str]] = []
    for opt in soup.select("select[name='select_dept'] option"):
        val = str(opt.get("value") or "").strip()
        label = _clean(opt.get_text(" ", strip=True))
        if val:
            is_ncc = (
                "kıbrıs" in label.lower() or "kibris" in label.lower() or "ncc" in label.lower()
            )
            departments.append(
                {
                    "code": val,
                    "name": label,
                    "campus": "ncc" if is_ncc else "ankara",
                }
            )

    semesters: list[dict[str, str]] = []
    for opt in soup.select("select[name='select_semester'] option"):
        val = str(opt.get("value") or "").strip()
        label = _clean(opt.get_text(" ", strip=True))
        if val:
            semesters.append({"code": val, "name": label})

    return {"departments": departments, "semesters": semesters}


def parse_program64_courses_html(html: str) -> list[dict[str, str]]:
    """Parse offered course rows from SAIS Program 64 course list table."""
    soup = BeautifulSoup(html, "html.parser")
    courses: list[dict[str, str]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) <= 1:
            continue
        headers = [
            _clean(c.get_text(" ", strip=True)).lower() for c in rows[0].find_all(["th", "td"])
        ]
        if not ("code" in headers and "name" in headers):
            continue
        for row in rows[1:]:
            cols = [_clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])]
            if len(cols) >= 6 and re.fullmatch(r"\d{7}", cols[1]):
                courses.append(
                    {
                        "catalog_code": cols[1],
                        "name": cols[2],
                        "ects": cols[3],
                        "credit": cols[4],
                        "level": cols[5],
                        "type": cols[6] if len(cols) > 6 else "",
                    }
                )
        if courses:
            break
    return courses


def parse_program64_course_detail_html(html: str) -> dict[str, Any]:
    """Parse course metadata and sections (instructors + schedule slots) from SAIS Program 64 detail page."""
    soup = BeautifulSoup(html, "html.parser")
    info: dict[str, Any] = {
        "department": "",
        "semester": "",
        "catalog_code": "",
        "course_name": "",
        "credit": "",
        "sections": [],
    }

    for table in soup.find_all("table"):
        text = _clean(table.get_text(" ", strip=True))
        if "Course Code:" in text and "Course Name:" in text:
            for cell in table.find_all(["th", "td"]):
                ct = _clean(cell.get_text(" ", strip=True))
                if ct.startswith("Department"):
                    info["department"] = ct.split(":", 1)[-1].strip()
                elif ct.startswith("Semester"):
                    info["semester"] = ct.split(":", 1)[-1].strip()
                elif ct.startswith("Course Code"):
                    info["catalog_code"] = ct.split(":", 1)[-1].strip()
                elif ct.startswith("Course Name"):
                    info["course_name"] = ct.split(":", 1)[-1].strip()
                elif ct.startswith("Credit"):
                    info["credit"] = ct.split(":", 1)[-1].strip()
            break

    # Extract section rows (each top-level row containing an instructor & nested time-slot table)
    sections: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr", recursive=False)
        if not rows and table.find("tbody"):
            rows = table.find("tbody").find_all("tr", recursive=False)
        if not rows:
            continue
        first_cells = [
            _clean(c.get_text(" ", strip=True)).lower()
            for c in rows[0].find_all(["th", "td"], recursive=False)
        ]
        if not any("instructor" in c for c in first_cells):
            continue

        sec_idx = 0
        for row in rows[1:]:
            tds = row.find_all("td", recursive=False)
            if len(tds) < 3:
                continue
            btn = tds[0].find("input", {"type": "submit"})
            sec_num = (
                str(btn.get("value")).strip()
                if btn and btn.get("value")
                else _clean(tds[0].get_text(" ", strip=True))
            )
            inst1 = _clean(tds[1].get_text(" ", strip=True))
            inst2 = _clean(tds[2].get_text(" ", strip=True))
            if not inst1 and not sec_num:
                continue
            sec_idx += 1
            slots: list[dict[str, str]] = []
            for nested in row.find_all("table"):
                for sr in nested.find_all("tr"):
                    sc = [_clean(c.get_text(" ", strip=True)) for c in sr.find_all("td")]
                    if len(sc) >= 3 and sc[0] and sc[1]:
                        slots.append(
                            {
                                "day": sc[0],
                                "start": sc[1],
                                "end": sc[2],
                                "classroom": sc[3] if len(sc) > 3 else "",
                            }
                        )
            sections.append(
                {
                    "section": sec_num or str(sec_idx),
                    "instructor_1": inst1,
                    "instructor_2": inst2,
                    "schedule": slots,
                }
            )
        if sections:
            break

    info["sections"] = sections
    return info


def parse_program178_categories_html(html: str) -> list[dict[str, str]]:
    """Parse course category rows from SAIS Program 178."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, str]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) <= 1:
            continue
        headers = [
            _clean(c.get_text(" ", strip=True)).lower() for c in rows[0].find_all(["th", "td"])
        ]
        if not any("course" in h or "code" in h or "ders" in h for h in headers):
            continue
        for row in rows[1:]:
            cols = [_clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])]
            if len(cols) >= 2 and any(cols):
                entry = {
                    headers[i] if i < len(headers) and headers[i] else f"col_{i}": cols[i]
                    for i in range(len(cols))
                }
                results.append(entry)
        if results:
            break
    return results


def parse_program61_transcript_html(html: str) -> dict[str, Any]:
    """Parse SAIS Program 61 #studentTranscript HTML into structured semesters, courses, and GPA/CGPA."""
    soup = BeautifulSoup(html, "html.parser")
    tr_div = soup.find(id="studentTranscript") or soup

    program_label = ""
    for a in tr_div.find_all("a"):
        t = _clean(a.get_text(" ", strip=True))
        if "UNDERGRADUATE" in t.upper() or "GRADUATE" in t.upper() or "MAJOR" in t.upper():
            program_label = t
            break

    semesters: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    latest_cgpa: str | None = None

    for table in tr_div.find_all("table"):
        for row in table.find_all("tr"):
            cols = [_clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])]
            non_empty = [c for c in cols if c]
            if not non_empty:
                continue

            joined = " ".join(non_empty)
            low = joined.lower()
            if "course code" in low and "course name" in low:
                continue

            # Semester header row (e.g. "2025-2026 Fall" or "2026-2027 Spring")
            if len(non_empty) == 1 and re.search(r"20\d{2}\s*[-–]\s*20\d{2}", non_empty[0]):
                current = {
                    "semester": non_empty[0],
                    "courses": [],
                    "gpa": None,
                    "cgpa": None,
                    "summary_lines": [],
                }
                semesters.append(current)
                continue

            # GPA / CGPA / Standing summary row
            if "gpa" in low or "cgpa" in low or "standing" in low or "total" in low:
                m_gpa = re.search(r"\bGPA\s*[:=]?\s*(\d+[.,]\d+)", joined, re.IGNORECASE)
                m_cgpa = re.search(r"\bCGPA\s*[:=]?\s*(\d+[.,]\d+)", joined, re.IGNORECASE)
                if current is not None:
                    if m_gpa:
                        current["gpa"] = m_gpa.group(1).replace(",", ".")
                    if m_cgpa:
                        current["cgpa"] = m_cgpa.group(1).replace(",", ".")
                        latest_cgpa = current["cgpa"]
                    current["summary_lines"].append(joined)
                elif m_cgpa:
                    latest_cgpa = m_cgpa.group(1).replace(",", ".")
                continue

            # Course row: [Course Code, Course Name, METU Credit, Grade, Total Credit, ECTS]
            if len(cols) >= 4 and re.match(r"^[A-Z]{2,5}\s*\d{3,4}", cols[0].upper()):
                if current is None:
                    current = {
                        "semester": "General",
                        "courses": [],
                        "gpa": None,
                        "cgpa": None,
                        "summary_lines": [],
                    }
                    semesters.append(current)
                current["courses"].append(
                    {
                        "code": cols[0],
                        "name": cols[1],
                        "metu_credit": cols[2].replace(",", "."),
                        "grade": cols[3],
                        "total_credit": cols[4].replace(",", ".") if len(cols) > 4 else "",
                        "ects": cols[5].replace(",", ".") if len(cols) > 5 else "",
                    }
                )

    return {
        "program": program_label,
        "latest_cgpa": latest_cgpa,
        "semesters": semesters,
    }


class MetuSaisClient:
    """Strictly read-only METU SAIS / OIBS client protected by `enforce_sais_firewall`."""

    def __init__(
        self,
        *,
        credentials: Credentials | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._creds = credentials
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "metu-mcp/0.2.0"},
        )

    def close(self) -> None:
        self._http.close()

    def _safe_get(self, path: str) -> httpx.Response:
        url = enforce_sais_firewall(f"{OIBS2_BASE_URL}{path}")
        resp = self._http.get(url)
        resp.raise_for_status()
        return resp

    def _safe_post(self, path: str, data: dict[str, Any]) -> httpx.Response:
        url = enforce_sais_firewall(f"{OIBS2_BASE_URL}{path}", payload=data)
        resp = self._http.post(url, data=data)
        resp.raise_for_status()
        return resp

    def list_departments_and_semesters(
        self,
        *,
        campus: str | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        """List SAIS departments and semesters from Program 64 (filtered by active campus)."""
        resolved: Campus = resolve_campus(campus)
        resp = self._safe_get("/View_Program_Course_Details_64/")
        parsed = parse_program64_options_html(resp.text)

        depts = [d for d in parsed["departments"] if d["campus"] == resolved]
        if query:
            q = query.strip().lower()
            depts = [d for d in depts if q in d["name"].lower() or q in d["code"]]

        return {
            "campus": resolved,
            "semesters": parsed["semesters"][:8],
            "department_count": len(depts),
            "departments": depts,
            "_meta": freshness_meta(str(resp.url), campus=resolved),
        }

    def list_offered_courses(
        self,
        department: str,
        *,
        semester: str | None = None,
        query: str | None = None,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """List offered courses for a department and semester from SAIS Program 64.

        `department` can be a 3-digit department code (e.g. '355', '571') or a keyword/prefix
        like 'CNG', 'CENG', 'EEE', 'Computer Engineering'.
        """
        resolved: Campus = resolve_campus(campus)
        landing = self._safe_get("/View_Program_Course_Details_64/")
        opts = parse_program64_options_html(landing.text)

        dept_code = self._resolve_dept_code(department, opts["departments"], campus=resolved)
        sem_code = (
            semester.strip()
            if semester
            else (opts["semesters"][0]["code"] if opts["semesters"] else "20261")
        )

        resp = self._safe_post(
            "/View_Program_Course_Details_64/main.php",
            {
                "select_dept": dept_code,
                "select_semester": sem_code,
                "submit_CourseList": "Submit",
                "hidden_redir": "Login",
            },
        )
        courses = parse_program64_courses_html(resp.text)
        if query:
            q = query.strip().lower()
            courses = [c for c in courses if q in c["name"].lower() or q in c["catalog_code"]]

        return {
            "campus": resolved,
            "department_code": dept_code,
            "semester": sem_code,
            "count": len(courses),
            "courses": courses,
            "_meta": freshness_meta(str(resp.url), campus=resolved),
        }

    def get_course_sections(
        self,
        course_code: str,
        *,
        semester: str | None = None,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """Fetch section list, instructors, and weekly schedule for a course from SAIS Program 64."""
        resolved: Campus = resolve_campus(campus)
        candidates = resolve_catalog_codes(course_code, campus=resolved)
        code7 = candidates[0]
        dept_code = code7[:3]

        landing = self._safe_get("/View_Program_Course_Details_64/")
        opts = parse_program64_options_html(landing.text)
        sem_code = (
            semester.strip()
            if semester
            else (opts["semesters"][0]["code"] if opts["semesters"] else "20261")
        )

        # Step 1: load department course list (required by OIBS2 session state)
        self._safe_post(
            "/View_Program_Course_Details_64/main.php",
            {
                "select_dept": dept_code,
                "select_semester": sem_code,
                "submit_CourseList": "Submit",
                "hidden_redir": "Login",
            },
        )
        # Step 2: fetch read-only Course Info (sections + schedule)
        detail_resp = self._safe_post(
            "/View_Program_Course_Details_64/main.php",
            {
                "text_course_code": code7,
                "SubmitCourseInfo": "Course Info",
                "hidden_redir": "Course_List",
            },
        )
        detail = parse_program64_course_detail_html(detail_resp.text)
        detail["campus"] = resolved
        detail["_meta"] = freshness_meta(str(detail_resp.url), campus=resolved)
        return detail

    def get_student_course_categories(
        self,
        *,
        program_type: str = "MAJOR",
        category: str = "MUST COURSE",
    ) -> dict[str, Any]:
        """Read-only lookup of the authenticated student's course categories via SAIS Program 178."""
        creds = self._creds or load_credentials()
        if not (creds.username and creds.password):
            raise SaisError(
                "SAIS Program 178 için ODTÜ kullanıcı adı ve şifresi gerekli (`metu-mcp setup` çalıştırın)."
            )

        g0 = self._safe_get("/View_Student_Course_Categories_178/")
        s0 = BeautifulSoup(g0.text, "html.parser")
        login_payload = {
            str(i.get("name")): str(i.get("value") or "")
            for i in s0.find_all("input", {"type": "hidden"})
            if i.get("name")
        }
        login_payload.update(
            {
                "text_usercode": creds.username,
                "text_password": creds.password,
                "submit_auth": "Login",
            }
        )
        g1 = self._safe_post("/View_Student_Course_Categories_178/main.php", login_payload)
        s1 = BeautifulSoup(g1.text, "html.parser")

        # Find exact select names & option values dynamically
        form_data = {
            str(i.get("name")): str(i.get("value") or "")
            for i in s1.find_all("input", {"type": "hidden"})
            if i.get("name")
        }
        for sel in s1.find_all("select"):
            sname = str(sel.get("name") or "")
            if not sname:
                continue
            target = (
                program_type.strip().upper()
                if "prog" in sname.lower()
                else category.strip().upper()
            )
            chosen = ""
            for opt in sel.find_all("option"):
                val = str(opt.get("value") or "").strip()
                txt = _clean(opt.get_text(" ", strip=True)).upper()
                if val and (target in txt or target == val.upper()):
                    chosen = val
                    break
            if chosen:
                form_data[sname] = chosen

        sub_btn = s1.find("input", {"type": "submit"})
        if sub_btn and sub_btn.get("name"):
            form_data[str(sub_btn["name"])] = str(sub_btn.get("value") or "Submit")

        g2 = self._safe_post("/View_Student_Course_Categories_178/main.php", form_data)
        rows = parse_program178_categories_html(g2.text)
        resolved = resolve_campus()
        return {
            "program_type": program_type.upper(),
            "category": category.upper(),
            "count": len(rows),
            "courses": rows,
            "_meta": freshness_meta(str(g2.url), campus=resolved),
        }

    def get_transcript(
        self,
        *,
        semester: str | None = None,
        download_pdf: bool = False,
        output_path: str | Path | None = None,
    ) -> dict[str, Any]:
        """Read-only: Fetch the student's SAIS unofficial transcript (Program 61) and optional PDF."""
        creds = self._creds or load_credentials()
        if not (creds.username and creds.password):
            raise SaisError(
                "SAIS Transkript (Program 61) için ODTÜ kullanıcı adı ve şifresi gerekli (`metu-mcp setup` çalıştırın)."
            )

        signin_url = enforce_sais_firewall(
            f"{STUDENT_PORTAL_BASE_URL}/sso/backend/request/user/signin"
        )
        r_auth = self._http.post(
            signin_url,
            json={"username": creds.username, "password": creds.password},
        )
        r_auth.raise_for_status()
        token = r_auth.headers.get("token")
        if not token:
            raise SaisError("SAIS SSO girişi başarısız; kullanıcı adı veya şifreyi kontrol edin.")

        content_req_payload = {"app": 61, "additionalInfo": False}
        get_content_url = enforce_sais_firewall(
            f"{STUDENT_PORTAL_BASE_URL}/portal/backend/request/route/get_content",
            payload=content_req_payload,
        )
        r_pkg = self._http.post(
            get_content_url,
            headers={"token": token},
            json=content_req_payload,
        )
        r_pkg.raise_for_status()
        pkg = r_pkg.json().get("pkg")
        if not pkg:
            raise SaisError("SAIS Program 61 paketi alınamadı.")

        pkg_url = enforce_sais_firewall(f"{STUDENT_PORTAL_BASE_URL}/portal/content.php?pkg={pkg}")
        r_bridge = self._http.get(pkg_url)
        r_bridge.raise_for_status()

        bridge_soup = BeautifulSoup(r_bridge.text, "html.parser")
        bridge_form = bridge_soup.find("form")
        if bridge_form is None:
            raise SaisError("SAIS Program 61 geçiş formu bulunamadı.")

        action_url = enforce_sais_firewall(
            urljoin(str(r_bridge.url), str(bridge_form.get("action") or ""))
        )
        bridge_payload = {
            str(i["name"]): str(i.get("value") or "")
            for i in bridge_form.find_all("input")
            if i.get("name")
        }
        r_main = self._http.post(action_url, data=bridge_payload)
        r_main.raise_for_status()

        parsed = parse_program61_transcript_html(r_main.text)
        semesters = parsed["semesters"]
        if semester:
            sq = semester.strip().lower()
            semesters = [s for s in semesters if sq in s["semester"].lower()]

        pdf_saved_path: str | None = None
        if download_pdf:
            soup_main = BeautifulSoup(r_main.text, "html.parser")
            tr_div = soup_main.find(id="studentTranscript")
            pdf_form = None
            if tr_div:
                for f in tr_div.find_all("form"):
                    if f.find("input", {"name": "submit_pdf"}):
                        pdf_form = f
                        break
            if pdf_form is not None:
                pdf_action = enforce_sais_firewall(
                    urljoin(str(r_main.url), str(pdf_form.get("action") or "main.php"))
                )
                pdf_data = {
                    str(i["name"]): str(i.get("value") or "")
                    for i in pdf_form.find_all("input", {"type": "hidden"})
                    if i.get("name")
                }
                pdf_data.update(
                    {
                        "submit_pdf": "PDF",
                        "textEctsCheck": "on",
                        "textCourseCategoryCheck": "on",
                    }
                )
                enforce_sais_firewall(pdf_action, payload=pdf_data)
                r_pdf = self._http.post(pdf_action, data=pdf_data)
                r_pdf.raise_for_status()
                if r_pdf.content.startswith(b"%PDF"):
                    target = (
                        Path(output_path).expanduser()
                        if output_path
                        else (Path.home() / ".mcp-metu" / "downloads" / "metu_transcript.pdf")
                    )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(r_pdf.content)
                    pdf_saved_path = str(target)

        resolved = resolve_campus()
        return {
            "program": parsed["program"],
            "semester_count": len(semesters),
            "total_courses": sum(len(s["courses"]) for s in semesters),
            "latest_cgpa": parsed["latest_cgpa"],
            "semesters": semesters,
            "pdf_saved_path": pdf_saved_path,
            "note": "Gayriresmi SAIS transkriptidir (Program 61 — salt-okunur). Resmi belge için e-Devlet veya ÖİDB kullanın.",
            "_meta": freshness_meta(f"{STUDENT_PORTAL_BASE_URL}/portal/", campus=resolved),
        }

    @staticmethod
    def _resolve_dept_code(
        department: str,
        departments: list[dict[str, str]],
        *,
        campus: Campus,
    ) -> str:
        raw = department.strip()
        if re.fullmatch(r"\d{3}", raw):
            return raw

        # Try prefix like 'CNG', 'CENG', 'EEE', 'MAT'
        try:
            codes = resolve_catalog_codes(f"{raw} 100", campus=campus)
            if codes:
                return codes[0][:3]
        except ValueError:
            pass

        q = raw.lower()
        campus_depts = [d for d in departments if d["campus"] == campus]
        for pool in (campus_depts, departments):
            for d in pool:
                if q in d["name"].lower():
                    return d["code"]

        raise ValueError(
            f"SAIS department {department!r} not found. Pass a 3-digit code (e.g. '355' for NCC CNG, '571' for Ankara CENG) "
            "or run `sais_list_departments` first."
        )
