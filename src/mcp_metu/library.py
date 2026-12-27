"""METU Library Catalog (Koha OPAC) and OpenMETU Thesis/Research Repository search client."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlencode, urljoin

import httpx
from bs4 import BeautifulSoup

from mcp_metu.http_security import validate_metu_url
from mcp_metu.profile import Campus, freshness_meta, resolve_campus

OPENMETU_SEARCH_URL = "https://open.metu.edu.tr/discover"
KOHA_SEARCH_URL = "https://librarycatalog.metu.edu.tr/cgi-bin/koha/opac-search.pl"

_SPACE_RE = re.compile(r"\s+")
_SKIP_OPENMETU = frozenset(
    {
        "ms without thesis term project submission",
        "research data submission",
        "thesis submission",
    }
)


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def format_citation(
    *,
    title: str,
    authors: str = "METU Researcher",
    year: str = "n.d.",
    url: str = "",
    style: str = "all",
    item_type: str = "thesis",
) -> dict[str, str]:
    """Generate clean APA, IEEE, and BibTeX citations for an OpenMETU thesis/article or book."""
    clean_title = _clean(title)
    clean_authors = _clean(authors) or "METU Researcher"
    clean_year = _clean(str(year)) or "n.d."
    slug = re.sub(r"[^a-z0-9]+", "", clean_authors.split(",")[0].lower())[:14] or "metu"
    key = f"{slug}{re.sub(r'[^0-9]', '', clean_year) or 'nd'}"

    apa = f"{clean_authors} ({clean_year}). {clean_title}. Middle East Technical University (OpenMETU). {url}".strip()
    ieee = f'{clean_authors}, "{clean_title}," Middle East Technical University, {clean_year}. [Online]. Available: {url}'.strip()
    entry_type = "mastersthesis" if item_type.lower() in {"thesis", "msc", "master"} else "misc"
    bibtex = (
        f"@{entry_type}{{{key},\n"
        f"  author = {{{clean_authors}}},\n"
        f"  title  = {{{clean_title}}},\n"
        f"  school = {{Middle East Technical University}},\n"
        f"  year   = {{{clean_year}}},\n"
        f"  url    = {{{url}}}\n"
        f"}}"
    )
    st = style.strip().lower()
    if st == "apa":
        return {"apa": apa}
    if st == "ieee":
        return {"ieee": ieee}
    if st == "bibtex":
        return {"bibtex": bibtex}
    return {"apa": apa, "ieee": ieee, "bibtex": bibtex}


def get_library_info(*, campus: str | None = None) -> dict[str, Any]:
    """Return METU Ankara or NCC library hours, borrowing limits, study room links, and off-campus VPN guide."""
    resolved: Campus = resolve_campus(campus)
    if resolved == "ncc":
        url = "https://ncc.metu.edu.tr/tr/kutuphane"
        return {
            "campus": "ncc",
            "library_name": "ODTÜ Kuzey Kıbrıs Kampüsü Kütüphanesi",
            "hours": "Dönem içi hafta içi 08:30–22:00 / hafta sonu ve sınav haftalarında uzatılmış çalışma saatleri (güncel saatler kütüphane duyurularında).",
            "borrowing_rules": "Lisans öğrencileri standart 15 gün ödünç alma + çevrimiçi uzatma; rezerv (reserve) ders kitapları saatlik/günlük ödünç verilir.",
            "off_campus_access": "IEEE Xplore, Springer, ACM ve ScienceDirect veritabanlarına kampüs dışından erişim için ODTÜ VPN (cc.ncc.metu.edu.tr) veya kütüphane proxy ayarını kullanın.",
            "links": {
                "homepage": url,
                "catalog": "https://librarycatalog.metu.edu.tr/",
                "openmetu": "https://open.metu.edu.tr/",
                "it_vpn": "https://cc.ncc.metu.edu.tr/",
            },
            "_meta": freshness_meta(url, campus="ncc"),
        }

    url = "https://lib.metu.edu.tr/"
    return {
        "campus": "ankara",
        "library_name": "ODTÜ Merkez Kütüphanesi (Ankara)",
        "hours": "Dönem içi 08:30–23:30; final ve vize haftalarında okuma salonları 7/24 açıktır.",
        "borrowing_rules": "Lisans öğrencileri 15 kitap (15 gün), lisansüstü 25 kitap (30 gün); rezerv kitaplar kısa süreli ödünç verilir.",
        "off_campus_access": "IEEE Xplore, Springer, ACM, Web of Science ve Scopus'a kampüs dışından erişim için ODTÜ OpenVPN / proxy (faq.cc.metu.edu.tr) kullanın.",
        "links": {
            "homepage": url,
            "catalog": "https://librarycatalog.metu.edu.tr/",
            "openmetu": "https://open.metu.edu.tr/",
            "it_vpn": "https://cc.metu.edu.tr/",
        },
        "_meta": freshness_meta(url, campus="ankara"),
    }


class MetuLibraryClient:
    """Searches OpenMETU theses/publications and METU Koha Library Catalog."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "metu-mcp/0.3.0"},
        )

    def close(self) -> None:
        self._http.close()

    def search_openmetu(
        self,
        query: str,
        *,
        limit: int = 10,
        year: int | None = None,
        include_citations: bool = False,
        campus: str | None = None,
    ) -> dict[str, Any]:
        """Search METU theses, term projects, and publications on open.metu.edu.tr."""
        q = query.strip()
        if not q:
            raise ValueError("Search query cannot be empty.")
        cap = max(1, min(limit, 25))
        resolved: Campus = resolve_campus(campus)

        url = validate_metu_url(OPENMETU_SEARCH_URL)
        resp = self._http.get(url, params={"query": q})
        resp.raise_for_status()
        items = self.parse_openmetu_html(resp.text, base_url=str(resp.url), limit=cap * 2)
        if year is not None:
            y_str = str(year)
            items = [
                it for it in items if y_str in it.get("details", "") or y_str in it.get("title", "")
            ]
        items = items[:cap]

        if include_citations:
            for it in items:
                m_year = re.search(r"\b(19|20)\d{2}\b", it.get("details", ""))
                y_val = m_year.group(0) if m_year else "n.d."
                it["citations"] = format_citation(
                    title=it["title"],
                    authors=it.get("details", "").split("(")[0].strip() or "METU Researcher",
                    year=y_val,
                    url=it["url"],
                )

        return {
            "query": q,
            "count": len(items),
            "results": items,
            "_meta": freshness_meta(str(resp.url), campus=resolved),
        }

    @staticmethod
    def parse_openmetu_html(html: str, *, base_url: str, limit: int = 10) -> list[dict[str, str]]:
        """Parse OpenMETU DSpace /discover HTML search results."""
        soup = BeautifulSoup(html, "html.parser")
        results: list[dict[str, str]] = []
        seen: set[str] = set()

        for a in soup.find_all("a", href=True):
            href = str(a["href"]).strip()
            if "/handle/" not in href:
                continue
            title = _clean(a.get_text(" ", strip=True))
            if len(title) < 10 or title.lower() in _SKIP_OPENMETU:
                continue
            abs_url = urljoin(base_url, href)
            if abs_url in seen:
                continue
            seen.add(abs_url)

            # Try to grab nearby author/date metadata from parent artifact container
            meta_text = ""
            parent = a.find_parent(["div", "li"])
            if parent:
                meta_text = _clean(parent.get_text(" ", strip=True))
                if meta_text.startswith(title):
                    meta_text = meta_text[len(title) :].strip(" -•|")

            results.append(
                {
                    "title": title,
                    "url": abs_url,
                    "details": meta_text[:220],
                }
            )
            if len(results) >= limit:
                break
        return results

    def search_library_catalog(
        self,
        query: str,
        *,
        campus: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search METU Koha Library Catalog (Ankara & NCC holdings) on librarycatalog.metu.edu.tr."""
        q = query.strip()
        if not q:
            raise ValueError("Search query cannot be empty.")
        cap = max(1, min(limit, 25))
        resolved: Campus = resolve_campus(campus)

        url = validate_metu_url(KOHA_SEARCH_URL)
        direct_link = f"{url}?{urlencode({'q': q})}"
        try:
            resp = self._http.get(url, params={"q": q})
            resp.raise_for_status()
            items = self.parse_koha_html(resp.text, base_url=str(resp.url), limit=cap)
            return {
                "campus": resolved,
                "query": q,
                "count": len(items),
                "results": items,
                "catalog_search_url": str(resp.url),
                "_meta": freshness_meta(str(resp.url), campus=resolved),
            }
        except httpx.HTTPError as exc:
            # Never disable TLS verification; return a clean actionable message with the direct catalog link
            return {
                "campus": resolved,
                "query": q,
                "count": 0,
                "results": [],
                "catalog_search_url": direct_link,
                "warning": (
                    f"librarycatalog.metu.edu.tr şu an doğrudan sorgulanamadı ({type(exc).__name__}). "
                    "Tarayıcıda doğrudan arama bağlantısını açabilirsiniz."
                ),
                "_meta": freshness_meta(direct_link, campus=resolved),
            }

    @staticmethod
    def parse_koha_html(html: str, *, base_url: str, limit: int = 10) -> list[dict[str, str]]:
        """Parse Koha OPAC HTML search result rows."""
        soup = BeautifulSoup(html, "html.parser")
        results: list[dict[str, str]] = []
        for a in soup.select("a.title"):
            title = _clean(a.get_text(" ", strip=True))
            if not title:
                continue
            href = urljoin(base_url, str(a.get("href") or ""))
            row = a.find_parent("tr") or a.find_parent("div")
            avail = ""
            if row:
                av_el = row.select_one(".availability, .results_summary")
                if av_el:
                    avail = _clean(av_el.get_text(" ", strip=True))[:180]
            results.append({"title": title, "url": href, "availability": avail})
            if len(results) >= limit:
                break
        return results
