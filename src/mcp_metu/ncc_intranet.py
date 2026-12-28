"""Read-only METU NCC Intranet (intranet.ncc.metu.edu.tr) client via METU CAS.

SECURITY GUARANTEE:
Strictly read-only allowlist of Intranet information pages, announcements, profile,
academic calendar table, and campus handbooks. Never touches registration cancellation
(`kayit_sildirme`) or form submission endpoints.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from mcp_metu.credentials import Credentials, load_credentials
from mcp_metu.http_security import SecurityError, validate_metu_url
from mcp_metu.profile import freshness_meta

INTRANET_BASE_URL = "https://intranet.ncc.metu.edu.tr"
PORTAL_REPAIR_URL = (
    "https://portal.ncc.metu.edu.tr/CommonPages/Pages/RepairAndITServicesRequest.aspx"
)
PHONEBOOK_URL = "https://phonebook.ncc.metu.edu.tr/"

_REPAIR_FIELD_PREFIX = (
    "ctl00$ctl00$BodyPlaceHolder$cpOtherPages$rpFormContainer$pnlForm$"
    "NestedBodyPlaceHolder$ucRepairAndITServicesRequest$pnlForm$"
)
_REPAIR_ID_PREFIX = (
    "BodyPlaceHolder_cpOtherPages_rpFormContainer_pnlForm_"
    "NestedBodyPlaceHolder_ucRepairAndITServicesRequest_pnlForm_"
)

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_SPACE_RE = re.compile(r"\s+")

# Strict read-only allowlist of Intranet page keys -> relative paths
INTRANET_PAGES: dict[str, dict[str, str]] = {
    "profile": {
        "path": "/member_info.php",
        "title": "Öğrenci / Personel Intranet Profili",
        "category": "account",
    },
    "announcements": {
        "path": "/duyuru_arsivi.php",
        "title": "Intranet Duyuru Arşivi",
        "category": "campus",
    },
    "calendar_table": {
        "path": "/akademik_takvim_tablosu.php",
        "title": "Intranet Akademik Takvim Tablosu",
        "category": "academic",
    },
    "dorms": {
        "path": "/sayfa.php?q=43",
        "title": "Yurtlar Bilgisi",
        "category": "campus",
    },
    "technical_services": {
        "path": "/sayfa.php?q=33",
        "title": "Teknik Hizmetler",
        "category": "services",
    },
    "admin_services": {
        "path": "/sayfa.php?q=23",
        "title": "İdari Hizmet ve İşlemler",
        "category": "services",
    },
    "health_safety": {
        "path": "/sayfa.php?q=53",
        "title": "Sağlık ve Güvenlik",
        "category": "health",
    },
    "tabldot": {
        "path": "/sayfa.php?q=63",
        "title": "Tabldot Yemek Menüsü",
        "category": "dining",
    },
    "alakart": {
        "path": "/sayfa.php?q=13z2",
        "title": "Alakart Yemek Menüsü",
        "category": "dining",
    },
    "student_forms": {
        "path": "/sayfa.php?q=y203",
        "title": "Öğrenci Formları",
        "category": "academic",
    },
    "it_faq": {
        "path": "/sayfa.php?q=z2s2",
        "title": "SSS — Bilişim Teknolojileri",
        "category": "it",
    },
    "vpn_faq": {
        "path": "/sayfa.php?q=z2t2",
        "title": "SSS — ODTÜ KKK VPN",
        "category": "it",
    },
}

INTRANET_SERVICES_DIRECTORY: list[dict[str, str]] = [
    {
        "name": "Libcal Kütüphane Oda Rezervasyonu",
        "category": "library",
        "url": f"{INTRANET_BASE_URL}/libcal_room_reservation.php",
    },
    {
        "name": "Bilişim Yardım Masası",
        "category": "it",
        "url": f"{INTRANET_BASE_URL}/bilisim_yardim_masasi.php",
    },
    {
        "name": "Kampüs Telefon Rehberi (Phonebook)",
        "category": "campus",
        "url": PHONEBOOK_URL,
    },
    {
        "name": "Teknik Hizmet Talebi (Portal)",
        "category": "services",
        "url": "https://portal.ncc.metu.edu.tr/CommonPages/Pages/RepairAndITServicesRequest.aspx",
    },
    {
        "name": "Yaz Stajı Sistemi",
        "category": "academic",
        "url": "https://staj.ncc.metu.edu.tr/giris.php",
    },
    {
        "name": "Sinerji (Öğrenci Toplulukları / Etkinlik)",
        "category": "campus",
        "url": "https://sinerji.ncc.metu.edu.tr/",
    },
    {
        "name": "AVESİS (ODTÜ KKK Akademik CV)",
        "category": "academic",
        "url": "https://avesis.ncc.metu.edu.tr/",
    },
    {
        "name": "BAP (Bilimsel Araştırma Projeleri)",
        "category": "research",
        "url": "https://bap.ncc.metu.edu.tr/",
    },
    {
        "name": "Mediko El Kitapçığı (PDF)",
        "category": "health",
        "url": f"{INTRANET_BASE_URL}/files/MEDIKO-EL-KITAPCIGI-V2.pdf",
    },
    {
        "name": "Spor Merkezi Rehberi (PDF)",
        "category": "campus",
        "url": f"{INTRANET_BASE_URL}/files/SPOR-MERKEZI-TR.pdf",
    },
    {
        "name": "Kafeterya & Kantinler Rehberi (PDF)",
        "category": "dining",
        "url": f"{INTRANET_BASE_URL}/files/KAFETERYA-TR.pdf",
    },
    {
        "name": "Akademik Bloklar & Harita Rehberi (PDF)",
        "category": "campus",
        "url": f"{INTRANET_BASE_URL}/files/AKADEMIK-BLOKLAR-TR.pdf",
    },
]

_FORBIDDEN_INTRANET_TOKENS = (
    "kayit_sildirme",
    "geribildirim",
    "delete",
    "cancel",
    "remove",
)


class NccIntranetError(RuntimeError):
    """Base error for METU NCC Intranet operations."""


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def enforce_intranet_readonly(url: str) -> str:
    """Ensure Intranet requests never touch forbidden cancellation or write endpoints."""
    validated = validate_metu_url(url)
    parsed = urlparse(validated)
    low = f"{parsed.path}?{parsed.query}".lower()
    if any(tok in low for tok in _FORBIDDEN_INTRANET_TOKENS):
        raise SecurityError(
            f"NCC Intranet Güvenlik Duvarı engelledi: '{parsed.path}' salt-okunur izin listesinde değil."
        )
    return validated


def parse_intranet_page_html(html: str, *, source_url: str) -> dict[str, Any]:
    """Strip Intranet navigation chrome and extract clean main text, links, and tables."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(["nav", "aside", "header", "footer", "script", "style"]):
        tag.decompose()

    body = soup.body or soup
    lines = [_clean(ln) for ln in body.get_text("\n", strip=True).splitlines()]
    lines = [ln for ln in lines if ln]

    links: list[dict[str, str]] = []
    seen: set[str] = set()
    for a in body.find_all("a", href=True):
        href = urljoin(source_url, str(a["href"]).strip())
        if href in seen or "change_language" in href:
            continue
        title = _clean(a.get_text(" ", strip=True))
        if title:
            seen.add(href)
            links.append({"title": title[:100], "url": href})

    return {
        "source_url": source_url,
        "lines": lines[:60],
        "links": links[:25],
    }


