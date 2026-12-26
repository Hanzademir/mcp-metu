from datetime import date

import httpx

from mcp_metu import server
from mcp_metu.academic_calendar import AcademicCalendarClient, parse_date_range


def test_parse_date_range_turkish_and_english():
    assert parse_date_range("28 TEMMUZ 2026") == (date(2026, 7, 28), date(2026, 7, 28))
    assert parse_date_range("24 - 26 AĞUSTOS 2026") == (date(2026, 8, 24), date(2026, 8, 26))
    assert parse_date_range("1 HAZİRAN- 12 TEMMUZ 2026") == (date(2026, 6, 1), date(2026, 7, 12))
    assert parse_date_range("28 ARALIK - 8 OCAK 2027") == (date(2026, 12, 28), date(2027, 1, 8))
    assert parse_date_range("5 - 9 October 2026") == (date(2026, 10, 5), date(2026, 10, 9))


def test_academic_calendar_client_and_mcp_tools():
    index_html = """
    <html><body>
      <a href="/tr/odtu-ankara-ve-erdemli-kampusleri-2026-2027-akademik-takvim">2026-2027 Akademik Takvim</a>
      <a href="/tr/odtu-ankara-ve-erdemli-kampuslari-2025-2026-akademik-takvim">2025-2026 Akademik Takvim</a>
    </body></html>
    """
    cal_html = """
    <html><body><table>
      <tr><td colspan="2">GÜZ DÖNEMİ</td></tr>
      <tr><td>5 - 9 EKİM 2026</td><td>Ders ekle-bırak ve danışman onayları</td></tr>
      <tr><td>4 - 16 OCAK 2027</td><td>Final sınavları</td></tr>
      <tr><td colspan="2">BAHAR DÖNEMİ</td></tr>
      <tr><td>15 ŞUBAT 2027</td><td>Derslerin başlaması</td></tr>
    </table></body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/tr/akademik-takvim":
            return httpx.Response(200, text=index_html)
        if "2026-2027" in request.url.path:
            return httpx.Response(200, text=cal_html)
        return httpx.Response(404)

    cal_client = AcademicCalendarClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    server.set_calendar_client(cal_client)
    try:
        years = server.list_academic_calendar_years(lang="tr")
        assert [y["academic_year"] for y in years] == ["2026-2027", "2025-2026"]

        finals = server.get_academic_calendar(query="final")
        assert finals["academic_year"] == "2026-2027"
        assert finals["count"] == 1
        assert finals["events"][0]["start_date"] == "2027-01-04"

        upcoming = cal_client.get_calendar(upcoming_only=True, today=date(2026, 12, 26))
        assert upcoming["count"] == 2
    finally:
        server.set_calendar_client(None)
