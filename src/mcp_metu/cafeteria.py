"""METU (ODTÜ) cafeteria & dining client for Ankara (kafeterya.metu.edu.tr) and NCC (ncc.metu.edu.tr)."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, Tag

from mcp_metu.http_security import validate_metu_url
from mcp_metu.profile import Campus, freshness_meta, resolve_campus

CAFETERIA_URLS = {
    "tr": "https://kafeterya.metu.edu.tr/",
    "en": "https://kafeterya.metu.edu.tr/en",
}

NCC_DINING_URLS = {
    "tr": "https://ncc.metu.edu.tr/tr/kampusta-yasam/alisveris-ve-yemek",
    "en": "https://ncc.metu.edu.tr/campus-life/shopping-and-dining",
}
NCC_MENU_API_URL = "https://yemekhane.metuncc.com/api/menu"
NCC_MENU_WEB_URL = "https://yemekhane.metuncc.com/"

_NCC_WEEKDAY_IDS = (
    "pazartesi",
    "sali",
    "carsamba",
    "persembe",
    "cuma",
    "cumartesi",
    "pazar",
)

_SPACE_RE = re.compile(r"\s+")
_MEAL_FIELD_RE = re.compile(r"views-field-field-(?:yemek-\d+|kahvalti|vejeteryan|icecek|tatli)")


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def resolve_target_date(raw: str | None, *, today: date | None = None) -> date:
    """Resolve None/'today'/'tomorrow'/'bugün'/'yarın' or YYYY-MM-DD / DD/MM/YYYY to a date."""
    ref = today or date.today()
    if not raw or not raw.strip():
        return ref
    token = raw.strip().lower()
    if token in {"today", "bugün", "bugun"}:
        return ref
    if token in {"tomorrow", "yarın", "yarin"}:
        return ref + timedelta(days=1)
    if token in {"yesterday", "dün", "dun"}:
        return ref - timedelta(days=1)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", token):
        return date.fromisoformat(token)
    m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", token)
    if m:
        day_s, month_s, year_s = m.groups()
        return date(int(year_s), int(month_s), int(day_s))
    raise ValueError(
        f"Invalid date format {raw!r}. Use YYYY-MM-DD, DD/MM/YYYY, 'today'/'bugün', or 'tomorrow'/'yarın'."
    )


def _extract_items_from_view(container: Tag | None) -> list[str]:
    """Extract meal item strings from a Drupal view container without descending into nested attachments."""
    if container is None:
        return []

    view_content = container.find("div", class_="view-content", recursive=False)
    if view_content is None:
        for child in container.find_all("div", class_="view-content"):
            if child.find_parent("div", class_="view-yemek-listesi") is container:
                view_content = child
                break
    if view_content is None:
        return []

    items: list[str] = []
    for field in view_content.find_all("div", class_="views-field"):
        classes = " ".join(field.get("class") or [])
        if not _MEAL_FIELD_RE.search(classes):
            continue
        text = _clean(field.get_text(" ", strip=True))
        if text and text not in items:
            items.append(text)

    if items:
        return items

    for heading in view_content.select("article h2"):
        text = _clean(heading.get_text(" ", strip=True))
        if text and text not in items:
            items.append(text)

    for line in view_content.get_text("\n", strip=True).splitlines():
        cleaned = _clean(line)
        if cleaned.lower().startswith(("vejetaryen:", "vegetarian:")) and cleaned not in items:
            items.append(cleaned)

    return items


class CafeteriaClient:
    """Fetches daily METU Ankara cafeteria menus or METU NCC dining & canteen info."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "pratik-odtu/0.2.0"},
        )

    def close(self) -> None:
        self._http.close()

    def get_menu(
        self,
        *,
        target_date: str | None = None,
        lang: str = "tr",
        campus: str | None = None,
        today: date | None = None,
    ) -> dict[str, Any]:
        """Fetch cafeteria menu (Ankara) or campus dining & cafeteria venues (NCC)."""
        resolved = resolve_target_date(target_date, today=today)
        resolved_campus: Campus = resolve_campus(campus)
        lang_key = "en" if lang.lower().startswith("en") else "tr"

        if resolved_campus == "ncc":
            # Fetch live daily menu JSON from yemekhane.metuncc.com (public, no credentials sent)
            try:
                api_resp = self._http.get(NCC_MENU_API_URL)
                api_resp.raise_for_status()
                return self.parse_ncc_menu_json(
                    api_resp.json(),
                    resolved=resolved,
                    lang=lang_key,
                    source_url=NCC_MENU_WEB_URL,
                )
            except Exception:
                # Fallback to official ncc.metu.edu.tr dining venues page
                url = validate_metu_url(NCC_DINING_URLS[lang_key])
                resp = self._http.get(url)
                resp.raise_for_status()
                return self.parse_ncc_dining_html(
                    resp.text, resolved=resolved, source_url=str(resp.url)
                )

        base_url = validate_metu_url(CAFETERIA_URLS[lang_key])
        date_param = resolved.strftime("%d/%m/%Y")

        resp = self._http.get(base_url, params={"date_filter[value][date]": date_param})
        resp.raise_for_status()
        return self.parse_menu_html(resp.text, resolved=resolved, source_url=str(resp.url))

    @staticmethod
    def parse_menu_html(html: str, *, resolved: date, source_url: str) -> dict[str, Any]:
        """Parse kafeterya.metu.edu.tr HTML into structured meal lists (Ankara)."""
        soup = BeautifulSoup(html, "html.parser")
        main_block = soup.find("div", class_="view-display-id-block")

        breakfast = _extract_items_from_view(
            soup.find("div", class_="view-display-id-attachment_5")
        )
        lunch = _extract_items_from_view(main_block)
        dinner = _extract_items_from_view(soup.find("div", class_="view-display-id-attachment_1"))
        cafe = _extract_items_from_view(soup.find("div", class_="view-display-id-attachment_2"))
        faculty_club = _extract_items_from_view(
            soup.find("div", class_="view-display-id-attachment_3")
        )

        monthly_pdf_url: str | None = None
        for a in soup.find_all("a", href=True):
            href = str(a["href"]).strip()
            if href.lower().endswith(".pdf") and "menu" in href.lower():
                monthly_pdf_url = urljoin(source_url, href)
                break

        return {
            "campus": "ankara",
            "date": resolved.isoformat(),
            "date_formatted": resolved.strftime("%d/%m/%Y"),
            "source_url": source_url,
            "monthly_menu_pdf": monthly_pdf_url,
            "meals": {
                "breakfast": breakfast,
                "lunch": lunch,
                "dinner": dinner,
                "cafeteria_cafe": cafe,
                "faculty_club": faculty_club,
            },
            "has_menu": any((breakfast, lunch, dinner, cafe, faculty_club)),
            "_meta": freshness_meta(source_url, campus="ankara"),
        }

    @staticmethod
    def parse_ncc_menu_json(
        data: dict[str, Any],
        *,
        resolved: date,
        lang: str = "tr",
        source_url: str = NCC_MENU_WEB_URL,
    ) -> dict[str, Any]:
        """Parse yemekhane.metuncc.com/api/menu JSON for the target weekday into structured lunch/dinner sections."""
        day_id = _NCC_WEEKDAY_IDS[resolved.weekday()]
        lang_key = "en" if lang.lower().startswith("en") else "tr"
        categories = data.get("categories") or []
        day_cat = next((c for c in categories if str(c.get("id", "")).lower() == day_id), None)

        lunch_by_sec: dict[str, list[str]] = {}
        dinner_by_sec: dict[str, list[str]] = {}
        day_label = day_id.title()

        if isinstance(day_cat, dict):
            title_obj = day_cat.get("title") or {}
            day_label = str(title_obj.get(lang_key) or title_obj.get("tr") or day_label)
            for item in day_cat.get("items") or []:
                if not item.get("visible", True):
                    continue
                meal = str(item.get("meal") or "lunch").lower()
                sec_obj = item.get("section") or {}
                sec_name = str(sec_obj.get(lang_key) or sec_obj.get("tr") or "Diğer")
                name_obj = item.get("name") or {}
                dish_name = str(name_obj.get(lang_key) or name_obj.get("tr") or "").strip()
                if not dish_name:
                    continue
                if item.get("soldOut"):
                    dish_name = (
                        f"{dish_name} (Tükendi)" if lang_key == "tr" else f"{dish_name} (Sold Out)"
                    )
                target_bucket = dinner_by_sec if meal == "dinner" else lunch_by_sec
                target_bucket.setdefault(sec_name, []).append(dish_name)

        return {
            "campus": "ncc",
            "date": resolved.isoformat(),
            "day": day_label,
            "source_url": source_url,
            "updated_at": (data.get("settings") or {}).get("updatedAt"),
            "meals": {
                "lunch": lunch_by_sec,
                "dinner": dinner_by_sec,
            },
            "has_menu": bool(lunch_by_sec or dinner_by_sec),
            "_meta": freshness_meta(source_url, campus="ncc"),
        }

    @staticmethod
    def parse_ncc_dining_html(html: str, *, resolved: date, source_url: str) -> dict[str, Any]:
        """Parse ncc.metu.edu.tr dining & shopping page into structured NCC venues."""
        soup = BeautifulSoup(html, "html.parser")
        main = soup.find("main") or soup.find("article") or soup.body
        lines: list[str] = []
        if main:
            for raw_line in main.get_text("\n", strip=True).splitlines():
                cleaned = _clean(raw_line)
                if cleaned and cleaned not in lines:
                    lines.append(cleaned)

        venues: list[str] = []
        overview_parts: list[str] = []
        for line in lines:
            low = line.lower()
            if any(
                k in low
                for k in (
                    "kantin",
                    "kafe",
                    "cafe",
                    "tchibo",
                    "market",
                    "macro",
                    "yemekhane",
                    "restoran",
                    "dining",
                    "canteen",
                    "telefon:",
                    "+90 392",
                )
            ):
                if len(line) <= 140:
                    venues.append(line)
                else:
                    overview_parts.append(line)
            elif len(line) > 80 and len(overview_parts) < 2:
                overview_parts.append(line)

        return {
            "campus": "ncc",
            "date": resolved.isoformat(),
            "date_formatted": resolved.strftime("%d/%m/%Y"),
            "source_url": source_url,
            "overview": " ".join(overview_parts)[:800],
            "venues": venues[:25],
            "note": (
                "ODTÜ KKK günlük tabldot menüsü web yerine METU NCC mobil uygulaması ve "
                "yemekhane panosunda yayınlanmaktadır; yukarıdaki liste güncel kampüs içi "
                "yemekhane, kantin ve market işletmeleridir."
            ),
            "_meta": freshness_meta(source_url, campus="ncc"),
        }
