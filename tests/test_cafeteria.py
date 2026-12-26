from datetime import date

import httpx
import pytest

from mcp_metu import server
from mcp_metu.cafeteria import CafeteriaClient, resolve_target_date


def test_resolve_target_date():
    ref = date(2026, 12, 26)
    assert resolve_target_date(None, today=ref) == ref
    assert resolve_target_date("bugün", today=ref) == ref
    assert resolve_target_date("yarın", today=ref) == date(2026, 12, 27)
    assert resolve_target_date("2026-12-28", today=ref) == date(2026, 12, 28)
    assert resolve_target_date("28/12/2026", today=ref) == date(2026, 12, 28)
    with pytest.raises(ValueError):
        resolve_target_date("not-a-date", today=ref)


def test_cafeteria_client_and_mcp_tool():
    sample_html = """
    <html><body>
      <a href="/system/files/aralik_2026_maliyetsiz_menu.pdf">Aylık Menü</a>
      <div class="view view-yemek-listesi view-display-id-block">
        <div class="attachment attachment-before">
          <div class="view view-yemek-listesi view-display-id-attachment_5">
            <div class="view-content">
              <div class="views-field views-field-field-kahvalti">MANTAR ÇORBA</div>
            </div>
          </div>
        </div>
        <div class="view-content">
          <div class="views-field views-field-field-yemek-1">MERCİMEK ÇORBASI</div>
          <div class="views-field views-field-field-yemek-2">ETLİ TAZE FASULYE</div>
          <div class="views-field views-field-field-vejeteryan">Vejetaryen: TAZE FASULYE</div>
        </div>
        <div class="attachment attachment-after">
          <div class="view view-yemek-listesi view-display-id-attachment_1">
            <div class="view-content">
              <div class="views-field views-field-field-yemek-1">DOMATES ÇORBASI</div>
              <div class="views-field views-field-field-yemek-2">TAVUK SOTE</div>
            </div>
          </div>
        </div>
      </div>
    </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("date_filter[value][date]") == "26/12/2026"
        return httpx.Response(200, text=sample_html)

    client = CafeteriaClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    server.set_cafeteria_client(client)
    try:
        res = server.get_cafeteria_menu(date="2026-12-26")
        assert res["has_menu"] is True
        assert res["meals"]["breakfast"] == ["MANTAR ÇORBA"]
        assert res["meals"]["lunch"] == [
            "MERCİMEK ÇORBASI",
            "ETLİ TAZE FASULYE",
            "Vejetaryen: TAZE FASULYE",
        ]
        assert res["meals"]["dinner"] == ["DOMATES ÇORBASI", "TAVUK SOTE"]
        assert (
            res["monthly_menu_pdf"]
            == "https://kafeterya.metu.edu.tr/system/files/aralik_2026_maliyetsiz_menu.pdf"
        )
    finally:
        server.set_cafeteria_client(None)
