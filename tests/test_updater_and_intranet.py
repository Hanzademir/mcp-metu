"""Unit tests for self-updater (`metu-mcp update`) and read-only METU NCC Intranet client."""

from __future__ import annotations

import httpx
import pytest

from mcp_metu.http_security import SecurityError
from mcp_metu.ncc_intranet import (
    MetuNccIntranetClient,
    enforce_intranet_readonly,
    parse_intranet_page_html,
)
from mcp_metu.updater import check_latest_version


def test_check_latest_version_detects_newer_release():
    toml_text = '[project]\nname = "metu-mcp"\nversion = "9.9.9"\n'
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=toml_text))
    res = check_latest_version(
        current_version="0.6.0",
        http_client=httpx.Client(transport=transport),
    )
    assert res["update_available"] is True
    assert res["latest_version"] == "9.9.9"
    assert "metu-mcp update" in res["update_command"]


def test_intranet_firewall_blocks_cancellation_and_write_pages():
    with pytest.raises(SecurityError):
        enforce_intranet_readonly(
            "https://intranet.ncc.metu.edu.tr/oim_kayit_sildirme_formu_bekliyor_birim.php"
        )
    with pytest.raises(SecurityError):
        enforce_intranet_readonly("https://intranet.ncc.metu.edu.tr/geribildirim.php")

    ok = enforce_intranet_readonly("https://intranet.ncc.metu.edu.tr/sayfa.php?q=43")
    assert ok.endswith("/sayfa.php?q=43")


def test_intranet_list_services_and_page_parser():
    svcs = MetuNccIntranetClient.list_services(category="it")
    assert svcs["campus"] == "ncc"
    assert any(p["key"] == "vpn_faq" for p in svcs["readable_pages"])
    assert any("Bilişim" in s["name"] for s in svcs["services_and_handbooks"])

    html = """
    <html><body>
      <nav>Sidebar Menu</nav>
      <main>
        <h1>Yurtlar Bilgisi</h1>
        <p>1., 2., 3. Yurtlar ve EBİ Yurtları.</p>
        <a href="/files/YURT_REHBERI.pdf">Yurt Rehberi PDF</a>
      </main>
    </body></html>
    """
    parsed = parse_intranet_page_html(
        html, source_url="https://intranet.ncc.metu.edu.tr/sayfa.php?q=43"
    )
    assert "Sidebar Menu" not in " ".join(parsed["lines"])
    assert "Yurtlar Bilgisi" in parsed["lines"]
    assert parsed["links"][0]["url"] == "https://intranet.ncc.metu.edu.tr/files/YURT_REHBERI.pdf"


