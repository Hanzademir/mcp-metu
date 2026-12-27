"""Unit tests for Faculty & Teaching Assistant tools (Proctoring, Deadlines, AVESİS, Worksheet prompt)."""

from __future__ import annotations

import httpx

from mcp_metu.faculty import (
    FacultyClient,
    build_instructor_worksheet_prompt,
    export_proctoring_ics,
    filter_faculty_calendar_deadlines,
    filter_proctoring_duties,
)


def test_proctoring_filter_accent_insensitive_and_ics_export():
    exams = [
        {
            "course_code": "CNG 223",
            "exam_name": "Final",
            "date": "2027-01-09",
            "time": "09:00-12:00",
            "classrooms": ["TZ-11"],
            "proctors": ["Şule Yıldırım", "Ali Kaya"],
        },
        {
            "course_code": "EEE 281",
            "exam_name": "Final",
            "date": "2027-01-12",
            "time": "09:00-12:00",
            "classrooms": ["SZ-20"],
            "proctors": ["Mehmet Demir"],
        },
    ]

    duties = filter_proctoring_duties(exams, "sule yildirim")
    assert len(duties) == 1
    assert duties[0]["course_code"] == "CNG 223"
    assert duties[0]["matched_proctor"] == "Şule Yıldırım"

    ics, count = export_proctoring_ics(duties, proctor_name="Şule Yıldırım")
    assert count == 1
    assert "BEGIN:VCALENDAR" in ics
    assert "Gözetmenlik (Final)" in ics
    assert "LOCATION:TZ-11" in ics


def test_faculty_calendar_deadlines_filter():
    events = [
        {"term": "Güz", "description": "Harf notlarının son giriş tarihi"},
        {"term": "Güz", "description": "Danışman onayları ve ders ekle-bırak"},
        {"term": "Güz", "description": "Cumhuriyet Bayramı Tatili"},
    ]
    matched = filter_faculty_calendar_deadlines(events)
    assert len(matched) == 2
    assert all("Bayramı" not in e["description"] for e in matched)


def test_avesis_search_parser_and_client():
    html = """
    <html><body>
      <a href="/eever">Prof. Dr. Enver Ever</a>
      <a href="/other">Unrelated Link</a>
    </body></html>
    """
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=html))
    client = FacultyClient(http_client=httpx.Client(transport=transport))
    try:
        res = client.search_avesis("Enver Ever", campus="ncc")
        assert res["count"] == 1
        assert res["results"][0]["url"] == "https://avesis.metu.edu.tr/eever"
        assert "avesis.metu.edu.tr" in res["_meta"]["attribution"]
    finally:
        client.close()


def test_instructor_worksheet_prompt_contains_unslop_and_solution_key():
    prompt = build_instructor_worksheet_prompt(
        course="EEE 281", topic="First-Order RL/RC Circuits", include_solution_key=True
    )
    assert "metu://templates/study-workbook-style" in prompt
    assert "Student Worksheet" in prompt
    assert "Instructor Solution Key" in prompt
