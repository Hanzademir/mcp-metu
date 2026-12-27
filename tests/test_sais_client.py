"""Unit tests for read-only METU SAIS client and hard-coded SAIS Security Firewall."""

from __future__ import annotations

import httpx
import pytest

from mcp_metu.sais_client import (
    MetuSaisClient,
    SaisFirewallError,
    enforce_sais_firewall,
    get_sais_security_policy,
    parse_program64_course_detail_html,
    parse_program64_courses_html,
    parse_program64_options_html,
)


@pytest.mark.parametrize(
    "blocked_url",
    [
        "https://oibs2.metu.edu.tr/Registration_Cancellation_269/",
        "https://oibs2.metu.edu.tr/Registration_Cancellation_269/main.php",
        "https://oibs2.metu.edu.tr/Interactive_Registration_60/",
        "https://oibs2.metu.edu.tr/Transfer_Applications_247/",
        "https://oibs2.metu.edu.tr/Address_Updating_19/",
        "https://oibs2.metu.edu.tr/Online_Application_Transcript_92/",
        "https://oibs2.metu.edu.tr/Menu_Program_0/",
        "https://student.metu.edu.tr/portal/",
        "https://evil.example.com/View_Program_Course_Details_64/",
    ],
)
def test_sais_firewall_blocks_critical_and_non_allowlisted_urls(blocked_url: str):
    with pytest.raises(SaisFirewallError):
        enforce_sais_firewall(blocked_url)


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"action": "cancel_registration"},
        {"submit_drop": "Drop Course"},
        {"mode": "kayit_dondur"},
        {"operation": "withdraw"},
        {"cmd": "delete"},
        {"op": "kayit_sil"},
    ],
)
def test_sais_firewall_blocks_destructive_payload_keywords(bad_payload: dict[str, str]):
    with pytest.raises(SaisFirewallError):
        enforce_sais_firewall(
            "https://oibs2.metu.edu.tr/View_Program_Course_Details_64/main.php",
            payload=bad_payload,
        )


def test_sais_firewall_allows_read_only_program64_and_178():
    u64 = enforce_sais_firewall(
        "https://oibs2.metu.edu.tr/View_Program_Course_Details_64/main.php",
        payload={"select_dept": "355", "select_semester": "20261", "submit_CourseList": "Submit"},
    )
    assert u64.endswith("/View_Program_Course_Details_64/main.php")

    u178 = enforce_sais_firewall("https://oibs2.metu.edu.tr/View_Student_Course_Categories_178/")
    assert u178.endswith("/View_Student_Course_Categories_178/")


def test_sais_security_policy_documents_hard_blocks():
    policy = get_sais_security_policy()
    assert policy["mode"] == "STRICT_READ_ONLY"
    joined = " ".join(policy["permanently_blocked_operations"]).lower()
    assert "kayıt dondurma" in joined
    assert "kayıt silme" in joined


def test_program64_parsers_and_client():
    landing_html = """
    <html><body>
      <select name="select_dept">
        <option value="571">Computer Engineering/Bilgisayar Mühendisliği</option>
        <option value="355">Computer Engineering/Bilgisayar Mühendisliği(Kuzey Kıbrıs Kampüsü)</option>
      </select>
      <select name="select_semester">
        <option value="20261">2026-2027 Fall</option>
      </select>
    </body></html>
    """
    opts = parse_program64_options_html(landing_html)
    assert len(opts["departments"]) == 2
    assert opts["departments"][0]["campus"] == "ankara"
    assert opts["departments"][1]["campus"] == "ncc"

    courses_html = """
    <html><body><table>
      <tr><th></th><th>Code</th><th>Name</th><th>ECTS Credit</th><th>Credit</th><th>Level</th><th>Type</th></tr>
      <tr><td></td><td>3550223</td><td>DISCRETE COMPUTATIONAL STRUCTURES</td><td>6.0</td><td>3.00(3,0,0)</td><td>Undergraduate</td><td>NCC</td></tr>
    </table></body></html>
    """
    courses = parse_program64_courses_html(courses_html)
    assert len(courses) == 1
    assert courses[0]["catalog_code"] == "3550223"

    detail_html = """
    <html><body>
      <table>
        <tr><td>Department : Computer Engineering</td><td>Semester : 20261</td></tr>
        <tr><td>Course Code: 3550223</td><td>Course Name: DISCRETE COMPUTATIONAL STRUCTURES</td></tr>
        <tr><td>Credit : 3.00(3,0,0)</td><td></td></tr>
      </table>
      <table>
        <tr><th>Section</th><th>Instructor Name I</th><th>Instructor Name II</th><th>Schedule</th></tr>
        <tr>
          <td><input type="submit" value="1" /></td>
          <td>EVER ENVER</td>
          <td>STAFF</td>
          <td><table><tr><td>Monday</td><td>13:40</td><td>14:30</td><td>TZ-11</td></tr></table></td>
        </tr>
      </table>
    </body></html>
    """
    detail = parse_program64_course_detail_html(detail_html)
    assert detail["catalog_code"] == "3550223"
    assert len(detail["sections"]) == 1
    assert detail["sections"][0]["instructor_1"] == "EVER ENVER"
    assert detail["sections"][0]["schedule"][0]["day"] == "Monday"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, text=landing_html)
        if "SubmitCourseInfo" in request.content.decode("utf-8"):
            return httpx.Response(200, text=detail_html)
        return httpx.Response(200, text=courses_html)

    client = MetuSaisClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        res = client.get_course_sections("CNG 223", campus="ncc")
        assert res["campus"] == "ncc"
        assert res["sections"][0]["section"] == "1"
    finally:
        client.close()
