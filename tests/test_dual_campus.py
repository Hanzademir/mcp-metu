"""Tests for pratik-odtu dual-campus profile, Ankara/NCC features, GPA calculator, and Course Catalog."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from mcp_metu.academic_calendar import (
    AcademicCalendarClient,
    export_events_to_ics,
    parse_date_range,
)
from mcp_metu.academics import (
    CourseCatalogClient,
    calculate_metu_gpa,
    classify_standing,
    resolve_catalog_codes,
    yok_4_to_100,
)
from mcp_metu.cafeteria import CafeteriaClient
from mcp_metu.campus_life import CampusLifeClient
from mcp_metu.profile import (
    get_campus_profile,
    normalize_campus,
    resolve_campus,
    save_campus,
)


def test_campus_profile_normalization_and_persistence(tmp_path, monkeypatch):
    monkeypatch.delenv("METU_MCP_CAMPUS", raising=False)
    monkeypatch.delenv("MCP_METU_CAMPUS", raising=False)

    assert normalize_campus("Kıbrıs") == "ncc"
    assert normalize_campus("KKK") == "ncc"
    assert normalize_campus("2") == "ncc"
    assert normalize_campus("Ankara") == "ankara"
    assert normalize_campus("1") == "ankara"

    with pytest.raises(ValueError):
        normalize_campus("istanbul")

    assert resolve_campus(data_dir=tmp_path) == "ankara"
    assert get_campus_profile(data_dir=tmp_path)["configured"] is False

    saved = save_campus("kıbrıs", data_dir=tmp_path)
    assert saved["campus"] == "ncc"
    assert resolve_campus(data_dir=tmp_path) == "ncc"
    assert resolve_campus("ankara", data_dir=tmp_path) == "ankara"
    assert get_campus_profile(data_dir=tmp_path)["configured"] is True


def test_ncc_calendar_date_parsing_and_ics_export():
    assert parse_date_range("28.07.2026") == (date(2026, 7, 28), date(2026, 7, 28))
    assert parse_date_range("04.01.2027 - 16.01.2027") == (date(2027, 1, 4), date(2027, 1, 16))

    events = [
        {
            "term": "2026-2027 SONBAHAR DÖNEMİ",
            "date_text": "04.01.2027 - 16.01.2027",
            "start_date": "2027-01-04",
            "end_date": "2027-01-16",
            "description": "Final Sınavları",
        }
    ]
    ics = export_events_to_ics(events, calendar_name="ODTÜ KKK Takvim")
    assert "BEGIN:VCALENDAR" in ics
    assert "DTSTART;VALUE=DATE:20270104" in ics
    assert "DTEND;VALUE=DATE:20270117" in ics
    assert "SUMMARY:Final Sınavları" in ics


def test_ncc_calendar_fetch_with_mock_http():
    html = """
    <html><body>
      <h2>2026 - 2027 EĞİTİM ÖĞRETİM YILI TAKVİMİ</h2>
      <table>
        <tr><td colspan="2">2026 - 2027 SONBAHAR DÖNEMİ</td></tr>
        <tr><td>04.01.2027 - 16.01.2027</td><td>Final Sınavları</td></tr>
      </table>
    </body></html>
    """
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=html))
    client = AcademicCalendarClient(http_client=httpx.Client(transport=transport))
    try:
        res = client.get_calendar(campus="ncc", query="final")
        assert res["campus"] == "ncc"
        assert res["academic_year"] == "2026-2027"
        assert res["count"] == 1
        assert res["events"][0]["start_date"] == "2027-01-04"
        assert "Kaynak:" in res["_meta"]["attribution"]
    finally:
        client.close()


def test_ncc_dining_parser():
    html = """
    <html><body><main>
      <p>Kampüs içerisinde alakart ve tabldot yemek servisi yapan yemekhane ve kantinler yer almaktadır.</p>
      <p>1 Yurt Kantin: Break Zone Kafe And More</p>
      <p>MERKEZ KANTİN</p>
      <p>Market (Macro)</p>
      <p>+90 392 661 1980-83</p>
    </main></body></html>
    """
    parsed = CafeteriaClient.parse_ncc_dining_html(
        html,
        resolved=date(2026, 12, 26),
        source_url="https://ncc.metu.edu.tr/tr/kampusta-yasam/alisveris-ve-yemek",
    )
    assert parsed["campus"] == "ncc"
    assert any("Break Zone" in v for v in parsed["venues"])
    assert any("Macro" in v for v in parsed["venues"])


def test_ankara_ring_and_mediko_parsers():
    ring_json = [
        {
            "lat": "39.8933",
            "lng": "32.7853",
            "addr": "KKM",
            "sp": "12",
            "clr": "#737373",
            "ago": 0.3,
            "key": "Is bankasi - KKM - gray",
            "id": "06 DV 5326",
        }
    ]
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=ring_json))
    client = CampusLifeClient(http_client=httpx.Client(transport=transport))
    try:
        res = client.get_transport(campus="ankara")
        assert res["campus"] == "ankara"
        assert res["active_bus_count"] == 1
        assert res["live_buses"][0]["location"] == "KKM"
    finally:
        client.close()

    mediko_html = """
    <html><body><article>
      <p>DUYURU: Haftasonu Sağlık Merkezi hizmet vermemektedir.</p>
      <table>
        <tr><td>PRATİSYEN HEKİM (GENERAL PRACTITIONER)</td></tr>
        <tr><td>İNAN UÇAR</td><td>BURADA (ON DUTY)</td></tr>
        <tr><td>DENİZ DİDEM</td><td>İZİNLİ (OFF DUTY)</td></tr>
      </table>
    </article></body></html>
    """
    parsed = CampusLifeClient.parse_ankara_mediko_html(
        mediko_html,
        source_url="https://srm.metu.edu.tr/index.php/tr/doktorlarimiz",
    )
    assert parsed["count"] == 2
    assert parsed["doctors"][0]["on_duty"] is True
    assert parsed["doctors"][1]["on_duty"] is False


def test_parking_rules_ankara_and_ncc():
    # Brown sticker during work hours -> not allowed in dept lots
    work = CampusLifeClient.check_parking(
        campus="ankara", sticker_type="kahverengi", hour=14, is_weekend=False
    )
    assert work["department_lots_allowed"] is False

    # Brown sticker at 19:00 -> allowed in dept lots
    evening = CampusLifeClient.check_parking(
        campus="ankara", sticker_type="kahverengi", hour=19, is_weekend=False
    )
    assert evening["department_lots_allowed"] is True

    # NCC open campus parking
    ncc = CampusLifeClient.check_parking(campus="ncc")
    assert ncc["campus"] == "ncc"
    assert "KKK" in ncc["summary"]


def test_rss_and_ncc_announcements():
    rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>2026-2027 Bahar Kayıt Duyurusu</title>
        <link>https://www.metu.edu.tr/tr/duyuru/kayit</link>
        <pubDate>Sat, 26 Dec 2026 10:00:00 +0300</pubDate>
        <description>&lt;p&gt;Kayıtlar başlıyor.&lt;/p&gt;</description>
      </item>
    </channel></rss>"""
    items = CampusLifeClient.parse_rss_xml(rss)
    assert len(items) == 1
    assert items[0]["title"] == "2026-2027 Bahar Kayıt Duyurusu"

    ncc_html = '<a href="/tr/duyuru/Kaltev_Game_Jam">Kaltev Game Jam</a>'
    ncc_items = CampusLifeClient.parse_ncc_announcements_html(
        ncc_html, base_url="https://ncc.metu.edu.tr/tr"
    )
    assert len(ncc_items) == 1
    assert ncc_items[0]["title"] == "Kaltev Game Jam"


