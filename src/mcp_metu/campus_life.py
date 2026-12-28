"""Dual-campus (Ankara & NCC) campus-life tools: Ring/Transport, Mediko, Announcements, Parking, Links."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from mcp_metu.http_security import validate_metu_url
from mcp_metu.profile import Campus, freshness_meta, resolve_campus

ANKARA_RING_JSON_URL = "https://ring.metu.edu.tr/ring.json"
ANKARA_MEDIKO_DOCS_URL = "https://srm.metu.edu.tr/index.php/tr/doktorlarimiz"
ANKARA_METU_RSS_URL = "https://www.metu.edu.tr/tr/rss.xml"
ANKARA_OIDB_ANN_URL = "https://oidb.metu.edu.tr/tr/duyurular"
ANKARA_PARKING_URL = "https://ihm.metu.edu.tr/tr/tasit-pulu-sefligi"

NCC_TRANSPORT_URL = "https://ncc.metu.edu.tr/tr/kampusta-yasam/ulasim"
NCC_MEDIKO_URL = "https://ncc.metu.edu.tr/tr/kampusta-yasam/mediko"
NCC_HOME_URL = "https://ncc.metu.edu.tr/tr"
NCC_EVENTS_URL = "https://ncc.metu.edu.tr/tr/etkinlik-takvimi"

_SPACE_RE = re.compile(r"\s+")
_TR_TZ = timezone(timedelta(hours=3))


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


_ANKARA_RING_ROUTES: list[dict[str, str]] = [
    {
        "route": "Sarı Ring (Yellow)",
        "summary": "A1 Kapısı → Hazırlık → Fizik → Kütüphane → MM → Yurtlar bölgesi ana hattı.",
    },
    {
        "route": "Kırmızı Ring (Red)",
        "summary": "A2 Kapısı / Doğu Yurtlar → KKM → Bölüm binaları → A1 bağlantısı.",
    },
    {
        "route": "Kahverengi Ring (Brown)",
        "summary": "A1 → Rektörlük → KKM → Batı Yurtlar / ODTÜ Teknokent hattı.",
    },
    {
        "route": "Mor Ring (Purple)",
        "summary": "A4 Kapısı / Çiğdem Mahallesi → Kütüphane → Bölümler → Yurtlar.",
    },
    {
        "route": "Gri Ring (Gray)",
        "summary": "İş Bankası → KKM → Teknokent / ODTÜ içi destek hattı.",
    },
]

_ANKARA_STICKER_RULES: dict[str, dict[str, Any]] = {
    "kahverengi": {
        "name_tr": "Kahverengi Pul (Öğrenci — Sınırlı Kampüs)",
        "work_hours_dept_lots": False,
        "after_hours_dept_lots": True,
        "weekend_dept_lots": True,
        "summary": (
            "Öğrenci kahverengi taşıt pulu mesai saatlerinde (hafta içi 07:00–18:00) "
            "bölüm/idari otoparklarda geçerli değildir; yalnızca öğrenci/genel otoparkları kullanabilir. "
            "Mesai saatleri dışında (18:00–07:00), hafta sonları ve sömestr tatillerinde "
            "bölüm otoparklarına park edilebilir."
        ),
    },
    "sari": {
        "name_tr": "Sarı Pul (Akademik / İdari Personel)",
        "work_hours_dept_lots": True,
        "after_hours_dept_lots": True,
        "weekend_dept_lots": True,
        "summary": (
            "Akademik ve idari personel sarı taşıt pulu mesai saatleri içinde ve dışında "
            "bölüm ve kampüs içi genel otoparklarda geçerlidir (özel ayrılmış yerler hariç)."
        ),
    },
    "mavi": {
        "name_tr": "Mavi Pul (Lojman / Kampüs İçi İkamet)",
        "work_hours_dept_lots": True,
        "after_hours_dept_lots": True,
        "weekend_dept_lots": True,
        "summary": (
            "Mavi taşıt pulu kampüs lojman ve genel otopark alanlarında geçerlidir; "
            "bölüm özel alanlarında yerindeki tabelalar esas alınır."
        ),
    },
    "yesil": {
        "name_tr": "Yeşil Pul (Teknokent / Kurum)",
        "work_hours_dept_lots": False,
        "after_hours_dept_lots": True,
        "weekend_dept_lots": True,
        "summary": (
            "Yeşil pul öncelikle Teknokent ve belirlenen ortak otoparklar içindir; "
            "mesai saatlerinde bölüm otoparklarına giriş sınırlıdır."
        ),
    },
    "misafir": {
        "name_tr": "Misafir / Ziyaretçi Araç",
        "work_hours_dept_lots": False,
        "after_hours_dept_lots": False,
        "weekend_dept_lots": False,
        "summary": (
            "Taşıt pulu olmayan misafir araçlar yalnızca kapı giriş izniyle ve "
            "belirlenen ziyaretçi otoparklarını kullanabilir."
        ),
    },
}

_OFFICIAL_LINKS: dict[Campus, list[dict[str, Any]]] = {
    "ankara": [
        {
            "name": "ODTUClass (Moodle)",
            "url": "https://odtuclass.metu.edu.tr/",
            "category": "academic",
            "login_required": True,
        },
        {
            "name": "Öğrenci Bilgi Sistemi (Student Portal / SAIS)",
            "url": "https://student.metu.edu.tr/",
            "category": "academic",
            "login_required": True,
        },
        {
            "name": "ÖİDB — Akademik Takvim & Yönetmelikler",
            "url": "https://oidb.metu.edu.tr/tr/akademik-takvim",
            "category": "academic",
            "login_required": False,
        },
        {
            "name": "Akademik Katalog (Dersler & Önkoşullar)",
            "url": "https://catalog.metu.edu.tr/",
            "category": "academic",
            "login_required": False,
        },
        {
            "name": "Kafeterya Günlük Menü",
            "url": "https://kafeterya.metu.edu.tr/",
            "category": "dining",
            "login_required": False,
        },
        {
            "name": "Canlı Ring Takip",
            "url": "https://ring.metu.edu.tr/",
            "category": "transport",
            "login_required": False,
        },
        {
            "name": "SRM / Mediko Doktor Durumu & Online Randevu",
            "url": "https://srm.metu.edu.tr/index.php/tr/doktorlarimiz",
            "category": "health",
            "login_required": False,
        },
        {
            "name": "İHM — Taşıt Pulu & Otopark",
            "url": "https://ihm.metu.edu.tr/tr/tasit-pulu-sefligi",
            "category": "transport",
            "login_required": False,
        },
        {
            "name": "BİDB — eduroam, VPN ve E-Posta Yardım",
            "url": "https://cc.metu.edu.tr/",
            "category": "it",
            "login_required": False,
        },
        {
            "name": "ODTÜ Kütüphane Kataloğu",
            "url": "https://lib.metu.edu.tr/",
            "category": "library",
            "login_required": False,
        },
    ],
    "ncc": [
        {
            "name": "ODTÜ KKK Sınav & Ders Programı (CET)",
            "url": "https://cet.ncc.metu.edu.tr/",
            "category": "academic",
            "login_required": True,
        },
        {
            "name": "ODTUClass (Moodle)",
            "url": "https://odtuclass.metu.edu.tr/",
            "category": "academic",
            "login_required": True,
        },
        {
            "name": "ODTÜ KKK Akademik Takvim",
            "url": "https://ncc.metu.edu.tr/tr/akademik-takvim",
            "category": "academic",
            "login_required": False,
        },
        {
            "name": "Akademik Katalog (NCC Programları dahil)",
            "url": "https://catalog.metu.edu.tr/",
            "category": "academic",
            "login_required": False,
        },
        {
            "name": "ODTÜ KKK Alışveriş & Yemek",
            "url": "https://ncc.metu.edu.tr/tr/kampusta-yasam/alisveris-ve-yemek",
            "category": "dining",
            "login_required": False,
        },
        {
            "name": "ODTÜ KKK Ulaşım & Ringler",
            "url": "https://ncc.metu.edu.tr/tr/kampusta-yasam/ulasim",
            "category": "transport",
            "login_required": False,
        },
        {
            "name": "ODTÜ KKK Mediko (Sağlık Merkezi)",
            "url": "https://ncc.metu.edu.tr/tr/kampusta-yasam/mediko",
            "category": "health",
            "login_required": False,
        },
        {
            "name": "ODTÜ KKK Spor Merkezi & Çalışma Saatleri",
            "url": "https://ncc.metu.edu.tr/tr/kampusta-yasam/spor-salonu-calisma-saatleri",
            "category": "campus",
            "login_required": False,
        },
        {
            "name": "ODTÜ KKK Bilgi İşlem (eduroam, VPN, Wi-Fi)",
            "url": "https://cc.ncc.metu.edu.tr/",
            "category": "it",
            "login_required": False,
        },
        {
            "name": "ODTÜ KKK Etkinlik Takvimi",
            "url": "https://ncc.metu.edu.tr/tr/etkinlik-takvimi",
            "category": "campus",
            "login_required": False,
        },
    ],
}


class CampusLifeClient:
    """Fetches live campus-life information for both METU Ankara and METU NCC."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "pratik-odtu/0.2.0"},
        )

    def close(self) -> None:
        self._http.close()

    def get_transport(self, *, campus: str | None = None) -> dict[str, Any]:
        """Get live ring bus locations (Ankara) or campus/island transport info (NCC)."""
        resolved: Campus = resolve_campus(campus)

        if resolved == "ncc":
            url = validate_metu_url(NCC_TRANSPORT_URL)
            resp = self._http.get(url)
            resp.raise_for_status()
            return self.parse_ncc_transport_html(resp.text, source_url=str(resp.url))

        url = validate_metu_url(ANKARA_RING_JSON_URL)
        resp = self._http.get(url)
        resp.raise_for_status()
        raw_buses = resp.json()
        buses: list[dict[str, Any]] = []
        if isinstance(raw_buses, list):
            for b in raw_buses:
                if not isinstance(b, dict):
                    continue
                buses.append(
                    {
                        "plate": b.get("id"),
                        "route": b.get("key"),
                        "location": b.get("addr"),
                        "color": b.get("clr"),
                        "speed": b.get("sp"),
                        "minutes_ago": b.get("ago"),
                        "lat": b.get("lat"),
                        "lng": b.get("lng"),
                    }
                )
        return {
            "campus": "ankara",
            "active_bus_count": len(buses),
            "live_buses": buses,
            "routes_guide": _ANKARA_RING_ROUTES,
            "_meta": freshness_meta(url, campus="ankara"),
        }

    @staticmethod
    def parse_ncc_transport_html(html: str, *, source_url: str) -> dict[str, Any]:
        """Parse ncc.metu.edu.tr transportation page into structured sections."""
        soup = BeautifulSoup(html, "html.parser")
        main = soup.find("main") or soup.find("article") or soup.body
        paragraphs: list[str] = []
        if main:
            for el in main.find_all(["h2", "h3", "p", "li"]):
                txt = _clean(el.get_text(" ", strip=True))
                if len(txt) >= 12 and txt not in paragraphs:
                    paragraphs.append(txt)
        return {
            "campus": "ncc",
            "summary_sections": paragraphs[:20],
            "quick_tips": [
                "Kampüs içi & Güzelyurt / Kalkanlı ring servis saatleri dönem içi ve tatil dönemine göre değişir; güncel saatler METU NCC Mobil Uygulaması ve Ulaşım sayfasında yayınlanır.",
                "Ercan Havalimanı ↔ ODTÜ KKK arası direkt KİBHAŞ servisleri çalışmaktadır.",
                "Türkiye bağlantıları: Taşucu–Girne ve Mersin–Girne feribot / hızlı deniz otobüsleri.",
            ],
            "_meta": freshness_meta(source_url, campus="ncc"),
        }

    def get_mediko(
        self,
        *,
        campus: str | None = None,
        specialty: str | None = None,
        on_duty_only: bool = False,
    ) -> dict[str, Any]:
        """Get live Mediko doctors on duty (Ankara) or NCC Mediko hours & emergency info."""
        resolved: Campus = resolve_campus(campus)

        if resolved == "ncc":
            url = validate_metu_url(NCC_MEDIKO_URL)
            resp = self._http.get(url)
            resp.raise_for_status()
            return self.parse_ncc_mediko_html(resp.text, source_url=str(resp.url))

        url = validate_metu_url(ANKARA_MEDIKO_DOCS_URL)
        resp = self._http.get(url)
        resp.raise_for_status()
        parsed = self.parse_ankara_mediko_html(resp.text, source_url=str(resp.url))

        doctors = parsed["doctors"]
        if specialty:
            q = specialty.strip().lower()
            doctors = [d for d in doctors if q in d["specialty"].lower() or q in d["name"].lower()]
        if on_duty_only:
            doctors = [d for d in doctors if d["on_duty"]]

        parsed["doctors"] = doctors
        parsed["count"] = len(doctors)
        return parsed

    @staticmethod
    def parse_ankara_mediko_html(html: str, *, source_url: str) -> dict[str, Any]:
        """Parse srm.metu.edu.tr/index.php/tr/doktorlarimiz into structured doctor duty list."""
        soup = BeautifulSoup(html, "html.parser")
        doctors: list[dict[str, Any]] = []
        current_spec = "GENEL"
        announcement = ""

        main = soup.find("article") or soup.find("main") or soup.body
        if main:
            for p in main.find_all("p"):
                t = _clean(p.get_text(" ", strip=True))
                if "haftasonu" in t.lower() or "duyuru" in t.lower():
                    announcement = t
                    break

            for table in main.find_all("table"):
                for row in table.find_all("tr"):
                    cells = [
                        _clean(c.get_text(" ", strip=True)) for c in row.find_all(["th", "td"])
                    ]
                    cells = [c for c in cells if c]
                    if not cells:
                        continue
                    joined = " ".join(cells)
                    if len(cells) == 1 and ("(" in cells[0] or cells[0].isupper()):
                        if "tarihli doktor" not in cells[0].lower():
                            current_spec = cells[0]
                        continue
                    if len(cells) >= 2:
                        name = cells[0]
                        status_text = " | ".join(cells[1:])
                        low = status_text.lower()
                        on_duty = (
                            ("on duty" in low or "burada" in low)
                            and "off duty" not in low
                            and "izinli" not in low
                        )
                        if "tarihli doktor" in joined.lower():
                            continue
                        doctors.append(
                            {
                                "specialty": current_spec,
                                "name": name,
                                "status": status_text,
                                "on_duty": on_duty,
                            }
                        )

            # Live SRM page renders doctors as stacked lines/divs instead of <table>
            if not doctors:
                lines = [_clean(ln) for ln in main.get_text("\n", strip=True).splitlines()]
                lines = [ln for ln in lines if ln and ln != "-"]
                started = False
                pending_name: str | None = None
                pending_notes: list[str] = []

                def _flush(status_line: str) -> None:
                    nonlocal pending_name, pending_notes
                    if not pending_name:
                        return
                    full_status = " | ".join([*pending_notes, status_line]).strip(" |")
                    low = full_status.lower()
                    on_duty = (
                        ("on duty" in low or "burada" in low)
                        and "off duty" not in low
                        and "izinli" not in low
                    )
                    doctors.append(
                        {
                            "specialty": current_spec,
                            "name": pending_name,
                            "status": full_status,
                            "on_duty": on_duty,
                        }
                    )
                    pending_name = None
                    pending_notes = []

                for ln in lines:
                    low = ln.lower()
                    if "tarihli doktor" in low or "doctors list" in low:
                        started = True
                        continue
                    if not started:
                        continue
                    if (
                        "(" in ln
                        and ")" in ln
                        and not any(
                            tok in low for tok in ("on duty", "off duty", "burada", "izinli")
                        )
                    ):
                        if pending_name and pending_notes:
                            _flush("")
                        current_spec = ln
                        pending_name = None
                        pending_notes = []
                        continue
                    if any(tok in low for tok in ("on duty", "off duty")):
                        _flush(ln)
                        continue
                    if any(
                        tok in low
                        for tok in (
                            "her ",
                            "randevu",
                            "çalışıyor",
                            "calisiyor",
                            "tarihinde",
                            "burada",
                            "izinli",
                        )
                    ) or re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", ln):
                        if pending_name:
                            pending_notes.append(ln)
                        continue
                    if pending_name and pending_notes:
                        _flush("")
                    pending_name = ln
                    pending_notes = []
                if pending_name and pending_notes:
                    _flush("")

        return {
            "campus": "ankara",
            "announcement": announcement,
            "count": len(doctors),
            "doctors": doctors,
            "_meta": freshness_meta(source_url, campus="ankara"),
        }

    @staticmethod
    def parse_ncc_mediko_html(html: str, *, source_url: str) -> dict[str, Any]:
        """Parse ncc.metu.edu.tr/tr/kampusta-yasam/mediko into structured NCC health info."""
        soup = BeautifulSoup(html, "html.parser")
        main = soup.find("main") or soup.find("article") or soup.body
        lines: list[str] = []
        if main:
            for raw_line in main.get_text("\n", strip=True).splitlines():
                c = _clean(raw_line)
                if c and c not in lines:
                    lines.append(c)

        hours = next(
            (ln for ln in lines if "9:00" in ln or "09:00" in ln),
            "Hafta içi 09:00–12:30 ve 13:30–17:00",
        )
        phones = [ln for ln in lines if any(code in ln for code in ("661-", "1958", "112"))]
        return {
            "campus": "ncc",
            "hours": hours,
            "phones": phones[:6],
            "details": [ln for ln in lines if len(ln) > 35][:8],
            "_meta": freshness_meta(source_url, campus="ncc"),
        }

    def get_announcements(
        self,
        *,
        campus: str | None = None,
        query: str | None = None,
        limit: int = 12,
    ) -> dict[str, Any]:
        """Fetch recent official campus announcements for Ankara or NCC."""
        resolved: Campus = resolve_campus(campus)
        cap = max(1, min(limit, 30))

        if resolved == "ncc":
            url = validate_metu_url(NCC_HOME_URL)
            resp = self._http.get(url)
            resp.raise_for_status()
            items = self.parse_ncc_announcements_html(resp.text, base_url=str(resp.url))
            source = str(resp.url)
        else:
            url = validate_metu_url(ANKARA_METU_RSS_URL)
            resp = self._http.get(url)
            resp.raise_for_status()
            items = self.parse_rss_xml(resp.text)
            source = str(resp.url)

        if query:
            q = query.strip().lower()
            items = [
                it
                for it in items
                if q in it["title"].lower() or q in (it.get("summary") or "").lower()
            ]

        return {
            "campus": resolved,
            "count": len(items[:cap]),
            "announcements": items[:cap],
            "_meta": freshness_meta(source, campus=resolved),
        }

    @staticmethod
    def parse_rss_xml(xml_text: str) -> list[dict[str, Any]]:
        """Parse METU RSS 2.0 feed into announcement entries."""
        items: list[dict[str, Any]] = []
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item"):
            title = _clean(item.findtext("title") or "")
            link = _clean(item.findtext("link") or "")
            pub_date = _clean(item.findtext("pubDate") or "")
            desc_raw = item.findtext("description") or ""
            summary = _clean(BeautifulSoup(desc_raw, "html.parser").get_text(" ", strip=True))[:280]
            if title:
                items.append(
                    {
                        "title": title,
                        "url": link,
                        "published": pub_date,
                        "summary": summary,
                    }
                )
        return items

    @staticmethod
    def parse_ncc_announcements_html(html: str, *, base_url: str) -> list[dict[str, Any]]:
        """Extract announcement & event links from ncc.metu.edu.tr."""
        soup = BeautifulSoup(html, "html.parser")
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for a in soup.find_all("a", href=True):
            href = urljoin(base_url, str(a["href"]).strip())
            low = href.lower()
            if not any(k in low for k in ("/duyuru/", "/announcement/", "/haber/", "/etkinlik/")):
                continue
            if href in seen:
                continue
            title = _clean(a.get_text(" ", strip=True))
            if not title or len(title) < 6:
                slug = href.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").replace("_", " ")
                title = slug.title()
            seen.add(href)
            items.append({"title": title, "url": href, "published": "", "summary": ""})
        return items

    @staticmethod
    def check_parking(
        *,
        campus: str | None = None,
        sticker_type: str = "kahverengi",
        hour: int | None = None,
        is_weekend: bool | None = None,
    ) -> dict[str, Any]:
        """Check parking rules for Ankara vehicle stickers or NCC campus parking."""
        resolved: Campus = resolve_campus(campus)

        if resolved == "ncc":
            return {
                "campus": "ncc",
                "summary": (
                    "ODTÜ Kuzey Kıbrıs Kampüsü'nde (KKK) akademik binalar, yurtlar ve spor merkezi "
                    "çevresinde öğrenciler ve personel için açık otopark alanları bulunmaktadır. "
                    "Ankara'daki renkli taşıt pulu kısıtlaması KKK'de uygulanmaz; yalnızca engelli "
                    "park alanları, yaya bölgeleri ve görevli uyarılarına uyulması zorunludur."
                ),
                "_meta": freshness_meta(NCC_TRANSPORT_URL, campus="ncc"),
            }

        now = datetime.now(tz=_TR_TZ)
        eff_hour = now.hour if hour is None else max(0, min(23, hour))
        eff_weekend = (now.weekday() >= 5) if is_weekend is None else is_weekend
        after_hours = eff_hour >= 18 or eff_hour < 7

        key = (
            sticker_type.strip()
            .lower()
            .replace("ı", "i")
            .replace("ş", "s")
            .replace("ğ", "g")
            .replace("ü", "u")
            .replace("ö", "o")
        )
        alias_map = {
            "brown": "kahverengi",
            "yellow": "sari",
            "blue": "mavi",
            "green": "yesil",
            "guest": "misafir",
            "visitor": "misafir",
        }
        key = alias_map.get(key, key)
        rule = _ANKARA_STICKER_RULES.get(key)
        if not rule:
            avail = ", ".join(_ANKARA_STICKER_RULES.keys())
            raise ValueError(f"Unknown sticker_type {sticker_type!r}. Available: {avail}")

        if eff_weekend:
            can_park_dept = rule["weekend_dept_lots"]
            window = "Hafta sonu"
        elif after_hours:
            can_park_dept = rule["after_hours_dept_lots"]
            window = f"Mesai dışı ({eff_hour:02d}:00, 18:00–07:00 aralığı)"
        else:
            can_park_dept = rule["work_hours_dept_lots"]
            window = f"Mesai içi ({eff_hour:02d}:00, 07:00–18:00 aralığı)"

        return {
            "campus": "ankara",
            "sticker": rule["name_tr"],
            "time_window": window,
            "department_lots_allowed": can_park_dept,
            "verdict": (
                "Bölüm otoparkları şu an UYGUN."
                if can_park_dept
                else "Bölüm otoparkları şu an UYGUN DEĞİL — genel/öğrenci otoparklarını kullanın."
            ),
            "official_rule": rule["summary"],
            "note": "Yerindeki tabelalar ve güvenlik görevlisi yönlendirmeleri her zaman önceliklidir.",
            "_meta": freshness_meta(ANKARA_PARKING_URL, campus="ankara"),
        }

    @staticmethod
    def get_official_links(
        *,
        campus: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        """Return curated official METU Ankara or NCC links with login-required indicators."""
        resolved: Campus = resolve_campus(campus)
        links = list(_OFFICIAL_LINKS[resolved])
        if category:
            cat = category.strip().lower()
            links = [lk for lk in links if lk["category"] == cat]
        return {
            "campus": resolved,
            "count": len(links),
            "links": links,
            "_meta": freshness_meta(
                "https://ncc.metu.edu.tr/" if resolved == "ncc" else "https://www.metu.edu.tr/",
                campus=resolved,
            ),
        }

    def get_sports_info(self, *, campus: str | None = None) -> dict[str, Any]:
        """Get METU Ankara (rez.metu.edu.tr SKSDB sports/pool guide) or NCC Sports Center live hours."""
        resolved: Campus = resolve_campus(campus)
        if resolved == "ncc":
            url = validate_metu_url(
                "https://ncc.metu.edu.tr/tr/kampusta-yasam/spor-salonu-calisma-saatleri"
            )
            try:
                resp = self._http.get(url)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")
                main = soup.find("main") or soup.find("article") or soup.body
                lines = [
                    _clean(ln)
                    for ln in (main.get_text("\n", strip=True) if main else "").splitlines()
                    if _clean(ln)
                ]
            except Exception:
                lines = []
            return {
                "campus": "ncc",
                "facility": "ODTÜ Kuzey Kıbrıs Kampüsü Spor Merkezi",
                "details": lines[:20],
                "links": {
                    "hours": url,
                    "fees": "https://ncc.metu.edu.tr/tr/kampusta-yasam/spor-merkezi-kullanim-ucretleri",
                    "handbook_pdf": "https://intranet.ncc.metu.edu.tr/files/SPOR-MERKEZI-TR.pdf",
                },
                "_meta": freshness_meta(url, campus="ncc"),
            }

        rez_url = "https://rez.metu.edu.tr/"
        return {
            "campus": "ankara",
            "facility": "ODTÜ Ankara SKSDB Spor Tesisleri & Havuz Rezervasyon Sistemi",
            "facilities": [
                "Baraka Spor Salonu (Fitness & Kondisyon)",
                "Kapalı ve Açık Yüzme Havuzları",
                "Açık / Kapalı Tenis Kortları",
                "Halı Sahalar, Padel ve Pickleball Kortları",
            ],
            "reservation_url": rez_url,
            "note": (
                "Ankara spor salonu ve havuz randevuları ODTÜ SKSDB Rezervasyon Sistemi (https://rez.metu.edu.tr/) "
                "üzerinden alınır. Giriş ekranında CAPTCHA bulunduğu için metu-mcp otomatik randevu almaz; "
                "doğrudan resmi bağlantıdan ODTÜ kullanıcı adınızla giriş yapabilirsiniz."
            ),
            "_meta": freshness_meta(rez_url, campus="ankara"),
        }
