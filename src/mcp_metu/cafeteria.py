"""METU (ODTÜ) cafeteria daily menu client for kafeterya.metu.edu.tr."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, Tag

from mcp_metu.http_security import validate_metu_url

CAFETERIA_URLS = {
    "tr": "https://kafeterya.metu.edu.tr/",
    "en": "https://kafeterya.metu.edu.tr/en",
}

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
        # Some Drupal themes wrap view-content one level deeper, but never inside another .view-yemek-listesi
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

    # Lunch uses Drupal node cards (<article><header><h2>...</h2></header>) plus optional vegetarian line.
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
    """Fetches daily METU cafeteria menus from kafeterya.metu.edu.tr."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "mcp-metu/0.1.0"},
        )

    def close(self) -> None:
        self._http.close()

    def get_menu(
        self,
        *,
        target_date: str | None = None,
        lang: str = "tr",
        today: date | None = None,
    ) -> dict[str, Any]:
        """Fetch breakfast, lunch, dinner, and monthly PDF link for a specific date."""
        resolved = resolve_target_date(target_date, today=today)
        lang_key = "en" if lang.lower().startswith("en") else "tr"
        base_url = validate_metu_url(CAFETERIA_URLS[lang_key])
        date_param = resolved.strftime("%d/%m/%Y")

        resp = self._http.get(base_url, params={"date_filter[value][date]": date_param})
        resp.raise_for_status()
        return self.parse_menu_html(resp.text, resolved=resolved, source_url=str(resp.url))

    @staticmethod
    def parse_menu_html(html: str, *, resolved: date, source_url: str) -> dict[str, Any]:
        """Parse kafeterya.metu.edu.tr HTML into structured meal lists."""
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
        }