def test_metu_gpa_calculator_and_repeat_replacement():
    res = calculate_metu_gpa(
        [
            {"code": "CNG 223", "credits": 3, "grade": "AA"},
            {"code": "EEE 281", "credits": 3, "grade": "BA"},
            {"code": "MAT 219", "credits": 4, "grade": "BB", "previous_grade": "FD"},
            {"code": "ENG 211", "credits": 3, "grade": "S"},
        ],
        previous_cgpa=2.50,
        previous_credits=40,
        target_cgpa=3.00,
        planned_next_credits=15,
    )
    # Semester: (3*4.0 + 3*3.5 + 4*3.0) / 10 = 34.5 / 10 = 3.45 (S excluded)
    assert res["semester_credits"] == 10.0
    assert res["semester_gpa"] == 3.45
    assert res["semester_standing"] == "Honor (Şeref)"
    # Cumulative: prev 40*2.50=100 - repeat(4*0.5=2) + 34.5 = 132.5 over (40+10-4)=46 credits -> 2.88
    assert res["cumulative"]["total_credits"] == 46.0
    assert res["cumulative"]["new_cgpa"] == 2.88
    assert res["target_plan"]["achievable"] is True
    assert yok_4_to_100(4.0) == 100.0
    assert classify_standing(3.60) == "High Honor (Yüksek Şeref)"


def test_course_catalog_resolution_and_parser():
    assert resolve_catalog_codes("CENG 213", campus="ankara") == ["5710213"]
    assert resolve_catalog_codes("CNG 223", campus="ncc") == ["3550223"]
    assert resolve_catalog_codes("EEE 281", campus="ncc") == ["3560281"]
    assert resolve_catalog_codes("PSY 100", campus="ncc")[0] == "3710100"

    sample_html = """
    <html><body><div class="field-body">
      Main > Courses
      <p>Courses</p>
      <p>CNG223 DISCRETE COMPUTATIONAL STRUCTURES</p>
      <p>METU Credit (Theoretical-Laboratory hours/week):</p><p>3(3-0)</p>
      <p>ECTS Credit:</p><p>6.0</p>
      <p>Department:</p><p>Computer Engineering</p>
      <p>Prerequisite:</p><p>Set 1:</p><p>3550140</p>
      <p>Course Content</p><p>Logic, sets, relations, graphs and trees.</p>
    </div></body></html>
    """
    parsed = CourseCatalogClient.parse_course_html(
        sample_html,
        catalog_code="3550223",
        source_url="https://catalog.metu.edu.tr/course.php?course_code=3550223",
    )
    assert parsed["title"] == "CNG223 DISCRETE COMPUTATIONAL STRUCTURES"
    assert parsed["metu_credit"] == "3(3-0)"
    assert parsed["ects_credit"] == "6.0"
    assert parsed["prerequisites"] == ["3550140"]
    assert "graphs and trees" in parsed["description"]
