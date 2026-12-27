"""Unit tests for v0.5 Catalog & Library features (Curriculum, Prereq Tree, Eligibility, Citations, Library Info)."""

from __future__ import annotations

import httpx

from mcp_metu.academics import CourseCatalogClient
from mcp_metu.library import format_citation, get_library_info


def test_curriculum_parser_and_client():
    html = """
    <html><body>
      <table>
        <tr><th>Course Code</th><th>Course Name</th><th>METU Credit</th><th>Contact (h/w)</th><th>Lab (h/w)</th><th>ECTS</th></tr>
        <tr><td>CNG111</td><td>INTRO TO COMPUTER ENG.</td><td>4</td><td>3</td><td>2</td><td>4.0</td></tr>
        <tr><td>Total</td><td></td><td></td><td></td><td></td><td></td></tr>
      </table>
      <table>
        <tr><th>Course Code</th><th>Course Name</th><th>METU Credit</th><th>Contact (h/w)</th><th>Lab (h/w)</th><th>ECTS</th></tr>
        <tr><td>CNG140</td><td>C PROGRAMMING</td><td>4</td><td>3</td><td>2</td><td>4.0</td></tr>
      </table>
    </body></html>
    """
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=html))
    client = CourseCatalogClient(http_client=httpx.Client(transport=transport))
    try:
        res = client.get_program_curriculum("CNG", campus="ncc")
        assert res["program_code"] == "355"
        assert res["semester_count"] == 2
        assert res["total_courses"] == 2
        assert res["semesters"][0]["courses"][0]["code"] == "CNG111"
        assert res["semesters"][1]["courses"][0]["code"] == "CNG140"
    finally:
        client.close()


def test_prerequisite_tree_and_course_eligibility():
    pages = {
        "5710213": """
        <html><body><div class="field-body">
          <p>Courses</p><p>CENG213 DATA STRUCTURES</p>
          <p>METU Credit:</p><p>4(3-2)</p>
          <p>ECTS Credit:</p><p>7.0</p>
          <p>Prerequisite:</p><p>Set 1:</p><p>5710140</p>
          <p>Course Content</p><p>Trees and graphs.</p>
        </div></body></html>
        """,
        "5710140": """
        <html><body><div class="field-body">
          <p>Courses</p><p>CENG140 C PROGRAMMING</p>
          <p>METU Credit:</p><p>4(3-2)</p>
          <p>ECTS Credit:</p><p>6.0</p>
          <p>Course Content</p><p>C basics.</p>
        </div></body></html>
        """,
    }

    def handler(req: httpx.Request) -> httpx.Response:
        code = req.url.params.get("course_code", "")
        return httpx.Response(200, text=pages.get(code, "<html><body></body></html>"))

    client = CourseCatalogClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        tree_res = client.get_prerequisite_tree("CENG 213", campus="ankara")
        assert tree_res["tree"]["catalog_code"] == "5710213"
        assert tree_res["tree"]["prerequisites"][0]["catalog_code"] == "5710140"

        ok = client.check_course_eligibility("CENG 213", ["CENG 140"], campus="ankara")
        assert ok["eligible"] is True
        assert ok["missing"] == []

        blocked = client.check_course_eligibility("CENG 213", ["MATH 119"], campus="ankara")
        assert blocked["eligible"] is False
        assert blocked["missing"] == ["5710140"]
    finally:
        client.close()


def test_citation_formatter_and_library_info():
    cits = format_citation(
        title="Deep Learning in Campus Transit",
        authors="Yılmaz, Ahmet",
        year="2026",
        url="https://open.metu.edu.tr/handle/11511/99999",
    )
    assert "apa" in cits and "ieee" in cits and "bibtex" in cits
    assert "@mastersthesis{" in cits["bibtex"]
    assert "Deep Learning in Campus Transit" in cits["ieee"]

    ank = get_library_info(campus="ankara")
    assert ank["campus"] == "ankara"
    assert "7/24" in ank["hours"]

    ncc = get_library_info(campus="ncc")
    assert ncc["campus"] == "ncc"
    assert "Kuzey Kıbrıs" in ncc["library_name"]
