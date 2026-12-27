"""Unit tests for v0.3 features: auto-installer, schedule planner, unified .ics, library/OpenMETU, campus map."""

from __future__ import annotations

import json

import httpx

from mcp_metu.campus_map import find_campus_location
from mcp_metu.cli import install_client_config
from mcp_metu.library import MetuLibraryClient
from mcp_metu.planner import (
    build_deadlines_ics,
    normalize_day_name,
    slots_overlap,
    solve_conflict_free_schedules,
)


def test_auto_installer_merges_and_creates_backup(tmp_path):
    cfg = tmp_path / "mcp_config.json"
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "echo"}}}), encoding="utf-8")

    res = install_client_config("antigravity", config_path_override=cfg)
    assert res["client"] == "antigravity"
    assert res["backup_path"] != ""

    updated = json.loads(cfg.read_text(encoding="utf-8"))
    assert "other" in updated["mcpServers"]
    assert "metu-mcp" in updated["mcpServers"]
    assert updated["mcpServers"]["metu-mcp"]["args"][-1] == "serve"


def test_schedule_planner_solves_without_conflicts_and_honors_constraints():
    assert normalize_day_name("Cuma") == "Friday"
    assert slots_overlap(
        {"day": "Monday", "start": "09:40", "end": "11:30"},
        {"day": "Monday", "start": "10:40", "end": "12:30"},
    )
    assert not slots_overlap(
        {"day": "Monday", "start": "09:40", "end": "11:30"},
        {"day": "Monday", "start": "11:40", "end": "12:30"},
    )

    courses = [
        {
            "query_code": "CNG 223",
            "course_name": "Discrete Structures",
            "sections": [
                {
                    "section": "1",
                    "instructor_1": "Prof A",
                    "schedule": [{"day": "Monday", "start": "08:40", "end": "10:30"}],
                },
                {
                    "section": "2",
                    "instructor_1": "Prof B",
                    "schedule": [{"day": "Tuesday", "start": "13:40", "end": "15:30"}],
                },
            ],
        },
        {
            "query_code": "EEE 281",
            "course_name": "Electrical Circuits",
            "sections": [
                {
                    "section": "1",
                    "instructor_1": "Prof C",
                    "schedule": [{"day": "Tuesday", "start": "14:40", "end": "16:30"}],
                },
                {
                    "section": "2",
                    "instructor_1": "Prof D",
                    "schedule": [{"day": "Wednesday", "start": "10:40", "end": "12:30"}],
                },
            ],
        },
    ]

    # Earliest start 09:40 rules out CNG 223 Sec 1; Tuesday overlap rules out EEE 281 Sec 1
    combos = solve_conflict_free_schedules(
        courses,
        free_days=["Cuma"],
        earliest_start="09:40",
    )
    assert len(combos) == 1
    assert combos[0]["selections"][0]["section"] == "2"
    assert combos[0]["selections"][1]["section"] == "2"


def test_unified_deadlines_and_exams_ics_builder():
    ics, count = build_deadlines_ics(
        assignments=[
            {"id": 1, "course_shortname": "CNG 223", "name": "HW3", "due_timestamp": 1799000000}
        ],
        quizzes=[
            {"id": 2, "course_shortname": "EEE 281", "name": "Quiz 4", "timeclose": 1799100000}
        ],
        exams=[
            {
                "course_code": "MAT 219",
                "exam_name": "Final",
                "date": "2027-01-11",
                "time": "09:00-12:00",
                "classrooms": ["TZ-11"],
            }
        ],
    )
    assert count == 3
    assert "BEGIN:VCALENDAR" in ics
    assert "[Ödev] CNG 223 — HW3" in ics
    assert "[Quiz] EEE 281 — Quiz 4" in ics
    assert "[Sınav] MAT 219 — Final" in ics
    assert "LOCATION:TZ-11" in ics


def test_openmetu_and_koha_parsers():
    om_html = """
    <html><body>
      <div><a href="/handle/11511/99999">Deep Learning Applications in METU Campus Transit</a> Ali Veli (2025)</div>
      <div><a href="/handle/11511/1">Thesis submission</a></div>
    </body></html>
    """
    om_items = MetuLibraryClient.parse_openmetu_html(
        om_html, base_url="https://open.metu.edu.tr/discover"
    )
    assert len(om_items) == 1
    assert "Deep Learning Applications" in om_items[0]["title"]

    koha_html = """
    <html><body><table><tr>
      <td><a class="title" href="/cgi-bin/koha/opac-detail.pl?biblionumber=123">Electric Circuits / Nilsson</a>
      <span class="availability">Available at METU NCC Library</span></td>
    </tr></table></body></html>
    """
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=koha_html))
    client = MetuLibraryClient(http_client=httpx.Client(transport=transport))
    try:
        res = client.search_library_catalog("Nilsson", campus="ncc")
        assert res["count"] == 1
        assert "Electric Circuits" in res["results"][0]["title"]
    finally:
        client.close()


def test_dual_campus_classroom_and_building_finder():
    ank = find_campus_location("MM-25", campus="ankara")
    assert ank["count"] == 1
    assert ank["matches"][0]["matched_room"] == "MM-25"
    assert "Mühendislik Merkezi" in ank["matches"][0]["building"]

    ncc = find_campus_location("TZ-11", campus="ncc")
    assert ncc["count"] == 1
    assert ncc["matches"][0]["matched_room"] == "TZ-11"
    assert "T-Blok" in ncc["matches"][0]["building"]
