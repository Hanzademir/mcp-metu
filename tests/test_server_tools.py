import time
from pathlib import Path

import httpx

from mcp_metu import server
from mcp_metu.config import Settings
from mcp_metu.credentials import Credentials
from mcp_metu.moodle_client import ODTUClassClient


def test_mcp_tools_overview_and_digest(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MCP_METU_DATA_DIR", str(tmp_path))
    now = int(time.time())
    due_soon = now + 3600 * 24

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8")
        if "wsfunction=core_webservice_get_site_info" in body:
            return httpx.Response(
                200,
                json={
                    "userid": 10,
                    "username": "e123456",
                    "fullname": "ODTU Student",
                    "sitename": "ODTUCLASS 2026-2027 FALL",
                    "release": "4.5",
                },
            )
        if "wsfunction=core_enrol_get_users_courses" in body:
            return httpx.Response(
                200,
                json=[{"id": 101, "shortname": "EEE201", "fullname": "Circuit Theory I"}],
            )
        if "wsfunction=mod_assign_get_assignments" in body:
            return httpx.Response(
                200,
                json={
                    "courses": [
                        {
                            "id": 101,
                            "fullname": "Circuit Theory I",
                            "assignments": [
                                {
                                    "id": 501,
                                    "cmid": 9001,
                                    "name": "Lab 5 Prelim",
                                    "intro": "<p>Submit PDF</p>",
                                    "duedate": due_soon,
                                    "grade": 100,
                                }
                            ],
                        }
                    ]
                },
            )
        if "wsfunction=mod_assign_get_submission_status" in body:
            return httpx.Response(
                200,
                json={
                    "lastattempt": {"submission": {"status": "new"}, "gradingstatus": "notgraded"}
                },
            )
        if "wsfunction=mod_quiz_get_quizzes_by_courses" in body:
            return httpx.Response(200, json={"quizzes": []})
        if "wsfunction=core_calendar_get_action_events_by_timesort" in body:
            return httpx.Response(200, json={"events": []})
        if "wsfunction=mod_forum_get_forums_by_courses" in body:
            return httpx.Response(
                200,
                json=[{"id": 301, "course": 101, "name": "Announcements", "type": "news"}],
            )
        if "wsfunction=mod_forum_get_forum_discussions" in body:
            return httpx.Response(
                200,
                json={
                    "discussions": [
                        {
                            "discussion": 701,
                            "name": "Midterm room list",
                            "userfullname": "Prof. X",
                            "timemodified": now,
                            "message": "<p>Check U3</p>",
                        }
                    ]
                },
            )
        if "wsfunction=gradereport_overview_get_course_grades" in body:
            return httpx.Response(200, json={"grades": [{"courseid": 101, "grade": "85.00"}]})
        return httpx.Response(404)

    settings = Settings(
        odtuclass_url="https://odtuclass2026f.metu.edu.tr",
        data_dir=tmp_path,
        downloads_dir=tmp_path / "downloads",
        state_file=tmp_path / "state.json",
    )
    client = ODTUClassClient(
        credentials=Credentials(token="tok_test"),
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    server.set_client(client)
    try:
        status = server.odtuclass_status()
        assert status["connected"] is True
        assert status["username"] == "e123456"

        week = server.get_week_overview(days=7)
        assert len(week["upcoming_assignments"]) == 1
        assert week["upcoming_assignments"][0]["submission_status"] == "new"

        first_digest = server.get_digest()
        assert first_digest["first_run"] is True
        assert len(first_digest["new_assignments"]) == 1

        second_digest = server.get_digest()
        assert second_digest["first_run"] is False
        assert second_digest["new_assignments"] == []
        assert second_digest["new_announcements"] == []
    finally:
        server.set_client(None)
