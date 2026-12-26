from datetime import date

import httpx

from mcp_metu import server
from mcp_metu.cet_client import (
    MetuCetClient,
    extract_course_codes,
    normalize_course_code,
    parse_exam_table_html,
    parse_student_schedule_html,
)
from mcp_metu.credentials import Credentials


def test_normalize_and_extract_course_codes():
    assert normalize_course_code("mat219") == "MAT 219"
    assert normalize_course_code("CNG 213") == "CNG 213"
    codes = extract_course_codes(
        [
            {"shortname": "MAT 219", "fullname": "[MAT 219] Intro to ODEs"},
            {"shortname": "CNG 223 & INE 223", "fullname": "Discrete Structures"},
        ]
    )
    assert codes == {"MAT 219", "CNG 223", "INE 223"}


def test_parse_exam_and_schedule_html():
    exam_html = """
    <table>
      <tr><th>Course Exam</th><th>Date (YYYY-MM-DD)</th><th>Time</th><th>Classrooms</th><th>Proctors</th></tr>
      <tr><td>CNG 213 (Final Exam)</td><td>2027-01-04 Monday</td><td>09:00-12:00</td><td>SZ-23, SZ-24</td><td>Ali, Veli,</td></tr>
      <tr><td>MAT 219 (Final Exam)</td><td>2027-01-08 Friday</td><td>13:30-16:30</td><td>T-116</td><td></td></tr>
    </table>
    """
    exams = parse_exam_table_html(exam_html, exam_category="final")
    assert len(exams) == 2
    assert exams[0]["course_code"] == "CNG 213"
    assert exams[0]["date"] == "2027-01-04"
    assert exams[0]["classrooms"] == ["SZ-23", "SZ-24"]

    sched_html = """
    <table>
      <tr><th>Time</th><th>Monday</th><th>Tuesday</th></tr>
      <tr><td>09:40 - 10:30</td><td>MAT 219 (S-106)</td><td></td></tr>
    </table>
    """
    sched = parse_student_schedule_html(sched_html)
    assert sched["Monday"] == [{"time": "09:40 - 10:30", "course": "MAT 219 (S-106)"}]
    assert sched["Tuesday"] == []


def test_cet_cas_login_and_filter():
    cas_html = """
    <form id="fm1" action="/cas/login" method="post">
      <input name="username" type="text" value="" />
      <input name="password" type="password" value="" />
      <input name="execution" type="hidden" value="exec123" />
      <input name="_eventId" type="hidden" value="submit" />
    </form>
    """
    final_html = """
    <table>
      <tr><th>Course Exam</th><th>Date (YYYY-MM-DD)</th><th>Time</th><th>Classrooms</th><th>Proctors</th></tr>
      <tr><td>MAT 219 (Final Exam)</td><td>2027-01-08 Friday</td><td>13:30-16:30</td><td>T-116</td><td></td></tr>
      <tr><td>PSIR 381 (Final Exam)</td><td>2026-12-20 Sunday</td><td>09:00-12:00</td><td>S-117</td><td></td></tr>
    </table>
    """
    authed = {"ok": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "cet.ncc.metu.edu.tr" and not authed["ok"]:
            return httpx.Response(
                302,
                headers={
                    "Location": "https://login.metu.edu.tr/cas/login?service=https://cet.ncc.metu.edu.tr/"
                },
            )
        if request.url.host == "login.metu.edu.tr" and request.method == "GET":
            return httpx.Response(200, text=cas_html)
        if request.url.host == "login.metu.edu.tr" and request.method == "POST":
            authed["ok"] = True
            return httpx.Response(302, headers={"Location": "https://cet.ncc.metu.edu.tr/"})
        if request.url.path == "/":
            return httpx.Response(200, text="<title>CET</title>")
        if request.url.path == "/view_final_exam_schedule.php":
            return httpx.Response(200, text=final_html)
        return httpx.Response(404)

    cet = MetuCetClient(
        credentials=Credentials(username="e123456", password="secret"),
        http_client=httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True),
    )
    server.set_cet_client(cet)
    try:
        upcoming = cet.get_exam_schedule(
            exam_type="final",
            upcoming_only=True,
            today=date(2026, 12, 26),
        )
        assert len(upcoming) == 1
        assert upcoming[0]["course_code"] == "MAT 219"

        via_tool = server.cet_get_exam_schedule(exam_type="final", course="MAT219")
        assert len(via_tool) == 1
        assert via_tool[0]["classrooms"] == ["T-116"]
    finally:
        server.set_cet_client(None)