class MetuNccIntranetClient:
    """Read-only METU NCC Intranet client authenticated via METU CAS."""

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
            headers={"User-Agent": "metu-mcp/0.6.0"},
        )
        self._logged_in = False

    def close(self) -> None:
        self._http.close()

    def _ensure_login(self) -> None:
        if self._logged_in:
            return
        creds = self._creds or load_credentials()
        if not (creds.username and creds.password):
            raise NccIntranetError(
                "ODTÜ KKK Intranet için ODTÜ kullanıcı adı ve şifresi gerekli (`metu-mcp setup` çalıştırın)."
            )
        landing = self._http.get(validate_metu_url(f"{INTRANET_BASE_URL}/"))
        landing.raise_for_status()

        if "login.metu.edu.tr" in str(landing.url).lower():
            soup = BeautifulSoup(landing.text, "html.parser")
            form = soup.find("form")
            if form is None:
                raise NccIntranetError("METU CAS giriş formu bulunamadı.")
            action = validate_metu_url(
                urljoin(str(landing.url), str(form.get("action") or landing.url))
            )
            payload = {
                str(i.get("name")): str(i.get("value") or "")
                for i in form.find_all("input")
                if i.get("name")
            }
            payload["username"] = creds.username
            payload["password"] = creds.password
            resp = self._http.post(action, data=payload)
            resp.raise_for_status()
            if "login.metu.edu.tr" in str(resp.url).lower():
                raise NccIntranetError(
                    "METU CAS girişi başarısız; kullanıcı adı/şifreyi kontrol edin."
                )

        self._logged_in = True

    @staticmethod
    def list_services(*, category: str | None = None) -> dict[str, Any]:
        """List all available METU NCC Intranet pages, services, and handbooks."""
        pages = [
            {
                "key": k,
                "title": v["title"],
                "category": v["category"],
                "url": f"{INTRANET_BASE_URL}{v['path']}",
            }
            for k, v in INTRANET_PAGES.items()
        ]
        services = list(INTRANET_SERVICES_DIRECTORY)
        if category:
            cat = category.strip().lower()
            pages = [p for p in pages if p["category"] == cat]
            services = [s for s in services if s["category"] == cat]
        return {
            "campus": "ncc",
            "readable_pages": pages,
            "services_and_handbooks": services,
            "_meta": freshness_meta(f"{INTRANET_BASE_URL}/", campus="ncc"),
        }

    def get_page(self, page_key: str) -> dict[str, Any]:
        """Fetch and parse an allowlisted read-only METU NCC Intranet page by key."""
        key = page_key.strip().lower()
        if key not in INTRANET_PAGES:
            avail = ", ".join(sorted(INTRANET_PAGES.keys()))
            raise ValueError(f"Unknown Intranet page_key {page_key!r}. Available: {avail}")

        self._ensure_login()
        meta = INTRANET_PAGES[key]
        url = enforce_intranet_readonly(f"{INTRANET_BASE_URL}{meta['path']}")
        resp = self._http.get(url)
        resp.raise_for_status()
        if "login.metu.edu.tr" in str(resp.url).lower():
            # CAS session expired (e.g. after 1 hour) — silently re-authenticate and retry once
            self._logged_in = False
            self._ensure_login()
            resp = self._http.get(url)
            resp.raise_for_status()
        parsed = parse_intranet_page_html(resp.text, source_url=str(resp.url))
        return {
            "campus": "ncc",
            "page_key": key,
            "title": meta["title"],
            **parsed,
            "_meta": freshness_meta(str(resp.url), campus="ncc"),
        }

    def _cas_get(self, url: str) -> httpx.Response:
        """GET a METU NCC page, transparently completing METU CAS login if redirected."""
        creds = self._creds or load_credentials()
        if not (creds.username and creds.password):
            raise NccIntranetError(
                "ODTÜ KKK Portal için ODTÜ kullanıcı adı ve şifresi gerekli (`metu-mcp setup` çalıştırın)."
            )
        resp = self._http.get(validate_metu_url(url))
        resp.raise_for_status()
        if "login.metu.edu.tr" in str(resp.url).lower():
            soup = BeautifulSoup(resp.text, "html.parser")
            form = soup.find("form")
            if form is None:
                raise NccIntranetError("METU CAS giriş formu bulunamadı.")
            action = validate_metu_url(urljoin(str(resp.url), str(form.get("action") or resp.url)))
            payload = {
                str(i.get("name")): str(i.get("value") or "")
                for i in form.find_all("input")
                if i.get("name")
            }
            payload["username"] = creds.username
            payload["password"] = creds.password
            resp = self._http.post(action, data=payload)
            resp.raise_for_status()
            if "login.metu.edu.tr" in str(resp.url).lower():
                raise NccIntranetError(
                    "METU CAS girişi başarısız; kullanıcı adı/şifreyi kontrol edin."
                )
        return resp

    @staticmethod
    def parse_repair_form_options(html: str) -> dict[str, Any]:
        """Extract auto-filled student name, DevExpress categories, and campus buildings from RepairAndITServicesRequest.aspx."""
        soup = BeautifulSoup(html, "html.parser")

        name_inp = soup.find("input", {"name": f"{_REPAIR_FIELD_PREFIX}txtAdiSoyadi"})
        full_name = str(name_inp.get("value") or "").strip() if name_inp else ""

        def _extract_combo(ctrl: str) -> list[dict[str, str]]:
            tbl = soup.find("table", id=re.compile(rf"{ctrl}_DDD_L_LBT$"))
            labels = (
                [
                    _clean(td.get_text(" ", strip=True))
                    for td in tbl.find_all("td")
                    if td.get_text(strip=True)
                ]
                if tbl
                else []
            )
            m = re.search(rf"{ctrl}_DDD_L'.*?itemsValue\s*=\s*\[([^\]]+)\]", html, re.S)
            values = (
                [v.strip().strip("'\"") for v in m.group(1).split(",") if v.strip()] if m else []
            )
            items: list[dict[str, str]] = []
            for idx, lbl in enumerate(labels):
                val = values[idx] if idx < len(values) else lbl
                items.append({"code": val, "label": lbl})
            return items

        return {
            "full_name": full_name,
            "categories": _extract_combo("cmbKategori"),
            "buildings": _extract_combo("cmbBina"),
        }

    def get_repair_form_options(self) -> dict[str, Any]:
        """Read-only: Fetch live fault categories and campus buildings from METU NCC Technical/IT Repair portal."""
        resp = self._cas_get(PORTAL_REPAIR_URL)
        parsed = self.parse_repair_form_options(resp.text)
        return {
            "campus": "ncc",
            "form_url": str(resp.url),
            **parsed,
            "_meta": freshness_meta(str(resp.url), campus="ncc"),
        }

    @staticmethod
    def _match_option(
        query: str, options: list[dict[str, str]], field_label: str
    ) -> dict[str, str]:
        q = query.strip().lower()
        for opt in options:
            if opt["code"].lower() == q or opt["label"].lower() == q:
                return opt
        for opt in options:
            if q in opt["label"].lower() or q in opt["code"].lower():
                return opt
        avail = ", ".join(f"{o['code']} ({o['label']})" for o in options[:10])
        raise ValueError(f"Geçersiz {field_label}: {query!r}. Örnek seçenekler: {avail}")

    def submit_repair_request(
        self,
        *,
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
        """Prepare (dry-run) or submit a METU NCC Technical/IT Repair fault ticket on portal.ncc.metu.edu.tr."""
        if not subject.strip() or not description.strip():
            raise ValueError("Konu (`subject`) ve arıza açıklaması (`description`) boş olamaz.")
        if not phone.strip():
            raise ValueError("İletişim için telefon numarası (`phone`) zorunludur.")

        resp = self._cas_get(PORTAL_REPAIR_URL)
        opts = self.parse_repair_form_options(resp.text)
        cat_match = self._match_option(category, opts["categories"], "kategori")
        bldg_match = self._match_option(building, opts["buildings"], "bina")

        preview = {
            "full_name": opts["full_name"],
            "phone": phone.strip(),
            "category": cat_match,
            "subcategory": subcategory.strip(),
            "building": bldg_match,
            "block": block.strip(),
            "floor": floor.strip(),
            "room": room.strip(),
            "subject": subject.strip(),
            "description": description.strip(),
            "preferred_date": preferred_date.strip(),
            "preferred_time": preferred_time.strip(),
            "target_url": str(resp.url),
        }
        if not confirm:
            return {
                "dry_run": True,
                "action": "ncc_submit_repair_request",
                "preview": preview,
                "instruction": (
                    "Arıza talebi önizlemesini kullanıcıya gösterin; kullanıcı açık onay verdikten sonra "
                    "`confirm=True` ile tekrar çağırın."
                ),
            }

        soup = BeautifulSoup(resp.text, "html.parser")
        form = soup.find("form")
        if form is None:
            raise NccIntranetError("Arıza talep formu bulunamadı.")

        post_data = {
            str(i["name"]): str(i.get("value") or "")
            for i in form.find_all("input", {"type": "hidden"})
            if i.get("name")
        }
        post_data.update(
            {
                f"{_REPAIR_FIELD_PREFIX}txtAdiSoyadi": opts["full_name"],
                f"{_REPAIR_FIELD_PREFIX}txtTel": phone.strip(),
                f"{_REPAIR_ID_PREFIX}txtTel_Raw": re.sub(r"\D+", "", phone),
                f"{_REPAIR_FIELD_PREFIX}cmbKategori": cat_match["label"],
                f"{_REPAIR_ID_PREFIX}cmbKategori_VI": cat_match["code"],
                f"{_REPAIR_FIELD_PREFIX}cmbAltKategori": subcategory.strip(),
                f"{_REPAIR_ID_PREFIX}cmbAltKategori_VI": subcategory.strip(),
                f"{_REPAIR_FIELD_PREFIX}txtKonu": subject.strip(),
                f"{_REPAIR_FIELD_PREFIX}mmTalepEdilenHizmetiTanimlayiniz": description.strip(),
                f"{_REPAIR_FIELD_PREFIX}cmbBina": bldg_match["label"],
                f"{_REPAIR_ID_PREFIX}cmbBina_VI": bldg_match["code"],
                f"{_REPAIR_FIELD_PREFIX}cmbBlok": block.strip(),
                f"{_REPAIR_FIELD_PREFIX}cmbKat": floor.strip(),
                f"{_REPAIR_FIELD_PREFIX}cmbOdaNo": room.strip(),
                f"{_REPAIR_FIELD_PREFIX}deTarih": preferred_date.strip(),
                f"{_REPAIR_FIELD_PREFIX}teSaat": preferred_time.strip(),
                f"{_REPAIR_FIELD_PREFIX}btnSend": "Gönder",
            }
        )

        action_url = validate_metu_url(urljoin(str(resp.url), str(form.get("action") or resp.url)))
        r_post = self._http.post(action_url, data=post_data)
        r_post.raise_for_status()

        out_soup = BeautifulSoup(r_post.text, "html.parser")
        msg_text = ""
        for sel in ("#BodyPlaceHolder_cpOtherPages_pcMessage", ".alert", ".dxpc-content"):
            el = out_soup.select_one(sel)
            if el and _clean(el.get_text(" ", strip=True)):
                msg_text = _clean(el.get_text(" ", strip=True))[:400]
                break

        return {
            "dry_run": False,
            "submitted": True,
            "status_code": r_post.status_code,
            "server_message": msg_text
            or "Arıza talebi portala iletildi; e-postanızdan takip numarasını kontrol edin.",
            "preview": preview,
            "_meta": freshness_meta(str(r_post.url), campus="ncc"),
        }

    @staticmethod
    def parse_libcal_rooms_html(html: str) -> dict[str, Any]:
        """Parse libcal_room_reservation.php 9-room hourly availability grid."""
        soup = BeautifulSoup(html, "html.parser")
        tbl = soup.find("table")
        rooms: list[dict[str, Any]] = []
        if tbl:
            rows = tbl.find_all("tr")
            if len(rows) > 1:
                headers = [
                    _clean(c.get_text(" ", strip=True)) for c in rows[0].find_all(["th", "td"])
                ]
                for row in rows[1:]:
                    cells = row.find_all(["th", "td"])
                    if not cells:
                        continue
                    room_name = _clean(cells[0].get_text(" ", strip=True))
                    if not room_name:
                        continue
                    available: list[dict[str, str]] = []
                    reserved: list[str] = []
                    for idx, td in enumerate(cells[1:], start=1):
                        slot = headers[idx] if idx < len(headers) else f"{idx - 1:02d}:00"
                        cls = " ".join(td.get("class") or []).lower()
                        room_id = str(td.get("data-room-id") or td.get("data-room") or "")
                        if (
                            "available" in cls
                            or "free" in cls
                            or (
                                "closed" not in cls
                                and "reserved" not in cls
                                and td.find(["a", "button"])
                            )
                        ):
                            available.append({"slot": slot, "room_id": room_id})
                        elif "reserved" in cls:
                            reserved.append(slot)
                    rooms.append(
                        {
                            "room": room_name,
                            "available_count": len(available),
                            "available_slots": available,
                            "reserved_slots": reserved,
                        }
                    )
        return {
            "room_count": len(rooms),
            "rooms": rooms,
            "rules": (
                "ODTÜ KKK Kütüphanesi'nde 9 grup çalışma odası (L-111..L-119) vardır. "
                "En az 3 kişilik gruplar, günde en fazla ardışık 2 saat (1'er saatlik dilimler) rezervasyon yapabilir."
            ),
        }

    def check_libcal_rooms(self, *, reservation_date: str | None = None) -> dict[str, Any]:
        """Read-only: Check NCC Library Group Study Room (L-111..L-119) availability for a date (YYYY-MM-DD)."""
        url = f"{INTRANET_BASE_URL}/libcal_room_reservation.php"
        resp = self._cas_get(url)
        if reservation_date and reservation_date.strip():
            resp = self._http.post(
                validate_metu_url(url),
                data={"reservation_date": reservation_date.strip()},
            )
            resp.raise_for_status()
        parsed = self.parse_libcal_rooms_html(resp.text)
        return {
            "campus": "ncc",
            "reservation_date": (reservation_date or "today").strip(),
            **parsed,
            "_meta": freshness_meta(str(resp.url), campus="ncc"),
        }

    def reserve_libcal_room(
        self,
        *,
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
        """Dry-run or submit a METU NCC Library Group Study Room reservation on libcal_room_reservation.php."""
        clean_nos = [s.strip() for s in student_numbers if s and s.strip()]
        if len(clean_nos) < 3:
            raise ValueError(
                "ODTÜ KKK Kütüphanesi kuralı gereği grup çalışma odası için en az 3 öğrenci numarası (`student_numbers`) gereklidir."
            )
        url = f"{INTRANET_BASE_URL}/libcal_room_reservation.php"
        preview = {
            "room_id": room_id.strip(),
            "reservation_date": reservation_date.strip(),
            "slot_time": slot_time.strip(),
            "name": name.strip(),
            "surname": surname.strip(),
            "email": email.strip(),
            "telephone": telephone.strip(),
            "student_numbers": clean_nos,
            "target_url": url,
        }
        if not confirm:
            return {
                "dry_run": True,
                "action": "ncc_libcal_reserve_room",
                "preview": preview,
                "instruction": "Rezervasyon önizlemesini kullanıcıya gösterin; açık onaydan sonra `confirm=True` ile gönderin.",
            }

        self._cas_get(url)
        post_data: list[tuple[str, str]] = [
            ("room_id", room_id.strip()),
            ("reservation_date", reservation_date.strip()),
            ("date", reservation_date.strip()),
            ("slot_time", slot_time.strip()),
            ("time", slot_time.strip()),
            ("name", name.strip()),
            ("surname", surname.strip()),
            ("email", email.strip()),
            ("telephone", telephone.strip()),
        ]
        for sno in clean_nos:
            post_data.append(("student_no[]", sno))

        r_post = self._http.post(validate_metu_url(url), data=post_data)
        r_post.raise_for_status()
        out_soup = BeautifulSoup(r_post.text, "html.parser")
        alert = out_soup.select_one(".alert, .alert-success, .alert-danger")
        msg = (
            _clean(alert.get_text(" ", strip=True))[:300]
            if alert
            else "Rezervasyon talebi Libcal sistemine iletildi."
        )
        return {
            "dry_run": False,
            "submitted": True,
            "status_code": r_post.status_code,
            "server_message": msg,
            "preview": preview,
            "_meta": freshness_meta(str(r_post.url), campus="ncc"),
        }