def test_ncc_repair_form_options_dry_run_and_kill_switch(monkeypatch):
    from mcp_metu import server
    from mcp_metu.credentials import Credentials
    from mcp_metu.ncc_intranet import NccIntranetError

    sample_form_html = """
    <html><body>
      <form method="post" action="./RepairAndITServicesRequest.aspx">
        <input type="hidden" name="__VIEWSTATE" value="MOCKVS" />
        <input type="text" name="ctl00$ctl00$BodyPlaceHolder$cpOtherPages$rpFormContainer$pnlForm$NestedBodyPlaceHolder$ucRepairAndITServicesRequest$pnlForm$txtAdiSoyadi" value="ALI VELI" />
        <table id="x_cmbKategori_DDD_L_LBT">
          <tr><td>Mekanik Tesisat İşleri</td></tr>
          <tr><td>Ağ Erişimi &amp; Telefon Hizmetleri</td></tr>
        </table>
        <table id="x_cmbBina_DDD_L_LBT">
          <tr><td>1. Yurt</td></tr>
          <tr><td>2. Yurt</td></tr>
        </table>
        <script>
          dxo.name = 'cmbKategori_DDD_L'; dxo.itemsValue = ['MEKANIK','AGTEL'];
          dxo.name = 'cmbBina_DDD_L'; dxo.itemsValue = ['10-D1','10-D2'];
        </script>
      </form>
    </body></html>
    """
    posted_bodies: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            posted_bodies.append(req.content.decode("utf-8"))
            return httpx.Response(
                200,
                text='<div id="BodyPlaceHolder_cpOtherPages_pcMessage">Talebiniz başarıyla alındı.</div>',
            )
        return httpx.Response(200, text=sample_form_html)

    client = MetuNccIntranetClient(
        credentials=Credentials(username="e123456", password="pw"),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    server.set_intranet_client(client)
    try:
        opts = server.ncc_repair_get_options()
        assert opts["full_name"] == "ALI VELI"
        assert opts["categories"][0]["code"] == "MEKANIK"
        assert opts["buildings"][1]["code"] == "10-D2"

        # Dry run must NOT POST
        preview = server.ncc_submit_repair_request(
            category="mekanik",
            subject="Musluk arızası",
            description="Lavabo musluğu damlatıyor",
            building="2. Yurt",
            room="204",
            phone="05331234567",
            confirm=False,
        )
        assert preview["dry_run"] is True
        assert preview["preview"]["category"]["code"] == "MEKANIK"
        assert preview["preview"]["building"]["code"] == "10-D2"
        assert len(posted_bodies) == 0

        # Confirmed submit POSTs properly
        sent = server.ncc_submit_repair_request(
            category="MEKANIK",
            subject="Musluk arızası",
            description="Lavabo musluğu damlatıyor",
            building="10-D2",
            room="204",
            phone="05331234567",
            confirm=True,
        )
        assert sent["dry_run"] is False
        assert sent["submitted"] is True
        assert "başarıyla" in sent["server_message"]
        assert len(posted_bodies) == 1

        # Kill switch blocks writes
        monkeypatch.setenv("MCP_METU_INTRANET_WRITES", "0")
        with pytest.raises(NccIntranetError, match="kapalı"):
            server.ncc_submit_repair_request(
                category="MEKANIK",
                subject="Test",
                description="Test",
                building="10-D2",
                phone="05331234567",
                confirm=False,
            )
    finally:
        server.set_intranet_client(None)
        client.close()


def test_ncc_yemekhane_json_libcal_and_sports():
    from datetime import date

    from mcp_metu.cafeteria import CafeteriaClient
    from mcp_metu.campus_life import CampusLifeClient

    sample_menu = {
        "settings": {"updatedAt": "2026-10-04T11:20:26Z"},
        "categories": [
            {
                "id": "pazartesi",
                "title": {"tr": "Pazartesi", "en": "Monday"},
                "items": [
                    {
                        "meal": "lunch",
                        "section": {"tr": "Ana Yemekler", "en": "Main Courses"},
                        "name": {"tr": "Fırında Makarna", "en": "Baked Pasta"},
                        "visible": True,
                        "soldOut": False,
                    },
                    {
                        "meal": "dinner",
                        "section": {"tr": "Çorbalar", "en": "Soups"},
                        "name": {"tr": "Mercimek Çorbası", "en": "Lentil Soup"},
                        "visible": True,
                        "soldOut": True,
                    },
                ],
            }
        ],
    }
    parsed_menu = CafeteriaClient.parse_ncc_menu_json(
        sample_menu, resolved=date(2026, 12, 28), lang="tr"
    )
    assert parsed_menu["campus"] == "ncc"
    assert parsed_menu["day"] == "Pazartesi"
    assert parsed_menu["meals"]["lunch"]["Ana Yemekler"] == ["Fırında Makarna"]
    assert "Tükendi" in parsed_menu["meals"]["dinner"]["Çorbalar"][0]

    libcal_html = """
    <html><body><table>
      <tr><th>Oda Adı / Saat</th><th>09:00</th><th>10:00</th></tr>
      <tr><td>L-111</td><td class="available" data-room-id="1"></td><td class="reserved_other"></td></tr>
    </table></body></html>
    """
    rooms = MetuNccIntranetClient.parse_libcal_rooms_html(libcal_html)
    assert rooms["room_count"] == 1
    assert rooms["rooms"][0]["room"] == "L-111"
    assert rooms["rooms"][0]["available_count"] == 1
    assert rooms["rooms"][0]["reserved_slots"] == ["10:00"]

    c = MetuNccIntranetClient()
    with pytest.raises(ValueError, match="en az 3"):
        c.reserve_libcal_room(
            room_id="1",
            reservation_date="2026-12-29",
            slot_time="10:00",
            name="Ali",
            surname="Veli",
            email="e123456@metu.edu.tr",
            telephone="05331234567",
            student_numbers=["277776", "277777"],
            confirm=False,
        )
    preview = c.reserve_libcal_room(
        room_id="1",
        reservation_date="2026-12-29",
        slot_time="10:00",
        name="Ali",
        surname="Veli",
        email="e123456@metu.edu.tr",
        telephone="05331234567",
        student_numbers=["277776", "277777", "277778"],
        confirm=False,
    )
    assert preview["dry_run"] is True

    ank_sports = CampusLifeClient().get_sports_info(campus="ankara")
    assert ank_sports["reservation_url"] == "https://rez.metu.edu.tr/"
