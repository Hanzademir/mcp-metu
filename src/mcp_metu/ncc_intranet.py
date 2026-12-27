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
PHONEBOOK_URL = "https://phonebook.ncc.metu.edu.tr/"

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
        parsed = parse_intranet_page_html(resp.text, source_url=str(resp.url))
        return {
            "campus": "ncc",
            "page_key": key,
            "title": meta["title"],
            **parsed,
            "_meta": freshness_meta(str(resp.url), campus="ncc"),
        }
