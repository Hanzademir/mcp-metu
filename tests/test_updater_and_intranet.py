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
